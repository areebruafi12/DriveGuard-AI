import numpy as np
from src.utils.calculations import eye_aspect_ratio, mouth_aspect_ratio


def _eye(v):  # width 30, half-height v
    return np.array([(0, 0), (10, -v), (20, -v), (30, 0), (20, v), (10, v)], float)


def test_ear_open_vs_closed():
    assert eye_aspect_ratio(_eye(5)) > 0.3
    assert eye_aspect_ratio(_eye(0.5)) < 0.05


def test_ear_exact():
    # vertical gaps 10 and 10, width 30 -> (10+10)/(2*30)
    assert abs(eye_aspect_ratio(_eye(5)) - 20 / 60) < 1e-9


def test_mar():
    def mouth(gap):
        return np.array([(0, 0), (30, 0), (5, -gap / 2), (5, gap / 2),
                         (15, -gap / 2), (15, gap / 2), (25, -gap / 2), (25, gap / 2)], float)
    assert mouth_aspect_ratio(mouth(1)) < 0.1
    assert abs(mouth_aspect_ratio(mouth(18)) - 0.6) < 1e-9
