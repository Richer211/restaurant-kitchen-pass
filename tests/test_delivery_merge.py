from pathlib import Path

from kds.models import Binding, Channel, ItemStatus, Order, OrderItem, SlotStatus, empty_world
from kds.service import KitchenPass
from kds.state_machine import apply
from kds.store import Store


def test_same_delivery_ref_add_dishes_stay_queued_until_bind(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    first = kpass.create_order(
        "delivery",
        [{"name": "照烧鸡腿饭"}],
        delivery_ref="#192834",
    )
    kpass.dispatch("BindDeliveryOrder", {"slot_id": "D", "order_id": first["id"], "item_index": 0})
    second = kpass.add_dishes(first["id"], [{"name": "煎饺"}, {"name": "照烧鸡腿饭"}])
    assert second["id"] == first["id"]
    statuses = [i["status"] for i in second["items"]]
    assert statuses == ["on_slot", "queued", "queued"]
    kpass.dispatch("BindDeliveryOrder", {"slot_id": "D", "order_id": first["id"], "item_index": 1})
    kpass.dispatch("BindDeliveryOrder", {"slot_id": "D", "order_id": first["id"], "item_index": 2})
    snap = kpass.snapshot()
    assert snap["queued_delivery"] == []
    slot_d = next(s for s in snap["slots"] if s["id"] == "D")
    assert slot_d["display"]["title"] == "外卖 Delivery #192834"
    assert slot_d["display"]["lines"] == [{"name": "照烧鸡腿饭", "qty": 2}, {"name": "煎饺", "qty": 1}]


def test_create_order_rejects_active_duplicate(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    kpass.create_order("dine_in", [{"name": "酸辣汤"}], table_no="001")
    try:
        kpass.create_order("dine_in", [{"name": "云吞汤"}], table_no="001")
        assert False, "should reject second 整单"
    except ValueError as exc:
        assert "加菜" in str(exc)


def test_square_ids_can_share_table_name(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    first = kpass.create_order(
        "dine_in",
        [{"name": "薄皮包子"}],
        table_no="Take Away 1",
        order_id="sq-old",
    )
    second = kpass.create_order(
        "dine_in",
        [{"name": "Lampung"}],
        table_no="Take Away 1",
        order_id="sq-new",
    )
    assert first["id"] == "sq-old"
    assert second["id"] == "sq-new"
    assert second["table_no"] != first["table_no"]
    assert len(kpass.snapshot()["active_orders"]) == 2


def test_square_completed_lands_in_done_tab(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    paid = kpass.create_order(
        "dine_in",
        [{"name": "烤包子"}],
        table_no="T4",
        order_id="sq-paid",
        square_state="COMPLETED",
    )
    assert paid["completed_at"]
    assert all(i["status"] == "done" for i in paid["items"])
    snap = kpass.snapshot()
    assert snap["active_orders"] == []
    assert snap["done_orders"][0]["id"] == "sq-paid"


def test_square_completed_closes_existing_without_new_items(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    kpass.create_order("dine_in", [{"name": "羊肉串", "qty": 2}], table_no="T8", order_id="sq-old-open")
    kpass.create_order(
        "dine_in",
        [],
        table_no="T8",
        order_id="sq-old-open",
        square_state="COMPLETED",
    )
    snap = kpass.snapshot()
    assert snap["active_orders"] == []
    assert snap["done_orders"][0]["id"] == "sq-old-open"


def test_square_canceled_moves_existing_active_order(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    kpass.create_order("dine_in", [{"name": "烤包子"}], table_no="T4", order_id="sq-cancel")
    skipped = kpass.create_order(
        "dine_in",
        [{"name": "烤包子"}],
        table_no="T9",
        order_id="sq-never-seen",
        square_state="CANCELED",
    )
    assert skipped.get("skipped")
    kpass.create_order(
        "dine_in",
        [{"name": "烤包子"}],
        table_no="T4",
        order_id="sq-cancel",
        square_state="CANCELED",
    )
    snap = kpass.snapshot()
    assert snap["active_orders"] == []
    assert snap["done_orders"][0]["id"] == "sq-cancel"
    assert "sq-never-seen" not in kpass.world.orders


def test_square_paid_moves_existing_active_order(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    kpass.create_order("dine_in", [{"name": "烤包子"}], table_no="T4", order_id="sq-paid")
    kpass.create_order(
        "dine_in",
        [{"name": "烤包子"}],
        table_no="T4",
        order_id="sq-paid",
        square_state="COMPLETED",
    )
    snap = kpass.snapshot()
    assert snap["active_orders"] == []
    assert snap["done_orders"][0]["id"] == "sq-paid"


def test_square_removed_dish_drops_from_pass(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order(
        "dine_in",
        [{"name": "Lampung"}, {"name": "Quikr"}],
        table_no="T15",
        order_id="sq-t15-remove-line",
    )
    kpass.dispatch("ServeToPass", {"order_id": order["id"], "item_index": 0})
    assert kpass.snapshot()["pass_items"][0]["name"] == "Lampung"
    kpass.create_order(
        "dine_in",
        [{"name": "Quikr"}],
        table_no="T15",
        order_id="sq-t15-remove-line",
    )
    snap = kpass.snapshot()
    names = [item["name"] for item in snap["active_orders"][0]["items"]]
    assert names == ["Quikr"]
    assert snap["pass_items"] == []


def test_square_line_note_updates_existing_order(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    kpass.create_order(
        "dine_in",
        [{"name": "Lampung"}],
        table_no="T15",
        order_id="sq-t15-note",
    )
    kpass.create_order(
        "dine_in",
        [{"name": "Lampung", "note": "no meet"}],
        table_no="T15",
        order_id="sq-t15-note",
    )
    items = kpass.snapshot()["active_orders"][0]["items"]
    assert items[0]["name"] == "Lampung"
    assert items[0]["note"] == "no meet"
    assert items[0]["label"] == "Lampung（no meet）"


def test_square_qty_drop_keeps_done_and_queued(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order(
        "dine_in",
        [{"name": "羊肉串", "qty": 3}],
        table_no="T10",
        order_id="sq-qty-drop",
    )
    kpass.dispatch("ServeToPass", {"order_id": order["id"], "item_index": 0})
    kpass.dispatch("PickupItem", {"order_id": order["id"], "item_index": 0})
    kpass.create_order(
        "dine_in",
        [{"name": "羊肉串", "qty": 2}],
        table_no="T10",
        order_id="sq-qty-drop",
    )
    items = kpass.snapshot()["active_orders"][0]["items"]
    by_status = {(row["status"], row["qty"]) for row in items}
    assert by_status == {("done", 1), ("queued", 1)}


def test_add_dishes_to_dine_in(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "虾多士"}], table_no="001")
    updated = kpass.add_dishes(order["id"], [{"name": "云吞汤", "qty": 2}])
    assert [i["name"] for i in updated["items"]] == ["虾多士", "云吞汤", "云吞汤"]
    board = kpass.snapshot()["active_orders"][0]["items"]
    by_name = {row["name"]: row for row in board}
    assert by_name["云吞汤"]["qty"] == 2
    assert by_name["虾多士"]["qty"] == 1


def test_coalesce_same_table_on_load(tmp_path: Path):
    store = Store(tmp_path / "t.sqlite")
    world = empty_world()
    world.orders["a"] = Order(
        id="a",
        channel=Channel.DINE_IN,
        table_no="005",
        items=[OrderItem(0, "红烧肉", status=ItemStatus.ON_SLOT)],
    )
    world.orders["b"] = Order(
        id="b",
        channel=Channel.DINE_IN,
        table_no="005",
        items=[OrderItem(0, "炸鸡")],
    )
    world.slots["C"].binding = Binding(order_id="a", item_index=0)
    world.slots["C"].status = SlotStatus.READY
    store.save(world)
    kpass = KitchenPass(store)
    board = kpass.snapshot()["active_orders"]
    assert len(board) == 1
    names = {row["name"] for row in board[0]["items"]}
    assert names == {"红烧肉", "炸鸡"}
    assert kpass.world.slots["C"].binding.order_id == board[0]["id"]


def test_second_delivery_order_still_blocked():
    world = empty_world()
    world.orders["d1"] = Order(
        id="d1",
        channel=Channel.DELIVERY,
        delivery_ref="#1",
        items=[OrderItem(0, "A")],
    )
    world.orders["d2"] = Order(
        id="d2",
        channel=Channel.DELIVERY,
        delivery_ref="#2",
        items=[OrderItem(0, "B")],
    )
    r = apply(world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1"})
    r2 = apply(r.world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d2"})
    assert not r2.ok


def test_remove_wrong_queued_dish(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order(
        "dine_in",
        [{"name": "虾多士"}, {"name": "红烧鱼，土豆烧牛肉"}, {"name": "云吞汤"}],
        table_no="001",
    )
    kpass.remove_dishes(order["id"], [1])
    names = [i.name for i in kpass.world.orders[order["id"]].items]
    assert names == ["虾多士", "云吞汤"]


def test_remove_on_slot_frees_dine_in_slot(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "酸辣汤"}, {"name": "云吞汤"}], table_no="001")
    kpass.dispatch("BindDish", {"slot_id": "A", "order_id": order["id"], "item_index": 0})
    kpass.remove_dishes(order["id"], [0])
    assert kpass.world.slots["A"].status is SlotStatus.EMPTY
    assert kpass.world.slots["A"].binding is None
    assert [i.name for i in kpass.world.orders[order["id"]].items] == ["云吞汤"]


def test_remove_last_dish_drops_order(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "酸辣汤"}], table_no="001")
    kpass.remove_dishes(order["id"], [0])
    assert order["id"] not in kpass.world.orders
    assert kpass.snapshot()["active_orders"] == []


def test_cancel_order_unbinds_slots(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "酸辣汤"}, {"name": "云吞汤"}], table_no="001")
    kpass.dispatch("BindDish", {"slot_id": "A", "order_id": order["id"], "item_index": 0})
    kpass.cancel_order(order["id"])
    assert order["id"] not in kpass.world.orders
    assert kpass.world.slots["A"].binding is None
    assert kpass.world.slots["A"].status is SlotStatus.EMPTY
    assert kpass.snapshot()["active_orders"] == []


def test_reset_and_empty_slot_picks_up_dine_in(tmp_path: Path):
    kpass = KitchenPass(Store(tmp_path / "t.sqlite"))
    order = kpass.create_order("dine_in", [{"name": "酸辣汤"}], table_no="001")
    kpass.dispatch("BindDish", {"slot_id": "A", "order_id": order["id"], "item_index": 0})
    kpass.dispatch("OccupiedStable", {"slot_id": "A"})
    kpass.dispatch("EmptyStable", {"slot_id": "A"})
    assert kpass.world.slots["A"].status is SlotStatus.EMPTY
    assert kpass.world.orders[order["id"]].items[0].status.value == "done"
    kpass.reset()
    assert kpass.snapshot()["active_orders"] == []
    assert all(s["status"] == "EMPTY" for s in kpass.snapshot()["slots"])
