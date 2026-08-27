"""练习：Square 一张订单 → 待上菜列表。

在真实链路里的位置：
  Square JSON →【这里】→ 老板看到待上菜 → 上 A/B → 出餐屏 → 已取

先只做这一步。不要在这里写 FastAPI、OAuth、出餐屏。

一张 Square 订单大约长这样（沙盒和真店字段名相同）：
"""

SAMPLE = {
    "id": "order-1",
    "ticket_name": "5",
    "line_items": [
        {"name": "宫保鸡丁", "quantity": "1"},
        {"name": "蛋炒饭", "quantity": "2"},
    ],
}


def square_to_dishes(order):
    """返回 list[dict]，每个 dict 要有：
    - table: 桌号/票名，用 ticket_name；没有就 "?"
    - name: 菜名
    - qty: 整数数量
    - order_id: 这张 Square 单的 id
    一道菜一行；quantity 在 JSON 里是字符串，要变成 int。
    """
    # 你写：先取出 ticket_name 和 line_items，再循环每一道菜
    table = order.get("ticket_name") or "?"
    order_id = order.get("id")
    line_items = order["line_items"]
    dishes = []
    for item in line_items:
        dishes.append({
            "table": table,
            "name":item["name"],
            "qty":int(item["quantity"]),
            "order_id":order_id
        })
    return dishes


# 写完后运行: python learn/square_to_dishes.py
dishes = square_to_dishes(SAMPLE)
assert dishes == [
    {"table": "5", "name": "宫保鸡丁", "qty": 1, "order_id": "order-1"},
    {"table": "5", "name": "蛋炒饭", "qty": 2, "order_id": "order-1"},
], dishes
print("ok", dishes)
