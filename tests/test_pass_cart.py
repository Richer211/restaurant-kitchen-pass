from kds.models import ItemStatus
from kds.service import KitchenPass
from kds.store import Store


def test_serve_return_pickup_without_slots(tmp_path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "馄饨"}, {"name": "凉粉"}], table_no="T1")
    kpass.dispatch("ServeToPass", {"order_id": order["id"], "item_index": 0})
    snap = kpass.snapshot()
    assert len(snap["pass_items"]) == 1
    assert snap["pass_items"][0]["name"] == "馄饨"
    assert snap["active_orders"][0]["items"][0]["status"] == "on_slot"

    kpass.dispatch("ReturnFromPass", {"order_id": order["id"], "item_index": 0})
    assert kpass.snapshot()["pass_items"] == []
    assert kpass.world.orders[order["id"]].items[0].status is ItemStatus.QUEUED

    kpass.dispatch("ServeToPass", {"order_id": order["id"], "item_index": 0})
    kpass.dispatch("PickupItem", {"order_id": order["id"], "item_index": 0})
    snap = kpass.snapshot()
    assert snap["pass_items"] == []
    assert kpass.world.orders[order["id"]].items[0].status is ItemStatus.DONE
    assert kpass.world.orders[order["id"]].is_active()


def test_serve_grouped_quantity_all_at_once(tmp_path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "羊肉串", "qty": 5}], table_no="T10")
    grouped = next(i for i in kpass.snapshot()["active_orders"][0]["items"] if i["name"] == "羊肉串")
    assert grouped["qty"] == 5
    assert grouped["indexes"] == [0, 1, 2, 3, 4]
    for item_index in grouped["indexes"]:
        kpass.dispatch("ServeToPass", {"order_id": order["id"], "item_index": item_index})
    snap = kpass.snapshot()
    assert len(snap["pass_items"]) == 1
    assert snap["pass_items"][0]["name"] == "羊肉串"
    assert snap["pass_items"][0]["qty"] == 5
    assert snap["pass_items"][0]["indexes"] == [0, 1, 2, 3, 4]
