"""Background monitoring thread so dashboard widgets (pause/stop/recalibrate) never interrupt capture."""
import collections
import threading
import time
from dataclasses import dataclass
from typing import Optional

import cv2

from config import Settings


@dataclass
class Snapshot:
    running: bool
    paused: bool
    error: Optional[str]
    state: Optional[dict]
    frame: object
    history: list
    notifications: list
    summary: Optional[dict]


class MonitorWorker:
    def __init__(self):
        self._lock = threading.RLock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._cmds = collections.deque()
        self.running = False
        self.paused = False
        self.error: Optional[str] = None
        self._frame = None
        self._state = None
        self._summary = None
        self._history = collections.deque(maxlen=400)
        self._notes = collections.deque(maxlen=30)

    # ---- controls (called from the UI thread) ----
    def start(self, settings: Settings):
        with self._lock:
            if self.running:
                return
            self._stop.clear(); self._cmds.clear()
            self.paused, self.error, self._frame, self._state, self._summary = False, None, None, None, None
            self._history.clear(); self._notes.clear()
            self.running = True
            self._thread = threading.Thread(target=self._run, args=(settings,), daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 8.0):
        self._stop.set()
        t = self._thread
        if t and t.is_alive():
            t.join(timeout)

    def toggle_pause(self):
        with self._lock:
            if self.running:
                self.paused = not self.paused

    def recalibrate(self):
        self._cmds.append("recalibrate")

    def snapshot(self) -> Snapshot:
        with self._lock:
            return Snapshot(self.running, self.paused, self.error, self._state, self._frame,
                            list(self._history), list(self._notes), self._summary)

    # ---- worker thread ----
    def _run(self, s: Settings):
        pipe = cap = None
        summary = None
        try:
            from src.pipeline import DriveGuardPipeline
            pipe = DriveGuardPipeline(s)
            cap = cv2.VideoCapture(s.camera_index)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, s.frame_width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, s.frame_height)
            if not cap.isOpened():
                raise RuntimeError(f"Cannot open camera {s.camera_index}. Close other apps using it or pick another index.")
            pipe.start_session()
            paused_local, last_hist = False, 0.0
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError("Camera stopped delivering frames.")
                now = time.time()
                while self._cmds:
                    if self._cmds.popleft() == "recalibrate" and not paused_local:
                        pipe.recalibrate(now)
                want = self.paused
                if want and not paused_local:
                    pipe.pause(now); paused_local = True
                elif not want and paused_local:
                    pipe.resume(now); paused_local = False
                if paused_local:
                    time.sleep(0.03)            # keep draining camera buffer, skip processing
                    continue
                out, st = pipe.process(frame, now)
                rgb = cv2.cvtColor(out, cv2.COLOR_BGR2RGB)
                with self._lock:
                    self._frame, self._state = rgb, st
                    self._notes.extend(st["notifications"])
                    if now - last_hist >= 0.2:
                        last_hist = now
                        self._history.append({"t": now, "ear": st["ear"], "mar": st["mar"], "yaw": st["yaw"],
                                              "pitch": st["pitch"], "score": st["score"],
                                              "ear_thr": st["ear_thr"], "mar_thr": st["mar_thr"]})
        except Exception as e:                  # surfaced in the UI
            self.error = str(e)
        finally:
            try:
                if pipe is not None:
                    summary = pipe.end_session()
                    pipe.close()
            except Exception as e:
                self.error = self.error or str(e)
            if cap is not None:
                cap.release()
            with self._lock:
                self.running, self.paused, self._summary = False, False, summary


_MONITOR: Optional[MonitorWorker] = None


def get_monitor_singleton() -> MonitorWorker:
    global _MONITOR
    if _MONITOR is None:
        _MONITOR = MonitorWorker()
    return _MONITOR


def scan_cameras(max_index: int = 5) -> list:
    found = []
    for i in range(max_index):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            found.append(i)
        cap.release()
    return found
