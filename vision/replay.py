"""Replay a calibrated video and POST occupancy to the running KDS."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path

import cv2
import numpy as np

from vision.capture import open_camera, open_video, print_cameras
from vision.rois import DEFAULT_ROIS, DEFAULT_VIDEO, SLOTS, crop, load_rois, pixel_box


def _features(bgr) -> tuple[float, float]:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return float(gray.std()), float(cv2.Canny(gray, 40, 120).mean())


def _post(base: str, slot_id: str, occupancy: str) -> None:
    req = urllib.request.Request(
        f"{base.rstrip('/')}/api/occupancy/{slot_id}",
        data=json.dumps({"occupancy": occupancy}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=2) as resp:
        resp.read()


def _baseline(cap, slots: dict, seconds: float, live: bool) -> dict[str, tuple[float, float]]:
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    acc = {sid: [] for sid in SLOTS}
    if live:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            ok, frame = cap.read()
            if not ok:
                continue
            for sid, box in slots.items():
                acc[sid].append(_features(crop(frame, box)))
    else:
        need = max(8, int(fps * seconds))
        for _ in range(need):
            ok, frame = cap.read()
            if not ok:
                break
            for sid, box in slots.items():
                acc[sid].append(_features(crop(frame, box)))
    if any(not acc[sid] for sid in SLOTS):
        raise SystemExit("开头空台帧不够。摄像头请先对准空台；回放请从空台开始。")
    return {
        sid: (
            float(np.median([a[0] for a in acc[sid]])),
            float(np.median([a[1] for a in acc[sid]])),
        )
        for sid in SLOTS
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="回放视频并上报占位")
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument(
        "--camera",
        nargs="?",
        const=0,
        type=int,
        default=None,
        help="用摄像头实时占位，默认 0；iPhone 连续互通常在 0 或 1",
    )
    parser.add_argument("--list-cameras", action="store_true")
    parser.add_argument("--rois", type=Path, default=DEFAULT_ROIS)
    parser.add_argument("--kds", default="http://127.0.0.1:8765")
    parser.add_argument("--empty-seconds", type=float, default=2.0)
    parser.add_argument("--stable", type=int, default=12, help="连续多少帧一致才上报")
    parser.add_argument("--no-post", action="store_true")
    parser.add_argument("--no-preview", action="store_true")
    args = parser.parse_args()

    if args.list_cameras:
        print_cameras()
        return

    live = args.camera is not None
    rois = load_rois(args.rois)
    slots = rois["slots"]
    cap = open_camera(args.camera) if live else open_video(args.video)

    print("正在采空台基线，台面先空着。", flush=True)
    empty = _baseline(cap, slots, args.empty_seconds, live=live)
    if not live:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    delay = 1 if live else max(1, int(1000 / fps))
    history = {sid: deque(maxlen=args.stable) for sid in SLOTS}
    last_sent = {sid: None for sid in SLOTS}
    last_post_at = {sid: 0.0 for sid in SLOTS}

    print("空台基线已采。绿=空，红=有菜。Q 退出。", flush=True)
    while True:
        ok, frame = cap.read()
        if not ok:
            if live:
                continue
            break
        vis = frame.copy()
        h, w = frame.shape[:2]
        for sid, box in slots.items():
            patch = crop(frame, box)
            std, edges = _features(patch)
            e_std, e_edges = empty[sid]
            occupied = std > e_std + 6.0 or edges > e_edges + 2.5
            guess = "occupied" if occupied else "empty"
            history[sid].append(guess)
            stable = len(history[sid]) == history[sid].maxlen and len(set(history[sid])) == 1
            if stable:
                guess_stable = history[sid][0]
                now = time.monotonic()
                changed = guess_stable != last_sent[sid]
                due = now - last_post_at[sid] >= 1.5
                if changed or due:
                    last_sent[sid] = guess_stable
                    last_post_at[sid] = now
                    if changed:
                        print(f"{sid} -> {last_sent[sid]}", flush=True)
                    if not args.no_post:
                        try:
                            _post(args.kds, sid, last_sent[sid])
                        except urllib.error.URLError as exc:
                            print(f"上报失败 {sid}: {exc}", flush=True)
            x, y, bw, bh = pixel_box(box, w, h)
            color = (0, 0, 220) if guess == "occupied" else (40, 180, 40)
            cv2.rectangle(vis, (x, y), (x + bw, y + bh), color, 2)
            label = f"{sid} {guess}"
            if last_sent[sid]:
                label += f" [{last_sent[sid]}]"
            cv2.putText(vis, label, (x + 6, y + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        if not args.no_preview:
            cv2.imshow("live" if live else "replay", vis)
            if cv2.waitKey(delay) & 0xFF in (ord("q"), 27):
                break
        else:
            time.sleep(1 / fps)

    cap.release()
    cv2.destroyAllWindows()
    print("已结束", flush=True)


if __name__ == "__main__":
    main()
