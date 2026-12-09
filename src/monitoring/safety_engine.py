"""Combines drowsiness / yawn / distraction / face-lost monitors into one safety status."""
from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional

from config import Settings
from src.monitoring.monitors import SustainedEvent, PerclosTracker

DROWSY, YAWN, DISTRACT, NOFACE = "DROWSINESS", "YAWNING", "DISTRACTION", "FACE_LOST"
EVENT_TYPES = [DROWSY, YAWN, DISTRACT, NOFACE]
NORMAL, WARNING, DANGER = "NORMAL", "WARNING", "DANGER"
_RANK = {NORMAL: 0, WARNING: 1, DANGER: 2}
_ALERT = {DROWSY: "drowsy", DISTRACT: "distraction", YAWN: "yawn", NOFACE: "noface"}


@dataclass
class FrameMetrics:
    face_found: bool = False
    ear: float = 0.0
    mar: float = 0.0
    yaw: float = 0.0      # relative to calibrated baseline
    pitch: float = 0.0
    roll: float = 0.0


@dataclass
class EventRecord:
    event_type: str
    severity: str
    start_ts: float
    duration: float


@dataclass
class EngineOutput:
    status: str = NORMAL
    message: str = "Driver attentive"
    started: List[str] = field(default_factory=list)
    ended: List[EventRecord] = field(default_factory=list)
    active: List[str] = field(default_factory=list)
    perclos: float = 0.0
    alert: Optional[str] = None


class SafetyEngine:
    def __init__(self, s: Settings):
        self.s = s
        self.ear_thr, self.mar_thr = s.ear_threshold, s.mar_threshold
        self.counts = {t: 0 for t in EVENT_TYPES}
        self.reset_runtime()

    def reset_runtime(self):
        """Fresh timers/windows (counts and thresholds are kept). Used after pause."""
        s = self.s
        cd = s.event_cooldown
        self.monitors = {
            DROWSY: SustainedEvent(s.eye_closure_seconds, cd),
            YAWN: SustainedEvent(s.yawn_seconds, cd),
            DISTRACT: SustainedEvent(s.distraction_seconds, cd, grace=0.5),
            NOFACE: SustainedEvent(s.no_face_seconds, cd, grace=0.3),
        }
        self.perclos = PerclosTracker(s.perclos_window)
        self.yawn_times = deque()

    def set_thresholds(self, ear_thr=None, mar_thr=None):
        if ear_thr is not None:
            self.ear_thr = ear_thr
        if mar_thr is not None:
            self.mar_thr = mar_thr

    def _record(self, etype: str, start: float, dur: float) -> EventRecord:
        sev = WARNING
        if etype == DROWSY or (etype == DISTRACT and dur >= self.s.distraction_danger_seconds):
            sev = DANGER
        return EventRecord(etype, sev, start, dur)

    def update(self, m: FrameMetrics, now: float) -> EngineOutput:
        s, out = self.s, EngineOutput()
        found = m.face_found
        yawning = found and m.mar > self.mar_thr
        eyes_closed = found and m.ear < self.ear_thr
        away = found and (abs(m.yaw) > s.yaw_threshold or abs(m.pitch) > s.pitch_threshold)
        conditions = {
            DROWSY: eyes_closed and not yawning,     # eyes squint during a yawn: not drowsiness
            YAWN: yawning,
            DISTRACT: away,
            NOFACE: not found,
        }
        if found:
            out.perclos = self.perclos.update(now, eyes_closed)
        else:
            out.perclos = self.perclos.value

        for etype, mon in self.monitors.items():
            tick = mon.update(conditions[etype], now)
            if tick.started:
                self.counts[etype] += 1
                out.started.append(etype)
                if etype == YAWN:
                    self.yawn_times.append(now)
            if tick.ended:
                out.ended.append(self._record(etype, *tick.ended))
        out.active = [t for t, mon in self.monitors.items() if mon.triggered]

        # recent-yawn window
        horizon = s.yawn_fatigue_window_min * 60
        while self.yawn_times and now - self.yawn_times[0] > horizon:
            self.yawn_times.popleft()

        # ---- status = highest severity among all active reasons ----
        reasons = []
        if DROWSY in out.active:
            reasons.append((DANGER, "DROWSINESS: eyes closed too long"))
        if DISTRACT in out.active:
            long_ = self.monitors[DISTRACT].active_for(now) >= s.distraction_danger_seconds
            reasons.append((DANGER if long_ else WARNING, "DISTRACTION: eyes off the road"))
        if len(self.yawn_times) >= s.yawn_fatigue_count:
            reasons.append((DANGER, f"FATIGUE: {len(self.yawn_times)} yawns recently"))
        if YAWN in out.active:
            reasons.append((WARNING, "YAWNING detected"))
        if NOFACE in out.active:
            reasons.append((WARNING, "Face not visible"))
        if out.perclos >= s.perclos_threshold:
            reasons.append((WARNING, f"High PERCLOS ({out.perclos:.0%})"))
        if reasons:
            out.status, out.message = max(reasons, key=lambda r: _RANK[r[0]])

        for t in (DROWSY, DISTRACT, YAWN, NOFACE):
            if t in out.active:
                out.alert = _ALERT[t]
                break
        if out.status == DANGER and out.alert is None:
            out.alert = "danger"
        return out

    def flush(self, now: float) -> List[EventRecord]:
        recs = []
        for etype, mon in self.monitors.items():
            ended = mon.flush(now)
            if ended:
                recs.append(self._record(etype, *ended))
        return recs
