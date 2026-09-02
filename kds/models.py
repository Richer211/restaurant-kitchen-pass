from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Literal


class Channel(str, Enum):
    DINE_IN = "dine_in"
    DELIVERY = "delivery"


class SlotKind(str, Enum):
    DINE_IN_DISH = "dine_in_dish"
    DELIVERY_ORDER = "delivery_order"


class SlotStatus(str, Enum):
    EMPTY = "EMPTY"
    WAITING = "WAITING"
    READY = "READY"
    PICKED_UP = "PICKED_UP"
    UNEXPECTED = "UNEXPECTED"


class Occupancy(str, Enum):
    UNKNOWN = "unknown"
    OCCUPIED = "occupied"
    EMPTY = "empty"


class ItemStatus(str, Enum):
    QUEUED = "queued"
    ON_SLOT = "on_slot"
    DONE = "done"


@dataclass
class OrderItem:
    index: int
    name: str
    qty: int = 1
    note: str = ""
    status: ItemStatus = ItemStatus.QUEUED

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass
class Order:
    id: str
    channel: Channel
    items: list[OrderItem]
    table_no: str | None = None
    delivery_ref: str | None = None
    created_at: str = ""
    completed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "channel": self.channel.value,
            "table_no": self.table_no,
            "delivery_ref": self.delivery_ref,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "items": [i.to_dict() for i in self.items],
            "label": self.label(),
        }

    def label(self) -> str:
        if self.channel is Channel.DINE_IN:
            return f"桌 Table {self.table_no or '?'}"
        return f"外卖 Delivery {self.delivery_ref or self.id}"

    def is_active(self) -> bool:
        return any(i.status is not ItemStatus.DONE for i in self.items)

    def next_index(self) -> int:
        return max((i.index for i in self.items), default=-1) + 1


@dataclass
class Binding: # 绑定关系，订单和菜的索引。
    order_id: str
    item_index: int | None  # None = whole delivery order

    def to_dict(self) -> dict[str, Any]: # 把绑定关系转换为字典，方便传输。
        return {"order_id": self.order_id, "item_index": self.item_index}


@dataclass
class Slot: # 槽，槽ID，槽类型，槽状态，槽占用情况，槽可见性，槽提示，槽绑定关系。
    id: str
    kind: SlotKind
    status: SlotStatus = SlotStatus.EMPTY
    occupancy: Occupancy = Occupancy.UNKNOWN
    vision_enabled: bool = True
    hint: str | None = None
    binding: Binding | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "status": self.status.value,
            "occupancy": self.occupancy.value,
            "vision_enabled": self.vision_enabled,
            "hint": self.hint,
            "binding": self.binding.to_dict() if self.binding else None,
        }


@dataclass
class World: # 世界，订单，槽，最后闪烁。
    orders: dict[str, Order] = field(default_factory=dict)
    slots: dict[str, Slot] = field(default_factory=dict)
    last_flash: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        queued_dine: list[dict[str, Any]] = []
        queued_delivery: list[dict[str, Any]] = []
        for order in self.orders.values():
            if order.channel is Channel.DINE_IN:
                for item in order.items:
                    if item.status is ItemStatus.QUEUED:
                        queued_dine.append(
                            {
                                "order_id": order.id,
                                "item_index": item.index,
                                "table_no": order.table_no,
                                "name": item.name,
                                "qty": item.qty,
                                "note": item.note,
                                "label": f"{order.label()} · {item.name}",
                            }
                        )
            elif order.channel is Channel.DELIVERY and order.is_active():
                if all(i.status is ItemStatus.QUEUED for i in order.items):
                    queued_delivery.append(order.to_dict())

        slots_out = []
        for slot in self.slots.values():
            row = slot.to_dict()
            row["display"] = display_for_slot(self, slot)
            slots_out.append(row)

        return {
            "slots": slots_out,
            "orders": [o.to_dict() for o in self.orders.values()],
            "active_orders": active_orders_view(self),
            "done_orders": done_orders_view(self),
            "queued_dine_in": queued_dine,
            "queued_delivery": queued_delivery,
            "pass_items": pass_items_view(self),
            "last_flash": self.last_flash,
        }


ITEM_STATUS_ZH = {
    ItemStatus.QUEUED: "待做 To cook",
    ItemStatus.ON_SLOT: "可取 Ready",
    ItemStatus.DONE: "已取 Collected",
}


def _slot_holding(world: World, order: Order, item: OrderItem) -> Slot | None:
    for slot in world.slots.values():
        binding = slot.binding
        if binding is None or binding.order_id != order.id:
            continue
        if slot.kind is SlotKind.DELIVERY_ORDER:
            return slot
        if binding.item_index == item.index:
            return slot
    return None


def item_board_row(world: World, order: Order, item: OrderItem) -> dict[str, Any]:
    slot = _slot_holding(world, order, item)
    if item.status is ItemStatus.ON_SLOT and slot is not None and slot.status is SlotStatus.WAITING:
        status_zh = "等待 Waiting"
    else:
        status_zh = ITEM_STATUS_ZH[item.status]
    extra = f"（{item.note}）" if item.note else ""
    return {
        "name": item.name,
        "note": item.note or "",
        "qty": max(item.qty, 1),
        "status": item.status.value,
        "status_zh": status_zh,
        "slot_id": slot.id if slot and item.status is ItemStatus.ON_SLOT else None,
        "item_index": item.index,
        "label": f"{item.name}{extra}",
    }


def grouped_board_items(world: World, order: Order) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    index: dict[tuple[str, str, str, str | None, str], int] = {}
    for item in order.items:
        row = item_board_row(world, order, item)
        key = (row["name"], row["note"], row["status"], row["slot_id"], row["status_zh"])
        if key not in index:
            index[key] = len(groups)
            groups.append({**row, "indexes": [item.index]})
        else:
            groups[index[key]]["qty"] += row["qty"]
            groups[index[key]]["indexes"].append(item.index)
    return groups


def order_board_row(world: World, order: Order) -> dict[str, Any]:
    row = order.to_dict()
    row["items"] = grouped_board_items(world, order)
    row["done_count"] = sum(max(i.qty, 1) for i in order.items if i.status is ItemStatus.DONE)
    row["item_count"] = sum(max(i.qty, 1) for i in order.items)
    return row


def active_orders_view(world: World) -> list[dict[str, Any]]:
    return [order_board_row(world, order) for order in world.orders.values() if order.is_active()]


def done_orders_view(world: World) -> list[dict[str, Any]]:
    done = [order for order in world.orders.values() if order.items and not order.is_active()]
    done.sort(key=lambda o: o.completed_at or o.created_at, reverse=True)
    return [order_board_row(world, order) for order in done]


def pass_items_view(world: World) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    index: dict[tuple[str, str, str], int] = {}
    for order in world.orders.values():
        for item in order.items:
            if item.status is not ItemStatus.ON_SLOT:
                continue
            key = (order.id, item.name, item.note or "")
            if key not in index:
                index[key] = len(rows)
                rows.append(
                    {
                        "order_id": order.id,
                        "item_index": item.index,
                        "indexes": [item.index],
                        "label": order.label(),
                        "name": item.name,
                        "qty": max(item.qty, 1),
                        "note": item.note or "",
                        "channel": order.channel.value,
                    }
                )
                continue
            row = rows[index[key]]
            row["qty"] += max(item.qty, 1)
            row["indexes"].append(item.index)
    return rows


def grouped_dish_lines(items: list[OrderItem]) -> list[dict[str, Any]]:
    counts: dict[tuple[str, str], int] = {}
    order_keys: list[tuple[str, str]] = []
    for item in items:
        if item.status is ItemStatus.DONE:
            continue
        key = (item.name, item.note or "")
        if key not in counts:
            order_keys.append(key)
        counts[key] = counts.get(key, 0) + max(item.qty, 1)
    lines: list[dict[str, Any]] = []
    for name, note in order_keys:
        extra = f"（{note}）" if note else ""
        lines.append({"name": f"{name}{extra}", "qty": counts[(name, note)]})
    return lines


def display_for_slot(world: World, slot: Slot) -> dict[str, Any]:
    def view(*, title: str, subtitle: str = "", kicker: str = "", headline: str = "", lines: list | None = None, tone: str = "empty"):
        return {
            "title": title,
            "subtitle": subtitle,
            "kicker": kicker,
            "headline": headline,
            "lines": lines or [],
            "tone": tone,
        }

    if slot.status is SlotStatus.UNEXPECTED:
        return view(title="有菜未绑定 Unbound", headline="有菜未绑定 Unbound", subtitle="请补绑 Bind it", tone="warn")
    if slot.binding is None:
        return view(title="空闲 Idle", tone="empty")
    order = world.orders.get(slot.binding.order_id)
    if order is None:
        return view(title=slot.id, headline="订单丢失 Missing order", tone="warn")
    if order.channel is Channel.DELIVERY:
        on_slot = [item for item in order.items if item.status is ItemStatus.ON_SLOT]
        return view(
            title=order.label(),
            kicker=order.delivery_ref or order.id,
            lines=grouped_dish_lines(on_slot),
            tone=slot.status.value.lower(),
        )
    item = next((i for i in order.items if i.index == slot.binding.item_index), None)
    name = item.name if item else "?"
    extra = f"（{item.note}）" if item and item.note else ""
    dish = f"{name}{extra}"
    return view(
        title=f"{order.label()} · {dish}",
        kicker=order.label(),
        headline=dish,
        tone=slot.status.value.lower(),
    )


DEFAULT_SLOT_CONFIG: list[tuple[str, SlotKind]] = [
    ("A", SlotKind.DINE_IN_DISH),
    ("B", SlotKind.DINE_IN_DISH),
]


def empty_world(slot_config: list[tuple[str, SlotKind]] | None = None) -> World:
    cfg = slot_config or DEFAULT_SLOT_CONFIG # 如果没有提供 slot_config，则使用默认配置
    return World(slots={sid: Slot(id=sid, kind=kind) for sid, kind in cfg}) # 创建一个世界，slots 是一个字典，键是槽ID，值是槽对象


EventName = Literal[
    "BindDish",
    "BindDeliveryOrder",
    "Unbind",
    "ManualReady",
    "ManualPickup",
    "ConfirmDeliveryDone",
    "SetVision",
    "OccupiedStable",
    "EmptyStable",
    "VisionOffline",
    "MarkItemDone",
    "ServeToPass",
    "ReturnFromPass",
    "PickupItem",
]
