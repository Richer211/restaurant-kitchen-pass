from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from kds.models import (
    Binding,
    Channel,
    ItemStatus,
    Occupancy,
    Order,
    OrderItem,
    Slot,
    SlotKind,
    SlotStatus,
    World,
    empty_world,
)


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY CHECK (id = 1), json TEXT NOT NULL)"
        )
        self._conn.commit()

    def load(self) -> World | None:
        row = self._conn.execute("SELECT json FROM snapshot WHERE id = 1").fetchone()
        if not row:
            return None
        return world_from_dict(json.loads(row[0]))

    def save(self, world: World) -> None:
        payload = json.dumps(world_to_raw(world), ensure_ascii=False)
        self._conn.execute(
            "INSERT INTO snapshot (id, json) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET json = excluded.json",
            (payload,),
        )
        self._conn.commit()


def world_to_raw(world: World) -> dict:
    return {
        "orders": [o.to_dict() for o in world.orders.values()],
        "slots": [
            {
                **s.to_dict(),
            }
            for s in world.slots.values()
        ],
        "last_flash": world.last_flash,
    }


def world_from_dict(data: dict) -> World:
    world = World()
    for raw in data.get("orders", []):
        items = [
            OrderItem(
                index=int(i["index"]),
                name=i["name"],
                qty=int(i.get("qty", 1)),
                note=i.get("note") or "",
                status=ItemStatus(i.get("status", "queued")),
            )
            for i in raw.get("items", [])
        ]
        order = Order(
            id=raw["id"],
            channel=Channel(raw["channel"]),
            items=items,
            table_no=raw.get("table_no"),
            delivery_ref=raw.get("delivery_ref"),
            created_at=raw.get("created_at") or "",
            completed_at=raw.get("completed_at") or "",
        )
        world.orders[order.id] = order
    for raw in data.get("slots", []):
        binding = None
        if raw.get("binding"):
            binding = Binding(
                order_id=raw["binding"]["order_id"],
                item_index=raw["binding"]["item_index"],
            )
        slot = Slot(
            id=raw["id"],
            kind=SlotKind(raw["kind"]),
            status=SlotStatus(raw["status"]),
            occupancy=Occupancy(raw.get("occupancy", "unknown")),
            vision_enabled=bool(raw.get("vision_enabled", True)),
            hint=raw.get("hint"),
            binding=binding,
        )
        world.slots[slot.id] = slot
    world.last_flash = data.get("last_flash")
    if not world.slots:
        return empty_world()
    return world
