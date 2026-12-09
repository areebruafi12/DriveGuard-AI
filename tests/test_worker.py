import time
import numpy as np
import cv2
import pytest

import src.pipeline as pipeline_mod
from config import Settings
from src.alerts.workflows import WorkflowEngine, WorkflowConfig
from src.analytics.event_logger import EventLogger
from src.analytics.session_report import save_summary
from src.monitor_worker import MonitorWorker
from tests.test_pipeline import make_face


class FakeCap:
    def __init__(self, *a): self.opened = True
    def set(self, *a): pass
    def isOpened(self): return self.opened
    def read(self):
        time.sleep(0.01)
        return True, np.zeros((480, 640, 3), np.uint8)
    def release(self): self.opened = False


class FakeDet:
    def detect(self, frame): return make_face()
    def close(self): pass


def wait_for(cond, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_worker_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", FakeCap)
    import src.detection.face_detector as fd
    monkeypatch.setattr(fd, "FaceDetector", FakeDet)
    monkeypatch.setattr(pipeline_mod, "EventLogger", lambda: EventLogger(tmp_path / "e.csv"))
    monkeypatch.setattr(pipeline_mod, "save_summary", lambda s, folder=None: save_summary(s, tmp_path))
    monkeypatch.setattr(pipeline_mod.WorkflowEngine, "from_file",
                        classmethod(lambda cls, **k: WorkflowEngine(WorkflowConfig(rules=[]), tmp_path / "n.csv")))
    s = Settings(); s.sound_enabled = False; s.use_calibration = False

    w = MonitorWorker()
    w.start(s)
    assert wait_for(lambda: w.snapshot().state is not None), w.error
    snap = w.snapshot()
    assert snap.running and snap.frame.shape == (480, 640, 3) and snap.state["status"] == "NORMAL"

    w.toggle_pause()
    time.sleep(0.2)
    frames_a = w.snapshot().state["session_id"], w.snapshot().state["elapsed"]
    time.sleep(0.3)
    assert w.snapshot().paused and w.snapshot().state["elapsed"] == frames_a[1]   # nothing processed while paused
    w.toggle_pause()
    assert wait_for(lambda: w.snapshot().state["elapsed"] > frames_a[1])

    w.stop()
    assert wait_for(lambda: not w.snapshot().running)
    snap = w.snapshot()
    assert snap.error is None and snap.summary is not None and snap.summary["paused_s"] > 0.3
    assert (tmp_path / f"{snap.summary['session_id']}.json").exists()


def test_worker_reports_camera_error(monkeypatch):
    class Dead(FakeCap):
        def isOpened(self): return False
    monkeypatch.setattr(cv2, "VideoCapture", Dead)
    import src.detection.face_detector as fd
    monkeypatch.setattr(fd, "FaceDetector", FakeDet)
    s = Settings(); s.sound_enabled = False
    w = MonitorWorker(); w.start(s)
    assert wait_for(lambda: not w.snapshot().running)
    assert "Cannot open camera" in (w.snapshot().error or "")
