"""Occupancy is a separate, pluggable module from KDS.

It only answers: this slot looks occupied / empty / unknown.
It never writes table numbers, dish names, or bindings.

KDS consumes occupancy reports as events. A store can run KDS alone
(vision off), occupancy later posting into `/api/occupancy`, or both.

Future camera process (do not put this in the state machine):
1. Open the camera (USB / RTSP).
2. Crop each slot's calibrated rectangle from the frame.
3. Decide occupied vs empty (not which dish).
4. Debounce until the reading is stable, then POST
   `/api/occupancy/{slot_id}` with `{ "occupancy": "occupied"|"empty" }`.
The simulate buttons on /ops send the same POST. Replacing buttons with a
camera means swapping OccupancySource, not rewriting KDS.
"""

from __future__ import annotations

from kds.models import Occupancy, Slot, World

OCCUPANCY_VALUES = {item.value for item in Occupancy}

# Sensor reading -> KDS event name. Occupancy never applies the event itself.
REPORT_TO_EVENT = {
    Occupancy.OCCUPIED.value: "OccupiedStable",
    Occupancy.EMPTY.value: "EmptyStable",
    Occupancy.UNKNOWN.value: "VisionOffline",
}

OCCUPANCY_ZH = {
    Occupancy.UNKNOWN: "尚未上报",
    Occupancy.OCCUPIED: "台上有菜",
    Occupancy.EMPTY: "台上已空",
}


class OccupancySource:
    """Camera (or a test double) implements this. No KDS imports in camera code."""

    def snapshot(self) -> dict[str, Occupancy]:
        raise NotImplementedError


class AlwaysUnknown(OccupancySource):
    def __init__(self, slot_ids: list[str]):
        self.slot_ids = slot_ids

    def snapshot(self) -> dict[str, Occupancy]:
        return {sid: Occupancy.UNKNOWN for sid in self.slot_ids}


def event_for_report(occupancy: str) -> str:
    key = str(occupancy or "").strip().lower()
    if key not in REPORT_TO_EVENT:
        raise ValueError("占位只能是 occupied / empty / unknown")
    return REPORT_TO_EVENT[key]


def decorate_snapshot(snap: dict, world: World) -> dict:
    """KDS snapshot stays KDS; this only stamps occupancy readout on slots."""
    for row in snap.get("slots") or []:
        slot = world.slots.get(row["id"])
        if slot is not None:
            row["vision"] = vision_readout(slot)
    return snap


def vision_readout(slot: Slot) -> dict[str, str | bool]:
    if not slot.vision_enabled:
        return {
            "enabled": False,
            "occupancy": Occupancy.UNKNOWN.value,
            "label": "视觉关 · 不检测",
        }
    return {
        "enabled": True,
        "occupancy": slot.occupancy.value,
        "label": f"检测 · {OCCUPANCY_ZH[slot.occupancy]}",
    }
