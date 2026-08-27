"""练习：上菜时槽上要记下桌号和菜名，已取后清掉。

在真实链路里的位置：
  老板点上 A → 出餐屏 A 区要显示「桌 5 宫保鸡丁」，不能只写 READY。
  服务员点已取 → 屏变空，桌号菜名都去掉。

槽不再是字符串，而是小字典（两层）。复制要用深拷贝，否则改 copy["A"]["status"] 会把原件一起改掉。
"""
import copy

EMPTY_SLOT = {"status": "EMPTY", "table": None, "name": None}


def apply_slot(slot, event, dish=None):
    """slot: {"status", "table", "name"}
    event: "serve_dish" 或 "retrieve_dish"
    dish: 上菜时传入 {"table": "5", "name": "宫保鸡丁"}；已取时不用。
    返回新的槽字典。对不上表则原样返回（仍是新拷贝）。
    """
    # 你写：先 deepcopy，再对照表改 out
    deepcopy_slot = copy.deepcopy(slot)
    if deepcopy_slot['status'] == "EMPTY" and event == "serve_dish":
       deepcopy_slot['status'] = "READY"
       deepcopy_slot['table'] = dish['table']
       deepcopy_slot['name'] = dish['name']
    elif deepcopy_slot['status'] == "READY" and event == "retrieve_dish":
       deepcopy_slot['status'] = "EMPTY"
       deepcopy_slot['table'] = None
       deepcopy_slot['name'] = None
    return deepcopy_slot


s = apply_slot(EMPTY_SLOT, "serve_dish", {"table": "5", "name": "宫保鸡丁"})
assert s == {"status": "READY", "table": "5", "name": "宫保鸡丁"}
assert EMPTY_SLOT == {"status": "EMPTY", "table": None, "name": None}

s2 = apply_slot(s, "retrieve_dish")
assert s2 == {"status": "EMPTY", "table": None, "name": None}
assert s["status"] == "READY"
print("ok")
