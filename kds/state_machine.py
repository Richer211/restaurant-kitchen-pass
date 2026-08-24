from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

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
    return f"未知事件: {name}"


def _stamp_if_done(order) -> None:
    if order is None or order.is_active() or order.completed_at:
        return
    order.completed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slot(world: World, slot_id: str):
    slot = world.slots.get(slot_id)
    if slot is None:
        return None, f"没有槽 {slot_id}"
    return slot, None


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
        item_index = int(payload.get("item_index"))
    except (TypeError, ValueError):
        return "缺少 item_index"
    order = world.orders.get(order_id)
    if order is None or order.channel is not Channel.DINE_IN:
        return "找不到堂食订单"
    item = next((i for i in order.items if i.index == item_index), None)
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
    slot, err = _slot(world, payload.get("slot_id", ""))
    if err:
        return err
    if slot.kind is not SlotKind.DELIVERY_ORDER:
        return f"{slot.id} 不是外卖槽"
    order = world.orders.get(payload.get("order_id"))
    if order is None or order.channel is not Channel.DELIVERY:
        return "找不到外卖订单"
    same_order = bool(slot.binding and slot.binding.order_id == order.id)
    if _busy(slot.status) and not same_order:
        return f"{slot.id} 仍被占用，请先确认上一单结束"
    for other in world.slots.values():
        if (
            other.kind is SlotKind.DELIVERY_ORDER
            and other.id != slot.id
            and other.binding
            and other.binding.order_id == order.id
        ):
            return "这张单已经绑在其他外卖槽"
    raw_index = payload.get("item_index")
    if raw_index is None or raw_index == "":
        queued = [item for item in order.items if item.status is ItemStatus.QUEUED]
        if not queued:
            return "没有待上槽的外卖菜"
        for item in queued:
            item.status = ItemStatus.ON_SLOT
    else:
        try:
            item_index = int(raw_index)
        except (TypeError, ValueError):
            return "缺少 item_index"
        item = next((i for i in order.items if i.index == item_index), None)
        if item is None:
            return "找不到这道菜"
        if item.status is not ItemStatus.QUEUED:
            return "这道菜不在待上槽队列"
        item.status = ItemStatus.ON_SLOT
    slot.binding = Binding(order_id=order.id, item_index=None)
    slot.status = _status_after_bind(slot)
    slot.hint = None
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
        if slot.kind is SlotKind.DELIVERY_ORDER:
            for item in order.items:
                if item.status is ItemStatus.ON_SLOT:
                    item.status = ItemStatus.QUEUED
        elif slot.binding.item_index is not None:
            item = next((i for i in order.items if i.index == slot.binding.item_index), None)
            if item and item.status is ItemStatus.ON_SLOT:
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
    if slot.kind is not SlotKind.DELIVERY_ORDER:
        return f"{slot.id} 不是外卖槽"
    if slot.status not in (SlotStatus.WAITING, SlotStatus.READY):
        return f"{slot.id} 没有进行中的外卖"
    order = world.orders.get(slot.binding.order_id) if slot.binding else None
    if order:
        if any(item.status is ItemStatus.QUEUED for item in order.items):
            return "还有菜没上 D，请先上槽或从订单里删除"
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
    if err:
        return err
    if not slot.vision_enabled:
        return None
    slot.occupancy = Occupancy.EMPTY
    if slot.kind is SlotKind.DINE_IN_DISH and slot.status is SlotStatus.READY:
        _complete_dine_in(world, slot, flash=True)
        return None
    if slot.kind is SlotKind.DELIVERY_ORDER and slot.status is SlotStatus.READY:
        slot.hint = "looks_empty_confirm_delivery"
        return None
    if slot.status is SlotStatus.UNEXPECTED:
        slot.status = SlotStatus.EMPTY
        slot.hint = None
    return None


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
