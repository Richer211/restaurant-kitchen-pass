"""练习：已取时用 order_id + index 标对那一道完成。

在真实链路里的位置：
  槽上不仅有桌号菜名，还有这道菜属于哪张 Square 单、第几行。
  服务员点已取 → 槽变空，并且那一行 status 变成 done。
  不要用菜名去找（一张单里可能两道同名）。

dishes 是整张单拆开后的列表（待上 / 在槽上 / 完成都在这里）。
"""
import copy

EMPTY = {"status": "EMPTY", "table": None, "name": None, "order_id": None, "index": None}


def complete_qu(dishes, slots, slot_id):
    """deepcopy 两份。槽是 READY 才：清空该槽，并把 dishes 里 order_id、index 对上的那一行改为 done。
    返回 (新 dishes, 新 slots)。
    """
    # 你写：先清槽；再循环 dishes，对上 order_id 和 index 的改 status
    # 台上那道菜拿走以后，出餐口清空，并且本地订单里同一张单、同一行标成已经完成。
    deepcopy_slots = copy.deepcopy(slots)
    deepcopy_dishes = copy.deepcopy(dishes)
    if deepcopy_slots[slot_id]['status'] == "READY":
       order_id = deepcopy_slots[slot_id]['order_id']
       index = deepcopy_slots[slot_id]['index']
       deepcopy_slots[slot_id]['status'] = "EMPTY"
       deepcopy_slots[slot_id]['table'] = None
       deepcopy_slots[slot_id]['name'] = None
       deepcopy_slots[slot_id]['order_id'] = None
       deepcopy_slots[slot_id]['index'] = None
       for dish in deepcopy_dishes:
            if dish['order_id'] == order_id and dish['index'] == index: # 要order_id和index对上，这道菜才算完成
                dish['status'] = 'done' #这道菜已经完成，所以本地订单那行菜名状态标成已经完成
    return deepcopy_dishes, deepcopy_slots


dishes = [
    {"table": "5", "name": "宫保鸡丁", "qty": 1, "order_id": "order-1", "index": 0, "status": "on_slot"},
    {"table": "5", "name": "宫保鸡丁", "qty": 1, "order_id": "order-1", "index": 1, "status": "queued"},
]
slots = {
    "A": {"status": "READY", "table": "5", "name": "宫保鸡丁", "order_id": "order-1", "index": 0},
    "B": dict(EMPTY),
}

d2, s2 = complete_qu(dishes, slots, "A")
assert d2[0]["status"] == "done"
assert d2[1]["status"] == "queued"
assert s2["A"] == EMPTY
assert dishes[0]["status"] == "on_slot"
print("ok")
