from learn.fetch_square import _catalog_names_for_item
from learn.kitchen_skip import skip_kitchen_item
from learn.square_to_kds_order import square_to_kds_order


def test_skip_store_menu_categories():
    assert skip_kitchen_item("Any", ["Dessert"])
    assert skip_kitchen_item("Any", ["Desserts"])
    assert skip_kitchen_item("Any", ["Refreshing Coolers"])
    assert skip_kitchen_item("Any", ["Bottled & Draught Beer"])
    assert skip_kitchen_item("Any", ["Bottled Beer"])
    assert skip_kitchen_item("Any", ["Draught Beer"])
    assert skip_kitchen_item("Any", ["Hot Drinks"])
    assert skip_kitchen_item("Any", ["Wine"])
    assert skip_kitchen_item("Any", ["Tap Water"])
    assert skip_kitchen_item("Any", ["Beverage"])
    assert skip_kitchen_item("Any", ["Bag/take away box"])
    assert skip_kitchen_item("Any", ["Bag/ take away box"])
    assert skip_kitchen_item("Any", ["take away bag /box"])
    assert not skip_kitchen_item("Quikr", ["Mains"])
    assert not skip_kitchen_item("Quikr")


def test_skip_by_type_not_single_sku():
    assert skip_kitchen_item("Large Heineken")  # alcohol
    assert skip_kitchen_item("Organic Pinot Grigio")
    assert skip_kitchen_item("Salted Milk Tea 奶茶")  # drink
    assert skip_kitchen_item("Tap Water")
    assert skip_kitchen_item("Bag / Take Away box")  # packaging
    assert skip_kitchen_item("Fig Jam Yogurt")  # dessert
    assert skip_kitchen_item("7Up")
    assert skip_kitchen_item("Organic Toro Loco")
    assert skip_kitchen_item("Fanta")
    assert skip_kitchen_item("House Red", ["Wine"])
    assert skip_kitchen_item("Chef Special", ["Desserts"])
    assert skip_kitchen_item("Unknown Cup", ["Soft Drinks"])
    assert skip_kitchen_item("Honey Mint Tea")
    assert skip_kitchen_item("Hotan Herbal Tea")
    assert skip_kitchen_item("Coffee")
    assert skip_kitchen_item("Birra Moretti")
    assert skip_kitchen_item("2 for £10 Wusu")
    assert not skip_kitchen_item("Quikr")
    assert not skip_kitchen_item("Quikr", ["Mains"])
    assert not skip_kitchen_item("Lampung")
    assert not skip_kitchen_item("宫保鸡丁")


def test_square_order_drops_drink_type():
    got = square_to_kds_order({
        "id": "order-1",
        "ticket_name": "T15",
        "line_items": [
            {"name": "Quikr", "quantity": "1"},
            {"name": "Fanta", "quantity": "1"},
            {"name": "Tap Water", "quantity": "1"},
        ],
    })
    assert [item["name"] for item in got["items"]] == ["Quikr"]


def test_square_line_note_reaches_kds():
    got = square_to_kds_order({
        "id": "order-1",
        "ticket_name": "T15",
        "line_items": [
            {"name": "Lampung", "quantity": "1", "note": "no meet"},
            {"name": "Quikr", "quantity": "1"},
        ],
    })
    by_name = {item["name"]: item["note"] for item in got["items"]}
    assert by_name["Lampung"] == "no meet"
    assert by_name["Quikr"] == ""


def test_square_modifier_joins_line_note():
    got = square_to_kds_order({
        "id": "order-1",
        "ticket_name": "T15",
        "line_items": [
            {
                "name": "Lampung",
                "quantity": "1",
                "note": "no meet",
                "modifiers": [{"name": "no spice"}],
            },
        ],
    })
    assert got["items"][0]["note"] == "no meet · no spice"


def test_catalog_names_use_id_map_when_related_has_no_category():
    item = {"item_data": {"categories": [{"id": "CAT1"}]}}
    assert _catalog_names_for_item(item, {}, {"CAT1": "Hot Drinks"}) == ["Hot Drinks"]


def test_square_order_drops_by_resolved_category():
    got = square_to_kds_order(
        {
            "id": "order-1",
            "ticket_name": "T15",
            "line_items": [
                {"name": "Quikr", "quantity": "1", "catalog_object_id": "FOOD"},
                {"name": "Honey Mint Tea", "quantity": "1", "catalog_object_id": "TEA"},
                {"name": "Birra Moretti", "quantity": "1", "catalog_object_id": "BEER"},
            ],
        },
        {"FOOD": ["Main Course"], "TEA": ["Hot Drinks"], "BEER": ["Draught Beer"]},
    )
    assert [item["name"] for item in got["items"]] == ["Quikr"]
