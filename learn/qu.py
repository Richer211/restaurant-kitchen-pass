"""练习：服务员点已取。菜离开出餐口，不回到待上菜。

在真实链路里的位置：
  上 A 之后屏上 READY → 服务员点已取 → 槽变空。这道算完成，不要 pop 回 queue。
"""
import copy

EMPTY = {"status": "EMPTY", "table": None, "name": None}


def qu(slots, slot_id):
    """slots 两层，deepcopy。只有 READY 才清空该槽。返回新的 slots。"""
    # 你写：对照 apply_slot 里已取那三行
    deepcopy_slots = copy.deepcopy(slots)
    if deepcopy_slots[slot_id]['status'] == "READY":
       deepcopy_slots[slot_id]['status'] = "EMPTY"
       deepcopy_slots[slot_id]['table'] = None
       deepcopy_slots[slot_id]['name'] = None
    return deepcopy_slots


slots = {
    "A": {"status": "READY", "table": "5", "name": "宫保鸡丁"},
    "B": {"status": "READY", "table": "5", "name": "蛋炒饭"},
}
s2 = qu(slots, "A")
assert s2["A"] == EMPTY
assert s2["B"]["name"] == "蛋炒饭"
assert slots["A"]["status"] == "READY"
print("ok")
