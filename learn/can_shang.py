"""练习：老板要点「上 A」或「上 B」时，这个槽现在能不能上。

在真实链路里的位置：
  Square JSON → 待上菜 →【这里：槽空才能上】→ 出餐屏 → 已取

第二家店：出餐台只有 A、B。槽上已有菜就不能再上。
视觉先关着，这一步还不管 WAITING/READY，只问「空不空」。
"""


def can_shang(slot_status):
    """slot_status 是字符串，例如 "EMPTY"、"READY"。
    只有空闲才能上菜，返回 True 或 False。
    """
    # 你写：对照下面的表，一条判断即可
    if slot_status == "EMPTY":
      return True
    else:
      return False


assert can_shang("EMPTY") is True
assert can_shang("READY") is False
assert can_shang("WAITING") is False
print("ok")
