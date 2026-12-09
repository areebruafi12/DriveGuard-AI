"""End-to-end test with a fake detector that emits synthetic landmarks."""
import numpy as np
import cv2
import pytest
from config import Settings
from src.analytics.event_logger import EventLogger, load_events
from src.detection.head_pose import MODEL_POINTS, POSE_IDX
from src.monitoring.safety_engine import DROWSY, YAWN, DISTRACT
from src.pipeline import DriveGuardPipeline
from src.alerts.workflows import WorkflowEngine, WorkflowConfig, Rule

W, H = 640, 480


def make_face(ear=0.30, mar=0.02, yaw_deg=0.0):
    cam = np.array([[W, 0, W / 2], [0, W, H / 2], [0, 0, 1]], float)
    rvec = np.array([0, np.deg2rad(yaw_deg), 0.0])
    pts, _ = cv2.projectPoints(MODEL_POINTS, rvec, np.array([0, 0, 600.0]), cam, np.zeros(4))
    xy = np.zeros((478, 2)); xy[POSE_IDX] = pts.reshape(-1, 2)
    v = 15 * ear
    r0 = xy[33].copy()                                    # right eye: 33 outer, 133 inner
    xy[133] = r0 + (30, 0); xy[160] = r0 + (10, -v); xy[158] = r0 + (20, -v)
    xy[144] = r0 + (10, v); xy[153] = r0 + (20, v)
    l0 = xy[263].copy()                                   # left eye: 263 outer, 362 inner
    xy[362] = l0 - (30, 0); xy[385] = xy[362] + (10, -v); xy[387] = xy[362] + (20, -v)
    xy[380] = xy[362] + (10, v); xy[373] = xy[362] + (20, v)
    cx, my = xy[1][0], (xy[61][1] + xy[291][1]) / 2
    g = mar * 30
    xy[78], xy[308] = (cx - 15, my), (cx + 15, my)
    for up, lo, dx in ((81, 178, -10), (13, 14, 0), (311, 402, 10)):
        xy[up], xy[lo] = (cx + dx, my - g / 2), (cx + dx, my + g / 2)
    return xy


class FakeDetector:
    face = None
    def detect(self, frame): return self.face


def test_full_session(tmp_path):
    s = Settings(); s.sound_enabled = False; s.calibration_seconds = 2.0
    det = FakeDetector(); det.face = make_face()
    log = EventLogger(tmp_path / "events.csv")
    wf = WorkflowEngine(WorkflowConfig(rules=[Rule("drowsy", "DROWSINESS", "DANGER", 1, 600, 30, ["toast", "sound"])]),
                        log_path=tmp_path / "notif.csv", async_delivery=False)
    pipe = DriveGuardPipeline(s, detector=det, logger=log, workflows=wf, report_dir=tmp_path)
    frame = np.zeros((H, W, 3), np.uint8)
    t = 1_700_000_000.0
    pipe.start_session(t)

    def run(seconds, face):
        nonlocal t
        det.face = face
        state = None
        for _ in range(int(seconds * 20)):
            _, state = pipe.process(frame, t); t += 0.05
        return state

    assert run(1.0, make_face())["status"] == "CALIBRATING"
    st = run(3.0, make_face())
    assert not st["calibrating"] and st["status"] == "NORMAL"
    assert 0.2 < st["ear_thr"] < 0.3

    st = run(2.5, make_face(ear=0.05))                    # eyes shut
    assert st["status"] == "DANGER" and st["alert"] == "drowsy"
    run(1.0, make_face())                                  # open again -> event ends
    run(3.0, make_face(yaw_deg=40))                        # looking away
    run(1.0, make_face())
    run(2.5, make_face(mar=0.9))                           # yawn
    run(1.0, make_face())

    summary = pipe.end_session(t)
    assert (tmp_path / "notif.csv").exists() and "drowsy" in (tmp_path / "notif.csv").read_text()
    assert summary["danger_counts"]["DROWSINESS"] == 1
    assert summary["counts"][DROWSY] == 1
    assert summary["counts"][DISTRACT] == 1
    assert summary["counts"][YAWN] == 1
    df = load_events(tmp_path / "events.csv")
    assert set(df.event_type) == {DROWSY, DISTRACT, YAWN}
    assert (df.duration_s > 1.0).all()


def test_pause_resume_excludes_paused_time(tmp_path):
    s = Settings(); s.sound_enabled = False; s.use_calibration = False
    det = FakeDetector(); det.face = make_face()
    wf = WorkflowEngine(WorkflowConfig(rules=[]), log_path=tmp_path / "n.csv", async_delivery=False)
    pipe = DriveGuardPipeline(s, detector=det, logger=EventLogger(tmp_path / "e.csv"), workflows=wf, report_dir=tmp_path)
    frame = np.zeros((H, W, 3), np.uint8)
    t = 1_700_000_000.0
    pipe.start_session(t)
    for _ in range(40):
        pipe.process(frame, t); t += 0.05
    pipe.pause(t); t += 120.0; pipe.resume(t)          # 2 minute pause
    for _ in range(40):
        _, st = pipe.process(frame, t); t += 0.05
    summary = pipe.end_session(t)
    assert 3.0 < summary["duration_s"] < 5.0 and summary["paused_s"] > 119
    assert st["status"] == "NORMAL"
