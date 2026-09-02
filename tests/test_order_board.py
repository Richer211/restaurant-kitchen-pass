from kds.models import Channel, ItemStatus, Order, OrderItem, SlotStatus, empty_world
from kds.state_machine import apply


def dine_order() -> Order:
    return Order(
        id="o1",
        channel=Channel.DINE_IN,
        table_no="005",
        items=[OrderItem(0, "酸汤肥牛"), OrderItem(1, "炸鸡"), OrderItem(2, "西红柿汤")],
    )


def test_active_orders_follow_dish_lifecycle():
    world = empty_world()
    world.orders["o1"] = dine_order()
    board = world.to_dict()["active_orders"]
    assert len(board) == 1
    assert board[0]["label"] == "桌 Table 005"
    assert [i["status_zh"] for i in board[0]["items"]] == ["待做 To cook", "待做 To cook", "待做 To cook"]

    r = apply(world, "BindDish", {"slot_id": "C", "order_id": "o1", "item_index": 0})
    row = r.world.to_dict()["active_orders"][0]["items"][0]
    assert row["status"] == "on_slot"
    assert row["status_zh"] == "等待 Waiting"
    assert row["slot_id"] == "C"
    r = apply(r.world, "OccupiedStable", {"slot_id": "C"})
    row = r.world.to_dict()["active_orders"][0]["items"][0]
    assert row["status_zh"] == "可取 Ready"

    r = apply(r.world, "ManualPickup", {"slot_id": "C"})
    items = r.world.to_dict()["active_orders"][0]["items"]
    assert items[0]["status_zh"] == "已取 Collected"
    assert items[0]["slot_id"] is None
    assert items[1]["status_zh"] == "待做 To cook"
    assert r.world.to_dict()["active_orders"][0]["done_count"] == 1


def test_finished_order_leaves_the_board():
    world = empty_world()
    world.orders["o1"] = Order(
        id="o1",
        channel=Channel.DINE_IN,
        table_no="001",
        items=[OrderItem(0, "酸辣汤")],
    )
    r = apply(world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    r = apply(r.world, "ManualPickup", {"slot_id": "A"})
    assert r.world.to_dict()["active_orders"] == []
    done = r.world.to_dict()["done_orders"]
    assert len(done) == 1
    assert done[0]["label"] == "桌 Table 001"
    assert done[0]["items"][0]["status"] == "done"
    assert r.world.orders["o1"].completed_at


def test_delivery_board_shows_slot_d():
    world = empty_world()
    world.orders["d1"] = Order(
        id="d1",
        channel=Channel.DELIVERY,
        delivery_ref="#192834",
        items=[OrderItem(0, "照烧鸡腿饭"), OrderItem(1, "煎饺")],
    )
    r = apply(world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1"})
    board = r.world.to_dict()["active_orders"][0]
    assert board["label"] == "外卖 Delivery #192834"
    assert all(i["status_zh"] == "等待 Waiting" and i["slot_id"] == "D" for i in board["items"])


def test_delivery_bind_one_dish_at_a_time():
    world = empty_world()
    world.orders["d1"] = Order(
        id="d1",
        channel=Channel.DELIVERY,
        delivery_ref="#19182",
        items=[OrderItem(0, "皮皮虾"), OrderItem(1, "椒盐虾")],
    )
    r = apply(world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1", "item_index": 0})
    assert r.ok
    assert r.world.orders["d1"].items[0].status is ItemStatus.ON_SLOT
    assert r.world.orders["d1"].items[1].status is ItemStatus.QUEUED
    assert r.world.slots["D"].status is SlotStatus.WAITING
    lines = r.world.to_dict()["slots"]
    slot_d = next(s for s in lines if s["id"] == "D")
    assert slot_d["display"]["lines"] == [{"name": "皮皮虾", "qty": 1}]
    r = apply(r.world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1", "item_index": 1})
    assert r.ok
    assert all(i.status is ItemStatus.ON_SLOT for i in r.world.orders["d1"].items)
    slot_d = next(s for s in r.world.to_dict()["slots"] if s["id"] == "D")
    assert slot_d["display"]["lines"] == [{"name": "皮皮虾", "qty": 1}, {"name": "椒盐虾", "qty": 1}]


def test_confirm_delivery_blocked_while_dishes_still_queued():
    world = empty_world()
    world.orders["d1"] = Order(
        id="d1",
        channel=Channel.DELIVERY,
        delivery_ref="#19182",
        items=[OrderItem(0, "皮皮虾"), OrderItem(1, "椒盐虾")],
    )
    r = apply(world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1", "item_index": 0})
    r2 = apply(r.world, "ConfirmDeliveryDone", {"slot_id": "D"})
    assert not r2.ok
    assert "没上 D" in (r2.error or "")


def test_board_groups_same_dish_quantity():
    world = empty_world()
    world.orders["o1"] = Order(
        id="o1",
        channel=Channel.DINE_IN,
        table_no="001",
        items=[
            OrderItem(0, "虾多士"),
            OrderItem(1, "酸辣汤", note="西方"),
            OrderItem(2, "虾多士"),
        ],
    )
    rows = world.to_dict()["active_orders"][0]["items"]
    assert [(r["label"], r["qty"], r["indexes"]) for r in rows] == [
        ("虾多士", 2, [0, 2]),
        ("酸辣汤（西方）", 1, [1]),
    ]

