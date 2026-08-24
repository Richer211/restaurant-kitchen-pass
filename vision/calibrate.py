"""Draw A/B/C/D boxes on one empty frame and save data/local/rois.json."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2

from vision.capture import open_camera, open_video, print_cameras
from vision.rois import DEFAULT_ROIS, DEFAULT_VIDEO, SLOTS, save_rois

HELP = "1-4 or A-D choose slot | drag to draw | S save | R clear slot | Q quit"


def _grab_frame(video: Path, at: float):
    cap = open_video(video)
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, at) * 1000.0)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit("读不到这一帧")
    return frame


def _freeze_camera(index: int):
    cap = open_camera(index)
    win = "calibrate"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    print("对准空台。空格冻结这一帧再画框，Q 退出。", flush=True)
    while True:
        ok, frame = cap.read()
        if not ok:
            cap.release()
            raise SystemExit("摄像头读不到画面")
        vis = frame.copy()
        cv2.putText(
            vis,
            "empty table   SPACE=freeze   Q=quit",
            (12, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (240, 240, 240),
            2,
        )
        cv2.imshow(win, vis)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            cap.release()
            cv2.destroyAllWindows()
            raise SystemExit("未冻结，已退出")
        if key == ord(" "):
            cap.release()
            return frame


def main() -> None:
    parser = argparse.ArgumentParser(description="标定出餐槽 ROI")
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--at", type=float, default=1.0, help="用第几秒的画面，默认空台")
    parser.add_argument(
        "--camera",
        nargs="?",
        const=0,
        type=int,
        default=None,
        help="用摄像头标定，默认 0；iPhone 连续互通常在 0 或 1",
    )
    parser.add_argument("--list-cameras", action="store_true")
    parser.add_argument("--out", type=Path, default=DEFAULT_ROIS)
    args = parser.parse_args()

    if args.list_cameras:
        print_cameras()
        return

    if args.camera is not None:
        frame = _freeze_camera(args.camera)
        source = f"camera:{args.camera}"
    else:
        frame = _grab_frame(args.video, args.at)
        source = str(args.video)

    height, width = frame.shape[:2]
    boxes: dict[str, tuple[int, int, int, int]] = {}
    current = "A"
    drag = None

    def on_mouse(event, x, y, _flags, _param):
        nonlocal drag, boxes
        if event == cv2.EVENT_LBUTTONDOWN:
            drag = (x, y, x, y)
        elif event == cv2.EVENT_MOUSEMOVE and drag:
            drag = (drag[0], drag[1], x, y)
        elif event == cv2.EVENT_LBUTTONUP and drag:
            x1, y1, x2, y2 = drag
            left, right = sorted((x1, x2))
            top, bottom = sorted((y1, y2))
            if right - left > 8 and bottom - top > 8:
                boxes[current] = (left, top, right - left, bottom - top)
            drag = None

    win = "calibrate"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(win, on_mouse)
    print(HELP, flush=True)

    while True:
        vis = frame.copy()
        for sid, (x, y, w, h) in boxes.items():
            color = (0, 220, 0) if sid == current else (80, 80, 220)
            cv2.rectangle(vis, (x, y), (x + w, y + h), color, 2)
            cv2.putText(vis, sid, (x + 6, y + 28), cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)
        if drag:
            cv2.rectangle(vis, (drag[0], drag[1]), (drag[2], drag[3]), (0, 255, 255), 1)
        cv2.putText(vis, f"slot {current}  {HELP}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (240, 240, 240), 2)
        cv2.imshow(win, vis)
        key = cv2.waitKey(20) & 0xFF
        if key in (ord("q"), 27):
            break
        if key in (ord("a"), ord("1")):
            current = "A"
        elif key in (ord("b"), ord("2")):
            current = "B"
        elif key in (ord("c"), ord("3")):
            current = "C"
        elif key in (ord("d"), ord("4")):
            current = "D"
        elif key == ord("r"):
            boxes.pop(current, None)
        elif key == ord("s"):
            if set(boxes) != set(SLOTS):
                print(f"还没画完: {', '.join(s for s in SLOTS if s not in boxes)}", flush=True)
                continue
            payload = {
                "source": source,
                "video": source,
                "at": 0.0 if args.camera is not None else args.at,
                "frame_size": [width, height],
                "slots": {
                    sid: {
                        "x": x / width,
                        "y": y / height,
                        "w": w / width,
                        "h": h / height,
                    }
                    for sid, (x, y, w, h) in boxes.items()
                },
            }
            save_rois(args.out, payload)
            print(f"已保存 {args.out}", flush=True)
            break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
