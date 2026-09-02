from __future__ import annotations 

import copy # 用于深拷贝
from dataclasses import dataclass # 用于定义数据类
from datetime import datetime, timezone # 用于处理日期和时间
from typing import Any # 用于定义类型

from kds.models import (
    Binding,
    Channel,
    EventName,
    ItemStatus,
    Occupancy,
    SlotKind,
    SlotStatus,
    World,
)


@dataclass
class ApplyResult:
    world: World
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def apply(world: World, name: EventName, payload: dict[str, Any] | None = None) -> ApplyResult:
    """Pure reducer: never reads a camera or a request object."""
    payload = payload or {}
    next_world = copy.deepcopy(world)
    next_world.last_flash = None
    err = _apply(next_world, name, payload)
    if err:
        return ApplyResult(world=world, error=err)
    return ApplyResult(world=next_world)


def _apply(world: World, name: EventName, payload: dict[str, Any]) -> str | None:
    if name == "BindDish":
        return _bind_dish(world, payload)
    if name == "BindDeliveryOrder":
        return _bind_delivery(world, payload)
    if name == "Unbind":
        return _unbind(world, payload)
    if name == "ManualReady":
        return _manual_ready(world, payload)
    if name == "ManualPickup":
        return _manual_pickup(world, payload)
    if name == "ConfirmDeliveryDone":
        return _confirm_delivery(world, payload)
    if name == "SetVision":
        return _set_vision(world, payload)
    if name == "OccupiedStable":
        return _occupied_stable(world, payload)
    if name == "EmptyStable":
        return _empty_stable(world, payload)
    if name == "VisionOffline":
        return _vision_offline(world, payload)
    if name == "MarkItemDone":
        return _mark_item_done(world, payload)
    if name == "ServeToPass":
        return _serve_to_pass(world, payload)
    if name == "ReturnFromPass":
        return _return_from_pass(world, payload)
    if name == "PickupItem":
        return _pickup_item(world, payload)
    return f"未知事件: {name}"


def _stamp_if_done(order) -> None:
    if order is None or order.is_active() or order.completed_at:
        return
    order.completed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slot(world: World, slot_id: str): # 按槽ID拿槽。没有这个槽，失败。
    slot = world.slots.get(slot_id) # 按槽ID拿槽。
    if slot is None: # 没有这个槽，失败。
        return None, f"没有槽 {slot_id}"
    return slot, None # 有这个槽，返回槽。

def _busy(status: SlotStatus) -> bool:
    return status in (SlotStatus.WAITING, SlotStatus.READY)

def _status_after_bind(slot) -> SlotStatus:
    if slot.vision_enabled and slot.occupancy is not Occupancy.OCCUPIED:
        return SlotStatus.WAITING
    return SlotStatus.READY


def vacate_slot(slot) -> None:
    """Clear binding. If vision still sees food, leave the unbound warning."""
    slot.binding = None
    slot.hint = None
    if slot.vision_enabled and slot.occupancy is Occupancy.OCCUPIED:
        slot.status = SlotStatus.UNEXPECTED
        slot.hint = "有菜未绑定"
    else:
        slot.status = SlotStatus.EMPTY


def _bind_dish(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err:
        return err
    if slot.kind is not SlotKind.DINE_IN_DISH:
        return f"{slot.id} 不是堂食槽"
    if _busy(slot.status):
        return f"{slot.id} 仍被占用，请先已取或解绑"
    order_id = payload.get("order_id")
    try:
        item_index = int(payload.get("item_index")) # 这道菜在订单中的索引
    except (TypeError, ValueError):
        return "缺少 item_index"
    order = world.orders.get(order_id) # 根据订单ID获取订单
    if order is None:
        return "找不到订单"
    item = next((i for i in order.items if i.index == item_index), None) # next(i,default) 函数用于获取迭代器中的下一个元素,default 表示没有找到时返回的默认值
    if item is None:
        return "找不到这道菜"
    if item.status is not ItemStatus.QUEUED:
        return "这道菜不在待上槽队列"
    slot.binding = Binding(order_id=order.id, item_index=item.index)
    slot.status = _status_after_bind(slot)
    slot.hint = None
    item.status = ItemStatus.ON_SLOT
    return None


def _bind_delivery(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", "")) # payload 里的 slot_id 是 A 还是 B。没有这个槽，直接失败。
    if err:
        return err
    order = world.orders.get(payload.get("order_id")) # 按 order_id 拿订单。没有、或不是外卖渠道，失败。
    if order is None or order.channel is not Channel.DELIVERY:
        return "找不到外卖订单"
    same_order = bool(slot.binding and slot.binding.order_id == order.id) # 槽上已经是这一张单（往同一叠再加菜）
    if _busy(slot.status) and not same_order: # 槽被占用，且不是同一张单 → 拒绝（别把别人的盒子压上去）。
        return f"{slot.id} 仍被占用，请先确认上一单结束"
    for other in world.slots.values():  # 检查其他槽是否已绑这张单
        if other.id != slot.id and other.binding and other.binding.order_id == order.id:
            return f"这张外卖单已在 {other.id} 上菜，不能重复绑定"
    raw_index = payload.get("item_index") # 这一道菜在订单中的索引。没有、或不是数字，失败。
    # 下面的if / else 就是在分：这次点击是整张单，还是某一道菜。整单的按钮raw_index是空字符串，指定菜的按钮raw_index是数字。
    if raw_index is None or raw_index == "": # 没有指定菜，则把所有待上槽的菜都上上去
        queued = [item for item in order.items if item.status is ItemStatus.QUEUED] # 在这张单的 items 里，挑出还在待上的。
        if not queued: # 一张可上的都没有（都已经在槽上或做完了），没法整单上。
            return "没有待上槽的外卖菜"
        for item in queued: # 把所有待上槽的菜都上上去，直接就是整单绑定A或B
            item.status = ItemStatus.ON_SLOT
    else: # 指定菜，则只上这一道
        try:
            item_index = int(raw_index) # 指定菜的索引
        except (TypeError, ValueError):
            return "缺少 item_index"
        item = next((i for i in order.items if i.index == item_index), None) # 按索引找这一道菜
        if item is None: # 找不到这一道菜，失败。
            return "找不到这道菜"
        if item.status is not ItemStatus.QUEUED: # 这道菜不在待上槽队列，失败。
            return "这道菜不在待上槽队列"
        item.status = ItemStatus.ON_SLOT # 这道菜上槽成功，修改状态。
    slot.binding = Binding(order_id=order.id, item_index=None) # 这个槽挂上这张外卖单。外卖无论整单还是叠一道，绑定都记成「整张单」，所以 item_index 一直是 None
    slot.status = _status_after_bind(slot) # 槽变成 WAITING 或 READY（看视觉开没开、台上有没有菜）
    slot.hint = None # 清空旧提示。
    return None


def _unbind(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err:
        return err
    if slot.binding is None:
        vacate_slot(slot)
        return None
    order = world.orders.get(slot.binding.order_id)
    if order:
        if order.channel is Channel.DELIVERY: # 外卖订单，则把所有菜都放回待上槽队列
            for item in order.items: # 在这张单的 items 里，挑出已经在槽上的。
                if item.status is ItemStatus.ON_SLOT: # 如果这道菜已经在槽上，则放回待上槽队列。
                    item.status = ItemStatus.QUEUED # 放回待上槽队列。
        elif slot.binding.item_index is not None: # 如果指定菜，则只放回这一道菜。
            item = next((i for i in order.items if i.index == slot.binding.item_index), None) # 按索引找这一道菜
            if item and item.status is ItemStatus.ON_SLOT: # 如果这道菜已经在槽上，则放回待上槽队列。
                item.status = ItemStatus.QUEUED
    vacate_slot(slot)
    return None


def _manual_ready(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err:
        return err
    if slot.status is not SlotStatus.WAITING:
        return f"{slot.id} 不是等待上菜状态"
    slot.status = SlotStatus.READY
    slot.hint = None
    return None


def _manual_pickup(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err:
        return err
    if slot.kind is not SlotKind.DINE_IN_DISH:
        return "外卖请用「确认本单已取」，不要堂食已取"
    if slot.status not in (SlotStatus.WAITING, SlotStatus.READY):
        return f"{slot.id} 没有可取的堂食"
    _complete_dine_in(world, slot, flash=True)
    return None


def _complete_dine_in(world: World, slot, flash: bool) -> None:
    order = world.orders.get(slot.binding.order_id) if slot.binding else None
    label = slot.id
    if order and slot.binding and slot.binding.item_index is not None:
        item = next((i for i in order.items if i.index == slot.binding.item_index), None)
        if item:
            item.status = ItemStatus.DONE
            label = f"{order.label()} · {item.name}"
    slot.status = SlotStatus.PICKED_UP
    if flash:
        world.last_flash = {"slot_id": slot.id, "title": label, "kind": "dine_in"}
    slot.binding = None
    slot.status = SlotStatus.EMPTY
    slot.hint = None
    slot.occupancy = Occupancy.EMPTY
    _stamp_if_done(order)


def _confirm_delivery(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err:
        return err
    if slot.status not in (SlotStatus.WAITING, SlotStatus.READY):
        return f"{slot.id} 没有进行中的外卖"
    order = world.orders.get(slot.binding.order_id) if slot.binding else None
    if order:
        if any(item.status is ItemStatus.QUEUED for item in order.items):
            return "还有菜没上槽，请先上槽或从订单里删除"
        for item in order.items:
            if item.status is ItemStatus.ON_SLOT:
                item.status = ItemStatus.DONE
        world.last_flash = {"slot_id": slot.id, "title": order.label(), "kind": "delivery"}
    slot.binding = None
    slot.status = SlotStatus.EMPTY
    slot.hint = None
    slot.occupancy = Occupancy.EMPTY
    _stamp_if_done(order)
    return None


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _set_vision(world: World, payload: dict[str, Any]) -> str | None:
    enabled = _as_bool(payload.get("enabled"))
    slot_id = payload.get("slot_id")
    targets = []
    if slot_id:
        slot, err = _slot(world, slot_id)
        if err:
            return err
        targets = [slot]
    else:
        targets = list(world.slots.values())
    for slot in targets:
        slot.vision_enabled = enabled
        if not enabled:
            slot.occupancy = Occupancy.UNKNOWN
            if slot.status is SlotStatus.UNEXPECTED:
                slot.status = SlotStatus.EMPTY
                slot.hint = None
            elif slot.hint == "looks_empty_confirm_delivery":
                slot.hint = None
            if slot.binding and slot.status is SlotStatus.WAITING:
                slot.status = SlotStatus.READY
        elif slot.binding and slot.status is SlotStatus.READY and slot.occupancy is not Occupancy.OCCUPIED:
            slot.status = SlotStatus.WAITING
    return None


def _occupied_stable(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err:
        return err
    if not slot.vision_enabled:
        return None
    slot.occupancy = Occupancy.OCCUPIED
    if slot.status is SlotStatus.WAITING:
        slot.status = SlotStatus.READY
        slot.hint = None
        return None
    if slot.status is SlotStatus.EMPTY and slot.binding is None:
        slot.status = SlotStatus.UNEXPECTED
        slot.hint = "有菜未绑定"
    return None


def _empty_stable(world: World, payload: dict[str, Any]) -> str | None:
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err: # 没有这个槽，失败。
        return err # 返回错误信息
    if not slot.vision_enabled: # 视觉未开启，则返回None，不进行后续处理
        return None
    slot.occupancy = Occupancy.EMPTY # 清空占用状态
    if slot.status is SlotStatus.READY: # 空闲状态，则提示确认外卖完成
        order = world.orders.get(slot.binding.order_id) if slot.binding else None # 按订单ID拿订单。没有、或不是外卖渠道，失败。
        if order and order.channel is Channel.DELIVERY: # 外卖槽，且有订单，则提示确认外卖完成
            slot.hint = "looks_empty_confirm_delivery" 
            return None # 外卖槽，且是空闲状态，则提示确认外卖完成
        _complete_dine_in(world,slot,flash=True) # 堂食槽，且是空闲状态，则直接完成
        return None # 完成堂食后，返回None，不进行后续处理
    if slot.status is SlotStatus.UNEXPECTED: # 异常状态，则清空状态和提示
        slot.status = SlotStatus.EMPTY # 清空状态
        slot.hint = None # 清空提示
    return None # 返回None，不进行后续处理


def _vision_offline(world: World, payload: dict[str, Any]) -> str | None:
    slot_id = payload.get("slot_id")
    if slot_id:
        slot, err = _slot(world, slot_id)
        if err:
            return err
        slot.occupancy = Occupancy.UNKNOWN
        return None
    for slot in world.slots.values():
        slot.occupancy = Occupancy.UNKNOWN
    return None

def _mark_item_done(world:World, payload: dict[str,Any]) -> str | None:
    order_id = payload.get("order_id") # 订单ID
    try:
        item_index = int(payload.get("item_index")) # 这道菜在订单中的索引。没有、或不是数字，失败。
    except (TypeError, ValueError):
        return "缺少 item_index"
    order = world.orders.get(order_id) # 按订单ID拿订单。没有、或不是外卖渠道，失败。
    if order is None:
        return "找不到订单"
    item = next((i for i in order.items if i.index == item_index), None) # 按索引找这一道菜。没有、或不是数字，失败。
    if item is None:
        return "找不到这道菜"
    if item.status is not ItemStatus.QUEUED:
        return "这道菜不在待上槽队列"
    item.status = ItemStatus.DONE # 这道菜已完成。
    _stamp_if_done(order) # 标记订单已完成
    return None # 返回None，不进行后续处理


def _order_item(world: World, payload: dict[str, Any]):
    order_id = payload.get("order_id")
    try:
        item_index = int(payload.get("item_index"))
    except (TypeError, ValueError):
        return None, None, "缺少 item_index"
    order = world.orders.get(order_id)
    if order is None:
        return None, None, "找不到订单"
    item = next((i for i in order.items if i.index == item_index), None)
    if item is None:
        return None, None, "找不到这道菜"
    return order, item, None


def _vacate_item(world: World, order_id: str, item_index: int) -> None:
    for slot in list(world.slots.values()):
        binding = slot.binding
        if binding is None or binding.order_id != order_id:
            continue
        if binding.item_index == item_index:
            vacate_slot(slot)


def _serve_to_pass(world: World, payload: dict[str, Any]) -> str | None:
    order, item, err = _order_item(world, payload)
    if err:
        return err
    if item.status is not ItemStatus.QUEUED:
        return "这道菜不在待做"
    item.status = ItemStatus.ON_SLOT
    return None


def _return_from_pass(world: World, payload: dict[str, Any]) -> str | None:
    order, item, err = _order_item(world, payload)
    if err:
        return err
    if item.status is not ItemStatus.ON_SLOT:
        return "这道菜不在出餐台"
    _vacate_item(world, order.id, item.index)
    item.status = ItemStatus.QUEUED
    return None


'''
这段函数的对应的场景是服务员在/pass点了可取，成功的话，这道菜就变成done.
若它是这张单最后一道，再给整单盖完成时间戳，失败则一句中文，菜不动。
'''
def _pickup_item(world: World, payload: dict[str, Any]) -> str | None:
    #_order_item 服务员点击可取时只带了order_id + item_index,不是菜名，去厨房快照里把那张单里那道菜找出来。
    order, item, err = _order_item(world, payload)
    if err: # 找不到就直接带回一句err
        return err
    if item.status is not ItemStatus.ON_SLOT:
        return "这道菜还不能已取"
    _vacate_item(world, order.id, item.index) # 如果这道菜曾经绑在某个物理槽上，这里把槽清空，没有绑槽时，这个循环什么也不改。
    item.status = ItemStatus.DONE
    '''
    apply 下一次处理按钮时，会先把 last_flash 清掉，所以它是 一次性备忘，不是长期状态。
    没有这几行，已取照样能完成；没有它只是少了「闪一下给谁看」这份提示数据。
    '''
    world.last_flash = { # 可以把它想成出餐屏上闪一下的提示，不是 queued / on_slot / done 里的任何一格。
        "slot_id": None, # 现在按「这道菜」已取，不绑死 A 或 B。
        "title": f"{order.label()} · {item.name}", # 显示订单号和菜名。
        "kind": "dine_in" if order.channel is Channel.DINE_IN else "delivery", # 堂食还是外卖，方便以后屏上用不同样式
    }
    _stamp_if_done(order) # 最后这道菜变成done，再给它盖一个完成时间戳。
    return None