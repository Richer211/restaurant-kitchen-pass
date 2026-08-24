from __future__ import annotations

import json
from pathlib import Path

SLOTS = ("A", "B", "C", "D")
DEFAULT_VIDEO = Path("data/raw/test vision.mov")
DEFAULT_ROIS = Path("data/local/rois.json")


def load_rois(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [sid for sid in SLOTS if sid not in (data.get("slots") or {})]
    if missing:
        raise ValueError(f"标定缺槽: {', '.join(missing)}")
    return data


def save_rois(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def pixel_box(norm: dict, width: int, height: int) -> tuple[int, int, int, int]:
    x = max(0, min(width - 1, int(round(float(norm["x"]) * width))))
    y = max(0, min(height - 1, int(round(float(norm["y"]) * height))))
    w = max(1, int(round(float(norm["w"]) * width)))
    h = max(1, int(round(float(norm["h"]) * height)))
    if x + w > width:
        w = width - x
    if y + h > height:
        h = height - y
    return x, y, max(1, w), max(1, h)


def crop(frame, norm: dict):
    h, w = frame.shape[:2]
    x, y, bw, bh = pixel_box(norm, w, h)
    return frame[y : y + bh, x : x + bw]
