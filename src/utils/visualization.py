"""OpenCV overlay: landmarks of interest, HUD, status banner."""
import cv2
import numpy as np

from src.utils.calculations import RIGHT_EYE, LEFT_EYE, MOUTH

COLORS = {  # BGR
    "NORMAL": (80, 200, 80), "WARNING": (0, 165, 255),
    "DANGER": (0, 0, 255), "CALIBRATING": (255, 160, 0),
}


def draw_overlay(frame, xy, state) -> np.ndarray:
    h, w = frame.shape[:2]
    color = COLORS.get(state["status"], (200, 200, 200))
    if xy is not None:
        for idx in RIGHT_EYE + LEFT_EYE + MOUTH:
            cv2.circle(frame, (int(xy[idx][0]), int(xy[idx][1])), 2, (255, 255, 0), -1)
    cv2.rectangle(frame, (0, 0), (w, 34), color, -1)
    cv2.putText(frame, f"{state['status']}: {state['message']}", (8, 24),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
    lines = [f"EAR {state['ear']:.2f} (thr {state['ear_thr']:.2f})",
             f"MAR {state['mar']:.2f} (thr {state['mar_thr']:.2f})",
             f"Yaw {state['yaw']:+.0f}  Pitch {state['pitch']:+.0f}",
             f"PERCLOS {state['perclos']:.0%}   FPS {state['fps']:.0f}"]
    for i, t in enumerate(lines):
        cv2.putText(frame, t, (8, 58 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (255, 255, 255), 1, cv2.LINE_AA)
    if state["calibrating"]:
        bar = int((w - 16) * state["calib_progress"])
        cv2.rectangle(frame, (8, h - 22), (w - 8, h - 8), (60, 60, 60), 1)
        cv2.rectangle(frame, (8, h - 22), (8 + bar, h - 8), COLORS["CALIBRATING"], -1)
    if state["status"] == "DANGER":
        cv2.rectangle(frame, (0, 0), (w - 1, h - 1), COLORS["DANGER"], 6)
    return frame
