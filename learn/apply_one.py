"""练习：A 和 B 互不影响。

在真实链路里的位置：
  出餐台左边 A、右边 B。上 A 不能把 B 清掉，已取 B 不能动 A。

事件名沿用你在 pass_next 里起的：serve_dish / retrieve_dish。
只改 slot_id 那一个槽，另一个原样返回。
"""


def apply_one(slots, slot_id, event):
    """slots 例如 {"A": "EMPTY", "B": "READY"}
    slot_id 是 "A" 或 "B"
    返回改过之后的新字典（另一个槽保持原样）。
    """
    # 你写：先复制 slots，再只改 out[slot_id]
    # 改的规则和 pass_next 那两行一样
    # 浅拷贝： 第一层是新的；再往里还是原件。换第一层钥匙，原件没事；翻开里面那本改字，原件也花。out = slots.copy() 这样就是浅拷贝
    # 深拷贝： 每一层都是新本。改 copy 任意一层，原件都不动。import copy; out = copy.deepcopy(slots) 这样就是深拷贝
    # 简单来说，哪一层是新的，对应原件的那一层就不被影响，因为已经被copy了
    copy_slots = slots.copy()
    if copy_slots[slot_id] == "EMPTY" and event == "serve_dish":
        copy_slots[slot_id] = "READY"
    elif copy_slots[slot_id] == "READY" and event == "retrieve_dish":
        copy_slots[slot_id] = "EMPTY"
    return copy_slots


assert apply_one({"A": "EMPTY", "B": "EMPTY"}, "A", "serve_dish") == {
    "A": "READY",
    "B": "EMPTY",
}
assert apply_one({"A": "READY", "B": "READY"}, "B", "retrieve_dish") == {
    "A": "READY",
    "B": "EMPTY",
}
print("ok")
