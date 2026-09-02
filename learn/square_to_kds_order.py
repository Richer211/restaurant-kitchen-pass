from learn.kitchen_skip import skip_kitchen_item

SAMPLE = {
    "id": "order-1",
    "ticket_name": "5",
    "line_items": [
        {"name": "宫保鸡丁", "quantity": "1"},
        {"name": "蛋炒饭", "quantity": "2"},
    ],
}


def _line_note(item) -> str:
    parts = []
    note = str(item.get("note") or "").strip()
    if note:
        parts.append(note)
    for raw in item.get("modifiers") or []:
        name = str((raw or {}).get("name") or "").strip()
        if name:
            parts.append(name)
    return " · ".join(parts)


def square_to_kds_order(order, category_names_by_object_id=None):
    table_no = order.get('ticket_name') or "?" # 桌号
    order_id = order.get('id') # 订单id
    if not order_id:
        raise ValueError("缺少订单 id")
    category_names_by_object_id = category_names_by_object_id or {}
    delivery_ref = order.get('ticket_name') or order_id  # 订单号
    line_items = order.get('line_items') or [] # 订单项
    items = []
    kds_order = {}
    fulfillments =  order.get('fulfillments') or []
    is_delivery = False
    for f in fulfillments:
        if f.get('type') == "DELIVERY":
            is_delivery = True
    channel = "delivery" if is_delivery else "dine_in"
    for item in line_items:
        name = item.get('name') or ''
        try:
            qty_raw = float(item.get('quantity') or 0)
        except (TypeError, ValueError):
            qty_raw = 0
        if qty_raw <= 0 or not name:
            continue
        if skip_kitchen_item(name, category_names_by_object_id.get(item.get("catalog_object_id") or "") or []):
            continue
        qty = max(1, int(qty_raw))
        items.append({
            'name': name,
            'qty': qty,
            'note': _line_note(item),
        })
    square_state = str(order.get('state') or 'OPEN').upper()
    if is_delivery:
        kds_order = {
            'id': order_id,
            'channel': channel,
            'delivery_ref': delivery_ref,
            'items': items,
            'square_state': square_state,
        }
    else:
        kds_order = {
            'id': order_id,
            'channel': channel,
            'table_no': table_no,
            'items': items,
            'square_state': square_state,
        }
    return kds_order

if __name__ == "__main__":
    got = square_to_kds_order(SAMPLE)
    assert got["channel"] == "dine_in"
    assert got["table_no"] == "5"
    assert got["id"] == "order-1"
    assert got["items"][0]["name"] == "宫保鸡丁"
    print("ok", got)