from kds.models import Channel, ItemStatus, Occupancy, Order, OrderItem, SlotStatus, empty_world
from kds.state_machine import apply


def dine_order() -> Order:
    return Order(
        id="o1",
        channel=Channel.DINE_IN,
        table_no="001",
        items=[OrderItem(0, "酸辣汤"), OrderItem(1, "虾多士")],
    )


def delivery_order() -> Order:
    return Order(
        id="d1",
        channel=Channel.DELIVERY,
        delivery_ref="#1218 1190",
        items=[OrderItem(0, "招牌香锅"), OrderItem(1, "蛋炒饭")],
    )


def test_bind_and_pickup_dine_in():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    assert r.ok
    assert r.world.slots["A"].status is SlotStatus.WAITING
    assert r.world.orders["o1"].items[0].status is ItemStatus.ON_SLOT
    r = apply(r.world, "ManualReady", {"slot_id": "A"})
    assert r.world.slots["A"].status is SlotStatus.READY
    r = apply(r.world, "ManualPickup", {"slot_id": "A"})
    assert r.ok
    assert r.world.slots["A"].status is SlotStatus.EMPTY
    assert r.world.orders["o1"].items[0].status is ItemStatus.DONE
    assert r.world.orders["o1"].items[1].status is ItemStatus.QUEUED


def test_cannot_bind_over_busy_slot():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    r2 = apply(r.world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 1})
    assert not r2.ok
    assert "占用" in (r2.error or "")


def test_unbind_while_occupied_is_unexpected():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "B", "order_id": "o1", "item_index": 0})
    r = apply(r.world, "OccupiedStable", {"slot_id": "B"})
    r = apply(r.world, "Unbind", {"slot_id": "B"})
    assert r.world.slots["B"].binding is None
    assert r.world.slots["B"].status is SlotStatus.UNEXPECTED
    assert r.world.slots["B"].occupancy is Occupancy.OCCUPIED
    assert r.world.orders["o1"].items[0].status is ItemStatus.QUEUED


def test_unbind_returns_to_queue():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    r = apply(r.world, "Unbind", {"slot_id": "A"})
    assert r.world.slots["A"].status is SlotStatus.EMPTY
    assert r.world.orders["o1"].items[0].status is ItemStatus.QUEUED


def test_delivery_bind_and_second_rejected():
    world = empty_world()
    world.orders["d1"] = delivery_order()
    world.orders["d2"] = Order(
        id="d2",
        channel=Channel.DELIVERY,
        delivery_ref="#2",
        items=[OrderItem(0, "云吞汤")],
    )
    r = apply(world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1"})
    assert r.ok
    r2 = apply(r.world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d2"})
    assert not r2.ok
    r3 = apply(r.world, "BindDish", {"slot_id": "D", "order_id": "o1", "item_index": 0})
    assert not r3.ok


def test_empty_stable_does_not_finish_delivery():
    world = empty_world()
    world.orders["d1"] = delivery_order()
    r = apply(world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1"})
    assert r.world.slots["D"].status is SlotStatus.WAITING
    r = apply(r.world, "EmptyStable", {"slot_id": "D"})
    assert r.ok
    assert r.world.slots["D"].status is SlotStatus.WAITING
    assert r.world.slots["D"].hint is None
    r = apply(r.world, "OccupiedStable", {"slot_id": "D"})
    r = apply(r.world, "EmptyStable", {"slot_id": "D"})
    assert r.world.slots["D"].status is SlotStatus.READY
    assert r.world.slots["D"].hint == "looks_empty_confirm_delivery"
    r = apply(r.world, "ConfirmDeliveryDone", {"slot_id": "D"})
    assert r.world.slots["D"].status is SlotStatus.EMPTY
    assert r.world.slots["D"].occupancy is Occupancy.EMPTY
    assert all(i.status is ItemStatus.DONE for i in r.world.orders["d1"].items)


def test_confirm_delivery_clears_occupied_readout():
    world = empty_world()
    world.orders["d1"] = delivery_order()
    r = apply(world, "BindDeliveryOrder", {"slot_id": "D", "order_id": "d1"})
    r = apply(r.world, "OccupiedStable", {"slot_id": "D"})
    assert r.world.slots["D"].occupancy is Occupancy.OCCUPIED
    r = apply(r.world, "ConfirmDeliveryDone", {"slot_id": "D"})
    assert r.ok
    assert r.world.slots["D"].status is SlotStatus.EMPTY
    assert r.world.slots["D"].occupancy is Occupancy.EMPTY
    assert r.world.slots["D"].hint is None


def test_manual_pickup_clears_occupied_readout():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    r = apply(r.world, "OccupiedStable", {"slot_id": "A"})
    r = apply(r.world, "ManualPickup", {"slot_id": "A"})
    assert r.ok
    assert r.world.slots["A"].status is SlotStatus.EMPTY
    assert r.world.slots["A"].occupancy is Occupancy.EMPTY


def test_occupied_waiting_becomes_ready():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "B", "order_id": "o1", "item_index": 0})
    assert r.world.slots["B"].status is SlotStatus.WAITING
    r = apply(r.world, "OccupiedStable", {"slot_id": "B"})
    assert r.world.slots["B"].status is SlotStatus.READY


def test_vision_off_bind_is_ready():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "SetVision", {"enabled": False})
    r = apply(r.world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    assert r.world.slots["A"].status is SlotStatus.READY


def test_turning_vision_off_promotes_waiting():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    assert r.world.slots["A"].status is SlotStatus.WAITING
    r = apply(r.world, "SetVision", {"enabled": False})
    assert r.world.slots["A"].status is SlotStatus.READY


def test_bind_onto_unexpected_slot():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "OccupiedStable", {"slot_id": "A"})
    assert r.world.slots["A"].status is SlotStatus.UNEXPECTED
    r = apply(r.world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    assert r.ok
    assert r.world.slots["A"].status is SlotStatus.READY
    assert r.world.slots["A"].binding.item_index == 0
    assert r.world.orders["o1"].items[0].status is ItemStatus.ON_SLOT



def test_vision_off_ignores_occupancy():
    world = empty_world()
    world.orders["o1"] = dine_order()
    r = apply(world, "BindDish", {"slot_id": "A", "order_id": "o1", "item_index": 0})
    r = apply(r.world, "SetVision", {"slot_id": "A", "enabled": False})
    r = apply(r.world, "OccupiedStable", {"slot_id": "A"})
    r = apply(r.world, "EmptyStable", {"slot_id": "A"})
    assert r.world.slots["A"].status is SlotStatus.READY
    assert r.world.slots["A"].occupancy is Occupancy.UNKNOWN
    assert r.world.orders["o1"].items[0].status is ItemStatus.ON_SLOT


def test_turning_vision_off_clears_stale_occupancy():
    world = empty_world()
    r = apply(world, "OccupiedStable", {"slot_id": "A"})
    assert r.world.slots["A"].occupancy is Occupancy.OCCUPIED
    r = apply(r.world, "SetVision", {"enabled": False})
    assert r.world.slots["A"].occupancy is Occupancy.UNKNOWN
    assert r.world.slots["A"].status is SlotStatus.EMPTY
    assert r.world.slots["A"].vision_enabled is False
    assert all(not s.vision_enabled for s in r.world.slots.values())
    r = apply(r.world, "SetVision", {"enabled": True})
    assert all(s.vision_enabled for s in r.world.slots.values())
