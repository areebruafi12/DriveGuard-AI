"""Central monitoring pipeline: frame in -> annotated frame + state dict out."""
import time
from collections import deque
from datetime import datetime
from typing import Optional

import cv2
import numpy as np

from config import Settings, REPORT_DIR
from src.alerts.alert_manager import AlertManager
from src.alerts.workflows import Incident, WorkflowEngine
from src.analytics.event_logger import EventLogger
from src.analytics.scoring import compute_score
from src.analytics.session_report import build_summary, save_summary
from src.detection.head_pose import estimate_head_pose
from src.monitoring.safety_engine import (SafetyEngine, FrameMetrics, DROWSY, DANGER, EVENT_TYPES)
from src.utils.calculations import both_eyes_ear, mouth_aspect_ratio, MOUTH, Smoother
from src.utils.visualization import draw_overlay


class Calibrator:
    """Learns the driver's own 'normal' (eyes open, mouth closed, looking forward)."""
    def __init__(self, seconds: float):
        self.seconds, self.face_time = seconds, 0.0
        self.ear, self.mar, self.yaw, self.pitch = [], [], [], []

    def add(self, dt, ear, mar, yaw, pitch):
        self.face_time += min(dt, 0.2)
        self.ear.append(ear); self.mar.append(mar); self.yaw.append(yaw); self.pitch.append(pitch)

    @property
    def done(self): return self.face_time >= self.seconds and len(self.ear) >= 20

    @property
    def progress(self): return min(self.face_time / self.seconds, 1.0)

    def result(self) -> dict:
        open_ear = float(np.percentile(self.ear, 70))     # ignore blinks
        mar_med = float(np.median(self.mar))
        return {
            "open_ear": round(open_ear, 3),
            "ear_threshold": round(float(np.clip(0.75 * open_ear, 0.12, 0.28)), 3),
            "rest_mar": round(mar_med, 3),
            "mar_threshold": round(max(0.45, mar_med + 0.35), 3),
            "yaw_baseline": round(float(np.median(self.yaw)), 2),
            "pitch_baseline": round(float(np.median(self.pitch)), 2),
        }


class DriveGuardPipeline:
    def __init__(self, settings: Optional[Settings] = None, detector=None,
                 logger: Optional[EventLogger] = None, alerts: Optional[AlertManager] = None,
                 workflows: Optional[WorkflowEngine] = None, report_dir=REPORT_DIR):
        self.s = settings or Settings.load()
        if detector is None:
            from src.detection.face_detector import FaceDetector
            detector = FaceDetector()
        self.detector = detector
        self.logger = logger or EventLogger()
        self.alerts = alerts or AlertManager(self.s)
        self.workflows = workflows or WorkflowEngine.from_file()
        self.report_dir = report_dir
        self.session_id: Optional[str] = None

    # ---------------- session lifecycle ----------------
    def start_session(self, now: Optional[float] = None):
        now = now if now is not None else time.time()
        self.session_id = datetime.fromtimestamp(now).strftime("S%Y%m%d-%H%M%S")
        self.engine = SafetyEngine(self.s)
        self.started, self.frames, self._last_t, self._fps = now, 0, None, 0.0
        self.status_seconds = {"NORMAL": 0.0, "WARNING": 0.0, "DANGER": 0.0, "CALIBRATING": 0.0}
        self.danger_counts = {t: 0 for t in EVENT_TYPES}
        self.paused_total, self._paused_at, self._prev_status = 0.0, None, "NORMAL"
        self.yaw_base = self.pitch_base = 0.0
        self.calib_result = None
        self._smooth = {k: Smoother(3) for k in ("ear", "mar", "yaw", "pitch", "roll")}
        self.calibrator = Calibrator(self.s.calibration_seconds) if self.s.use_calibration else None

    def recalibrate(self, now: Optional[float] = None):
        now = now if now is not None else time.time()
        self._log(self.engine.flush(now))
        self.calibrator = Calibrator(self.s.calibration_seconds)

    def pause(self, now: Optional[float] = None):
        if self.session_id is None or self._paused_at is not None:
            return
        now = now if now is not None else time.time()
        self._log(self.engine.flush(now))
        self._paused_at = now

    def resume(self, now: Optional[float] = None):
        if self._paused_at is None:
            return
        now = now if now is not None else time.time()
        self.paused_total += now - self._paused_at
        self._paused_at, self._last_t = None, None
        self.engine.reset_runtime()
        for sm in self._smooth.values():
            sm.reset()

    def end_session(self, now: Optional[float] = None) -> Optional[dict]:
        if self.session_id is None:
            return None
        now = now if now is not None else time.time()
        if self._paused_at is not None:
            self.paused_total += now - self._paused_at
            self._paused_at = None
        self._log(self.engine.flush(now))
        summary = build_summary(self.session_id, self.started, now, self.frames, self.status_seconds,
                                dict(self.engine.counts), self.calib_result,
                                danger_counts=dict(self.danger_counts), paused_s=self.paused_total,
                                driver=self.s.driver_name, vehicle=self.s.vehicle_id)
        save_summary(summary, self.report_dir)
        self.session_id = None
        return summary

    def close(self):
        if hasattr(self.detector, "close"):
            self.detector.close()

    def _log(self, records):
        for r in records:
            self.logger.log(self.session_id, r.event_type, r.severity, r.start_ts, r.duration)
            if r.severity == DANGER:
                self.danger_counts[r.event_type] = self.danger_counts.get(r.event_type, 0) + 1

    # ---------------- per-frame ----------------
    def process(self, frame_bgr, now: Optional[float] = None, draw: bool = True):
        if self.session_id is None:
            self.start_session(now)
        now = now if now is not None else time.time()
        frame = cv2.flip(frame_bgr, 1)            # mirror: left/right match the screen
        h, w = frame.shape[:2]
        xy = self.detector.detect(frame)

        dt = 0.0 if self._last_t is None else max(now - self._last_t, 1e-6)
        self._last_t = now
        if dt:
            inst = 1.0 / dt
            self._fps = inst if not self._fps else 0.9 * self._fps + 0.1 * inst
        self.frames += 1

        m, raw_yaw, raw_pitch = FrameMetrics(), 0.0, 0.0
        if xy is not None:
            m.face_found = True
            m.ear = self._smooth["ear"].update(both_eyes_ear(xy))
            m.mar = self._smooth["mar"].update(mouth_aspect_ratio(xy[MOUTH]))
            pose = estimate_head_pose(xy, w, h)
            if pose:
                raw_yaw = self._smooth["yaw"].update(pose[0])
                raw_pitch = self._smooth["pitch"].update(pose[1])
                m.roll = self._smooth["roll"].update(pose[2])
            m.yaw, m.pitch = raw_yaw - self.yaw_base, raw_pitch - self.pitch_base

        calibrating = self.calibrator is not None and not self.calibrator.done
        if calibrating:
            if m.face_found:
                self.calibrator.add(dt, m.ear, m.mar, raw_yaw, raw_pitch)
            if self.calibrator.done:
                self._apply_calibration()
                calibrating = False

        notes = []
        if calibrating:
            status, message, alert, perclos = (
                "CALIBRATING",
                "Look straight ahead, eyes open, mouth closed" if m.face_found else "Show your face to the camera",
                None, 0.0)
        else:
            out = self.engine.update(m, now)
            self._log(out.ended)
            status, message, alert, perclos = out.status, out.message, out.alert, out.perclos
            played = self.alerts.play(alert, now)
            incidents = [Incident(t, DANGER if t == DROWSY else "WARNING",
                                  f"{t.replace('_', ' ').title()} detected", now, self.session_id)
                         for t in out.started]
            if status == DANGER and self._prev_status != DANGER:
                incidents.append(Incident("STATUS_DANGER", DANGER, message, now, self.session_id))
            self._prev_status = status
            ctx = {"driver_name": self.s.driver_name, "vehicle_id": self.s.vehicle_id}
            for inc in incidents:
                for n in self.workflows.handle(inc, ctx):
                    notes.append(n)
                    if "sound" in n["actions"] and not played:
                        played = self.alerts.play("danger", now)

        self.status_seconds[status] = self.status_seconds.get(status, 0.0) + dt
        elapsed = now - self.started - self.paused_total
        sc = compute_score(self.s, self.engine.counts, self.danger_counts, self.status_seconds, max(elapsed, 1.0))
        state = {
            "session_id": self.session_id, "status": status, "message": message,
            "face_found": m.face_found, "ear": m.ear, "mar": m.mar,
            "yaw": m.yaw, "pitch": m.pitch, "roll": m.roll,
            "ear_thr": self.engine.ear_thr, "mar_thr": self.engine.mar_thr,
            "perclos": perclos, "fps": self._fps, "elapsed": elapsed,
            "calibrating": calibrating,
            "calib_progress": self.calibrator.progress if self.calibrator else 1.0,
            "counts": dict(self.engine.counts), "alert": alert, "notifications": notes,
            "score": sc["score"], "grade": sc["grade"], "grade_color": sc["color"],
        }
        if draw:
            frame = draw_overlay(frame, xy, state)
        return frame, state

    def _apply_calibration(self):
        r = self.calibrator.result()
        self.calib_result = r
        self.engine.set_thresholds(r["ear_threshold"], r["mar_threshold"])
        self.yaw_base, self.pitch_base = r["yaw_baseline"], r["pitch_baseline"]
