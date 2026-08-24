"""Open a video file or a Mac camera (Continuity Camera / built-in)."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2


def camera_backend() -> int:
    if sys.platform == "darwin":
        return cv2.CAP_AVFOUNDATION
    return cv2.CAP_ANY


def open_camera(index: int) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(index, camera_backend())
    if not cap.isOpened():
        raise SystemExit(
            f"打不开摄像头 {index}。\n"
            "1) 系统设置 → 隐私与安全性 → 摄像头，允许「终端」或 KitchenPassCam\n"
            "2) 先用照片 Booth / FaceTime 菜单栏「视频」确认能选到这台 iPhone\n"
            "3) Python 窗口没有切相机菜单；请用 scripts/iphone.sh 启动\n"
            "4) 画面仍是笔记本前置就换 --camera 0 或 --camera 1"
        )
    # Continuity Camera often returns black frames for a moment.
    for _ in range(12):
        cap.read()
    return cap


def open_video(path: Path) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise SystemExit(f"打不开视频: {path}")
    return cap


def list_cameras(max_index: int = 6) -> list[tuple[int, int, int]]:
    found: list[tuple[int, int, int]] = []
    misses = 0
    for i in range(max_index):
        cap = cv2.VideoCapture(i, camera_backend())
        if not cap.isOpened():
            misses += 1
            if misses >= 2:
                break
            continue
        misses = 0
        ok, frame = cap.read()
        cap.release()
        if ok and frame is not None:
            height, width = frame.shape[:2]
            found.append((i, width, height))
    return found


def print_cameras() -> None:
    found = list_cameras()
    if not found:
        raise SystemExit("没有找到能打开的摄像头。先看系统设置里的摄像头权限。")
    print("可用摄像头：")
    for index, width, height in found:
        print(f"  --camera {index}   {width}x{height}")
