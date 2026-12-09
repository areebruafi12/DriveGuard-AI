"""Desktop real-time monitor (OpenCV window).
Keys: q quit | c recalibrate | m mute.   Usage: python main.py [--video file.mp4] [--no-sound]"""
import argparse
import time

import cv2

from config import Settings
from src.pipeline import DriveGuardPipeline


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, help="camera index")
    ap.add_argument("--video", help="process a video file instead of the webcam")
    ap.add_argument("--no-sound", action="store_true")
    ap.add_argument("--no-calibration", action="store_true")
    args = ap.parse_args()

    s = Settings.load()
    if args.camera is not None:
        s.camera_index = args.camera
    if args.no_sound:
        s.sound_enabled = False
    if args.no_calibration:
        s.use_calibration = False

    cap = cv2.VideoCapture(args.video if args.video else s.camera_index)
    if not args.video:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, s.frame_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, s.frame_height)
    if not cap.isOpened():
        raise SystemExit("Could not open camera/video source.")

    pipe = DriveGuardPipeline(s)
    base, vfps, i = time.time(), cap.get(cv2.CAP_PROP_FPS) or 30.0, 0
    pipe.start_session(base)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            now = base + i / vfps if args.video else time.time()   # video: simulated clock
            i += 1
            out, _ = pipe.process(frame, now)
            cv2.imshow("DriveGuard AI", out)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("c"):
                pipe.recalibrate(now)
            if key == ord("m"):
                pipe.alerts.toggle_mute()
    finally:
        end = base + i / vfps if args.video else time.time()
        summary = pipe.end_session(end)
        cap.release(); pipe.close(); cv2.destroyAllWindows()
        if summary:
            print("Session summary:", summary)


if __name__ == "__main__":
    main()
