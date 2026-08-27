"""练习：视觉关着时，上菜 / 已取之后槽变成什么。

在真实链路里的位置：
  待上菜 → 上 A/B → 屏上 READY → 已取 → 槽变空

前面 can_shang / can_qu 只问「能不能点」。
这里问：点了之后，当前状态 + 事件 → 下一状态。
对不上表的组合：状态不变（等于按钮不该点，点了也别乱跳）。
"""


def pass_next(current, event):
    """current: "EMPTY" 或 "READY"
    event: "serve_dish"（上菜）或 "retrieve_dish"（已取）
    返回下一状态字符串。
    """
    # 你写：对照表，两条 if 即可
    if current == "EMPTY" and event == "serve_dish":
      return "READY"
    if current == "READY" and event == "retrieve_dish":
      return "EMPTY"
    if current == "READY" and event == "serve_dish":
      return "READY"
    if current == "EMPTY" and event == "retrieve_dish":
      return "EMPTY"
    return current

assert pass_next("EMPTY", "serve_dish") == "READY"
assert pass_next("READY", "retrieve_dish") == "EMPTY"
assert pass_next("EMPTY", "retrieve_dish") == "EMPTY"
assert pass_next("READY", "serve_dish") == "READY"
print("ok")
