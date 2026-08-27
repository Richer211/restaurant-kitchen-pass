"""练习：从待上菜里拿出一道，放到 A 或 B。

在真实链路里的位置：
  square_to_dishes 得到列表 → 老板点「上 A」→ 这道离开待上菜，写进槽 A。

queue 是列表，例如两道菜。index=0 表示第一道。
slots 是 {"A": 小字典, "B": 小字典}，两层，复制用 deepcopy。
槽已经 READY 则上不去：列表和槽都保持原样（返回的仍是拷贝）。
"""
import copy

EMPTY = {"status": "EMPTY", "table": None, "name": None}


def shang(queue, slots, slot_id, index):
    """返回 (新的 queue, 新的 slots)。"""
    # 你写：deepcopy 两份；槽空才把 queue[index] 写进该槽，并从列表里拿掉那一行
    deepcopy_queue = copy.deepcopy(queue)
    deepcopy_slots = copy.deepcopy(slots)
    if deepcopy_slots[slot_id]['status'] == "EMPTY":
        deepcopy_slots[slot_id]['status'] = "READY"
        deepcopy_slots[slot_id]['table'] = deepcopy_queue[index]['table']
        deepcopy_slots[slot_id]['name'] = deepcopy_queue[index]['name']
        deepcopy_queue.pop(index) # 从列表里拿掉那一行 这就是为什么要返回deepcopy_queue，此时新的待上菜列表已经更新
    return deepcopy_queue, deepcopy_slots

q = [
    {"table": "5", "name": "宫保鸡丁", "qty": 1, "order_id": "order-1"},
    {"table": "5", "name": "蛋炒饭", "qty": 2, "order_id": "order-1"},
]
slots = {"A": dict(EMPTY), "B": dict(EMPTY)}

q2, s2 = shang(q, slots, "A", 0)

assert q2 == [
    {"table": "5", "name": "蛋炒饭", "qty": 2, "order_id": "order-1"},
]
assert s2["A"] == {"status": "READY", "table": "5", "name": "宫保鸡丁"}
assert s2["B"]["status"] == "EMPTY"
assert q[0]["name"] == "宫保鸡丁"
assert slots["A"]["status"] == "EMPTY"
print("ok")
