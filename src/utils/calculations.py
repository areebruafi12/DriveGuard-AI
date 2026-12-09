"""Pure math helpers (no camera / MediaPipe needed -> easy to unit test)."""
from collections import deque
import numpy as np

# MediaPipe Face Mesh indices
RIGHT_EYE = [33, 160, 158, 133, 153, 144]   # p1..p6  (p1/p4 = corners)
LEFT_EYE = [362, 385, 387, 263, 373, 380]
# inner-lip: left corner, right corner, then 3 (upper, lower) pairs
MOUTH = [78, 308, 81, 178, 13, 14, 311, 402]


def _dist(a, b) -> float:
    return float(np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)))


def eye_aspect_ratio(eye) -> float:
    """EAR = (|p2-p6| + |p3-p5|) / (2*|p1-p4|)"""
    p1, p2, p3, p4, p5, p6 = eye
    return (_dist(p2, p6) + _dist(p3, p5)) / (2.0 * _dist(p1, p4) + 1e-9)


def mouth_aspect_ratio(mouth) -> float:
    """MAR = mean vertical lip opening (3 pairs) / mouth width."""
    left, right, u1, l1, u2, l2, u3, l3 = mouth
    vert = _dist(u1, l1) + _dist(u2, l2) + _dist(u3, l3)
    return vert / (3.0 * _dist(left, right) + 1e-9)


def both_eyes_ear(xy: np.ndarray) -> float:
    return (eye_aspect_ratio(xy[RIGHT_EYE]) + eye_aspect_ratio(xy[LEFT_EYE])) / 2.0


class Smoother:
    """Moving average over the last n values (damps landmark jitter)."""
    def __init__(self, n: int = 3):
        self.buf = deque(maxlen=n)

    def update(self, v: float) -> float:
        self.buf.append(v)
        return float(np.mean(self.buf))

    def reset(self):
        self.buf.clear()
