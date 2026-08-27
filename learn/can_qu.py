"""练习：服务员要点「已取」时，这个槽现在能不能点。

在真实链路里的位置：
  Square JSON → 待上菜 → 上 A/B → 出餐屏显示 →【这里：只有可取才能已取】

老板上菜后，视觉关着，槽是 READY（屏上能看见桌号菜名）。
空闲没有菜；WAITING 是绑了但菜还没放到台上（视觉开着才会出现），服务员都不该点已取。
"""


def can_qu(slot_status):
    """只有 READY 能已取，返回 True 或 False。"""
    # 你写：对照表，一条判断
    if slot_status == "READY":
      return True
    else:
      return False


assert can_qu("READY") is True
assert can_qu("EMPTY") is False
assert can_qu("WAITING") is False
print("ok")
