from __future__ import annotations

from datetime import datetime, timezone
from collections import deque
from uuid import uuid4

from kds.models import Channel, ItemStatus, Order, OrderItem, SlotKind, World, empty_world
from kds.occupancy import AlwaysUnknown, OccupancySource, event_for_report
from kds.state_machine import apply, vacate_slot
from kds.store import Store


def _norm_ref(ref: str) -> str:
    return " ".join(ref.strip().split())


def _parse_items(items: list[dict], start_index: int = 0) -> list[OrderItem]:
    parsed: list[OrderItem] = []
    idx = start_index
    for raw in items:
        name = str(raw.get("name") or "").strip()
        if not name:
            raise ValueError("菜名不能为空")
        qty = int(raw.get("qty") or 1)
        if qty < 1:
            raise ValueError("数量至少为 1")
        if qty > 20:
            raise ValueError("一次数量太多")
        note = str(raw.get("note") or "").strip()
        for _ in range(qty):
            parsed.append(OrderItem(index=idx, name=name, qty=1, note=note))
            idx += 1
    return parsed


class KitchenPass:
    def __init__(self, store: Store, occupancy: OccupancySource | None = None):
        self.store = store
        loaded = store.load()
        self.world: World = loaded if loaded and loaded.slots else empty_world()
        self._coalesce_split_orders()
        self.store.save(self.world)
        self.occupancy = occupancy or AlwaysUnknown(list(self.world.slots))

    def snapshot(self) -> dict:
        snap = self.world.to_dict()
        from kds.occupancy import decorate_snapshot

        return decorate_snapshot(snap, self.world)

    def _delivery_slot_for(self, order_id: str):
        for slot in self.world.slots.values():
            if (
                slot.kind is SlotKind.DELIVERY_ORDER
                and slot.binding
                and slot.binding.order_id == order_id
            ):
                return slot
        return None

    def _active_delivery(self, delivery_ref: str) -> Order | None:
        want = _norm_ref(delivery_ref)
        for order in self.world.orders.values():
            if (
                order.channel is Channel.DELIVERY
                and order.is_active()
                and _norm_ref(order.delivery_ref or "") == want
            ):
                return order
        return None

    def _active_dine_in(self, table_no: str) -> Order | None:
        want = (table_no or "").strip()
        for order in self.world.orders.values():
            if (
                order.channel is Channel.DINE_IN
                and order.is_active()
                and (order.table_no or "").strip() == want
            ):
                return order
        return None

    def _slots_for_order(self, order_id: str):
        return [
            slot
            for slot in self.world.slots.values()
            if slot.binding and slot.binding.order_id == order_id
        ]

    def _merge_order_into(self, keeper: Order, other: Order, stack_delivery: bool) -> None:
        force_on_slot = stack_delivery and self._delivery_slot_for(keeper.id) is not None
        index_map: dict[int, int] = {}
        for item in other.items:
            old = item.index
            item.index = keeper.next_index()
            index_map[old] = item.index
            if force_on_slot and item.status is not ItemStatus.DONE:
                item.status = ItemStatus.ON_SLOT
            keeper.items.append(item)
        for slot in self._slots_for_order(other.id):
            slot.binding.order_id = keeper.id  # type: ignore[union-attr]
            if slot.binding.item_index is not None:  # type: ignore[union-attr]
                slot.binding.item_index = index_map.get(slot.binding.item_index, slot.binding.item_index)
        del self.world.orders[other.id]

    def _coalesce_split_orders(self) -> None:
        self._coalesce_groups(
            [
                o
                for o in self.world.orders.values()
                if o.channel is Channel.DELIVERY and o.is_active() and o.delivery_ref
            ],
            key=lambda o: _norm_ref(o.delivery_ref or ""),
            stack_delivery=True,
        )
        self._coalesce_groups(
            [
                o
                for o in self.world.orders.values()
                if o.channel is Channel.DINE_IN and o.is_active() and o.table_no
            ],
            key=lambda o: (o.table_no or "").strip(),
            stack_delivery=False,
        )

    def _coalesce_groups(self, orders: list[Order], key, stack_delivery: bool) -> None:
        groups: dict[str, list[Order]] = {}
        for order in orders:
            groups.setdefault(key(order), []).append(order)
        for bunch in groups.values():
            if len(bunch) < 2:
                continue
            bound = [o for o in bunch if self._slots_for_order(o.id)]
            keeper = bound[0] if bound else sorted(bunch, key=lambda o: o.created_at or o.id)[0]
            for other in bunch:
                if other.id == keeper.id:
                    continue
                self._merge_order_into(keeper, other, stack_delivery=stack_delivery)

    def _complete_from_square(self, order: Order) -> None:
        for slot in self._slots_for_order(order.id):
            vacate_slot(slot)
        for item in order.items:
            item.status = ItemStatus.DONE
        if not order.completed_at:
            order.completed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _drop_live_indexes(self, order: Order, indexes: set[int]) -> None:
        if not indexes:
            return
        for slot in list(self.world.slots.values()):
            binding = slot.binding
            if binding is None or binding.order_id != order.id:
                continue
            if binding.item_index in indexes:
                vacate_slot(slot)
        order.items = [item for item in order.items if item.index not in indexes]

    def _merge_square_items(self, order: Order, items: list[dict]) -> None:
        incoming = _parse_items(items, start_index=order.next_index()) if items else []
        notes = {}
        for item in incoming:
            notes.setdefault(item.name, deque()).append(item.note)
        for item in order.items:
            if item.status is ItemStatus.DONE:
                continue
            queued = notes.get(item.name)
            if queued:
                item.note = queued.popleft()

        want: dict[str, int] = {}
        for item in incoming:
            want[item.name] = want.get(item.name, 0) + max(item.qty, 1)

        done_count: dict[str, int] = {}
        for item in order.items:
            if item.status is ItemStatus.DONE:
                done_count[item.name] = done_count.get(item.name, 0) + max(item.qty, 1)

        names = {item.name for item in order.items} | set(want)
        keep_live = {name: max(0, want.get(name, 0) - done_count.get(name, 0)) for name in names}

        live = [item for item in order.items if item.status is not ItemStatus.DONE]
        live.sort(key=lambda item: 0 if item.status is ItemStatus.QUEUED else 1)
        used: dict[str, int] = {}
        drop: set[int] = set()
        for item in live:
            taken = used.get(item.name, 0)
            cap = keep_live.get(item.name, 0)
            qty = max(item.qty, 1)
            if taken + qty <= cap:
                used[item.name] = taken + qty
            else:
                drop.add(item.index)
        self._drop_live_indexes(order, drop)

        have: dict[str, int] = {}
        for item in order.items:
            have[item.name] = have.get(item.name, 0) + max(item.qty, 1)
        extras: list[OrderItem] = []
        for item in incoming:
            left = have.get(item.name, 0)
            if left > 0:
                have[item.name] = left - 1
                continue
            extras.append(item)
        if extras:
            order.items.extend(extras)

    def create_order(
        self,
        channel: str,
        items: list[dict],
        table_no: str | None = None,
        delivery_ref: str | None = None,
        order_id:str | None = None,
        square_state: str | None = None,
    ) -> dict:
        ch = Channel(channel)
        table = (table_no or "").strip() or None
        ref = _norm_ref(delivery_ref) if delivery_ref else None
        state = (square_state or "").upper()
        paid = state in ("COMPLETED", "CANCELED")
        if order_id:
            existing = self.world.orders.get(order_id)
            if existing:
                if paid:
                    self._complete_from_square(existing)
                else:
                    self._merge_square_items(existing, items)
                    if not existing.items:
                        del self.world.orders[existing.id]
                        self.store.save(self.world)
                        return {"id": order_id, "removed": True}
                self.store.save(self.world)
                return existing.to_dict()
            if state == "CANCELED":
                return {"id": order_id, "skipped": True}
        if ch is Channel.DINE_IN and not table:
            raise ValueError("堂食必须填桌号")
        if ch is Channel.DELIVERY and not ref:
            raise ValueError("外卖必须填单号")
        if not items:
            raise ValueError("至少一道菜")
        if not order_id:
            if ch is Channel.DINE_IN:
                existing = self._active_dine_in(table or "")
                if existing:
                    raise ValueError(f"桌 {existing.table_no} 已有进行中订单，请用加菜")
            if ch is Channel.DELIVERY:
                existing = self._active_delivery(ref or "")
                if existing:
                    raise ValueError(f"{existing.label()} 已有进行中订单，请用加菜")
        elif ch is Channel.DINE_IN and table and self._active_dine_in(table):
            table = f"{table} · {order_id[-4:]}"
        elif ch is Channel.DELIVERY and ref and self._active_delivery(ref):
            ref = f"{ref} · {order_id[-4:]}"

        parsed = _parse_items(items)
        if paid:
            for item in parsed:
                item.status = ItemStatus.DONE
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        order = Order(
            id= order_id or uuid4().hex[:10],
            channel=ch,
            items=parsed,
            table_no=table,
            delivery_ref=ref,
            created_at=now,
            completed_at=now if paid else "",
        )
        self.world.orders[order.id] = order
        self.store.save(self.world)
        return order.to_dict()

    def add_dishes(self, order_id: str, items: list[dict]) -> dict:
        order = self.world.orders.get(order_id)
        if order is None or not order.is_active():
            raise ValueError("没有进行中的订单可加菜")
        if not items:
            raise ValueError("至少一道菜")
        incoming = _parse_items(items, start_index=order.next_index())
        order.items.extend(incoming)
        self.store.save(self.world)
        return order.to_dict()

    def remove_dishes(self, order_id: str, item_indexes: list[int]) -> dict:
        order = self.world.orders.get(order_id)
        if order is None:
            raise ValueError("找不到订单")
        want = {int(i) for i in item_indexes}
        targets = [item for item in order.items if item.index in want]
        if not targets:
            raise ValueError("找不到要删除的菜")
        if any(item.status is ItemStatus.DONE for item in targets):
            raise ValueError("已取的菜不能删除")

        for slot in list(self.world.slots.values()):
            binding = slot.binding
            if binding is None or binding.order_id != order.id:
                continue
            if slot.kind is SlotKind.DINE_IN_DISH and binding.item_index in want:
                vacate_slot(slot)

        order.items = [item for item in order.items if item.index not in want]

        if not order.is_active() or (
            order.channel is Channel.DELIVERY
            and not any(item.status is ItemStatus.ON_SLOT for item in order.items)
        ):
            for slot in self._slots_for_order(order.id):
                vacate_slot(slot)

        if not order.items:
            del self.world.orders[order.id]
            self.store.save(self.world)
            return {"id": order_id, "removed": True}

        self.store.save(self.world)
        return order.to_dict()

    def cancel_order(self, order_id: str) -> dict:
        order = self.world.orders.get(order_id)
        if order is None:
            raise ValueError("找不到订单")
        for slot in self._slots_for_order(order.id):
            vacate_slot(slot)
        del self.world.orders[order.id]
        self.store.save(self.world)
        return {"id": order_id, "removed": True}

    def ingest_occupancy(self, slot_id: str, occupancy: str) -> dict:
        """Occupancy module entry: a sensor report, not a kitchen button."""
        return self.dispatch(event_for_report(occupancy), {"slot_id": slot_id})

    def reset(self) -> dict:
        self.world = empty_world()
        self.store.save(self.world)
        return self.snapshot()

    def dispatch(self, name: str, payload: dict | None = None) -> dict:
        result = apply(self.world, name, payload)  # type: ignore[arg-type]
        if not result.ok:
            raise ValueError(result.error)
        self.world = result.world
        self.store.save(self.world)
        return self.snapshot()
