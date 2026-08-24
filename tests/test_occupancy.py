from kds.occupancy import event_for_report, vision_readout
from kds.models import Occupancy, Slot, SlotKind
from kds.service import KitchenPass
from kds.store import Store


def test_report_maps_to_kds_event_only():
    assert event_for_report("occupied") == "OccupiedStable"
    assert event_for_report("empty") == "EmptyStable"
    assert event_for_report("unknown") == "VisionOffline"


def test_readout_hides_stale_occupancy_when_vision_off():
    slot = Slot(id="A", kind=SlotKind.DINE_IN_DISH, occupancy=Occupancy.EMPTY, vision_enabled=False)
    assert vision_readout(slot)["label"] == "视觉关 · 不检测"
    slot.vision_enabled = True
    assert "台上已空" in vision_readout(slot)["label"]


def test_ingest_occupancy_does_not_bind_or_rename(tmp_path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "酸辣汤"}], table_no="001")
    kpass.dispatch("BindDish", {"slot_id": "A", "order_id": order["id"], "item_index": 0})
    snap = kpass.ingest_occupancy("A", "empty")
    slot_a = next(s for s in snap["slots"] if s["id"] == "A")
    assert slot_a["status"] == "WAITING"
    assert slot_a["binding"]["order_id"] == order["id"]
    assert kpass.world.orders[order["id"]].items[0].name == "酸辣汤"
    kpass.ingest_occupancy("A", "occupied")
    snap = kpass.ingest_occupancy("A", "empty")
    slot_a = next(s for s in snap["slots"] if s["id"] == "A")
    assert slot_a["status"] == "EMPTY"
    assert slot_a["binding"] is None
