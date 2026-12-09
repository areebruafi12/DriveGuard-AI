import numpy as np
import cv2
from src.detection.head_pose import MODEL_POINTS, estimate_head_pose

W, H = 640, 480


def project(rvec):
    cam = np.array([[W, 0, W / 2], [0, W, H / 2], [0, 0, 1]], float)
    pts, _ = cv2.projectPoints(MODEL_POINTS, rvec, np.array([0, 0, 600.0]), cam, np.zeros(4))
    xy = np.zeros((478, 2))
    xy[[1, 152, 33, 263, 61, 291]] = pts.reshape(-1, 2)
    return xy


def test_frontal():
    yaw, pitch, roll = estimate_head_pose(project(np.zeros(3)), W, H)
    assert abs(yaw) < 1 and abs(pitch) < 1 and abs(roll) < 1


def test_yaw_sign_and_magnitude():
    yaw, pitch, _ = estimate_head_pose(project(np.array([0, np.deg2rad(25), 0.0])), W, H)
    assert abs(yaw - 25) < 2 and abs(pitch) < 2


def test_pitch_down_positive():
    yaw, pitch, _ = estimate_head_pose(project(np.array([np.deg2rad(20), 0, 0.0])), W, H)
    assert abs(pitch - 20) < 2 and abs(yaw) < 2
