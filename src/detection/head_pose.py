"""Head pose (yaw / pitch / roll in degrees) from 6 landmarks via solvePnP.

Convention (OpenCV camera frame, image already mirrored for display):
  yaw   > 0 : nose turns toward image-left   |  yaw   < 0 : toward image-right
  pitch > 0 : looking down                   |  pitch < 0 : looking up
Absolute angles are compared to a calibrated 'looking forward' baseline.
"""
import cv2
import numpy as np

# nose tip, chin, eye-outer(image-left), eye-outer(image-right), mouth(image-left), mouth(image-right)
POSE_IDX = [1, 152, 33, 263, 61, 291]
# generic 3D face model in mm. x right, y DOWN, z away from camera (nose sticks toward camera).
MODEL_POINTS = np.array([
    (0.0, 0.0, 0.0),
    (0.0, 63.6, 12.5),
    (-43.3, -32.7, 26.0),
    (43.3, -32.7, 26.0),
    (-28.9, 28.9, 24.1),
    (28.9, 28.9, 24.1),
], dtype=np.float64)


def _wrap(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def estimate_head_pose(xy: np.ndarray, width: int, height: int):
    """Return (yaw, pitch, roll) in degrees or None if the solve is unreliable."""
    pts = xy[POSE_IDX].astype(np.float64)
    cam = np.array([[width, 0, width / 2.0],
                    [0, width, height / 2.0],
                    [0, 0, 1]], dtype=np.float64)
    ok, rvec, tvec = cv2.solvePnP(MODEL_POINTS, pts, cam, np.zeros((4, 1)),
                                  flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok or tvec[2, 0] <= 0:
        return None
    rmat, _ = cv2.Rodrigues(rvec)
    angles = cv2.RQDecomp3x3(rmat)[0]
    pitch, yaw, roll = (_wrap(a) for a in angles)
    if abs(pitch) > 90 or abs(yaw) > 90:      # flipped PnP solution
        return None
    return yaw, pitch, roll
