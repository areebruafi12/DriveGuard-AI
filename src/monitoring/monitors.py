"""Temporal logic: turns noisy per-frame booleans into validated events."""
from collections import deque
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class Tick:
    started: bool = False
    ended: Optional[Tuple[float, float]] = None   # (start_time, duration)


class SustainedEvent:
    """A condition must stay active >= min_duration to become an event.

    - grace: brief gaps (blinks, landmark jitter) don't reset the run
    - cooldown: after an event ends, no new event for `cooldown` s (stops duplicate counts)
    - one event is reported once, with its full duration when it ends
    """
    def __init__(self, min_duration: float, cooldown: float = 3.0, grace: float = 0.25):
        self.min_duration, self.cooldown, self.grace = min_duration, cooldown, grace
        self._run_start: Optional[float] = None
        self._last_active = 0.0
        self._event_start: Optional[float] = None
        self._cooldown_until = 0.0
        self.triggered = False

    def active_for(self, now: float) -> float:
        return 0.0 if self._run_start is None else now - self._run_start

    def update(self, active: bool, now: float) -> Tick:
        tick = Tick()
        if active:
            if self._run_start is None:
                self._run_start = now
            self._last_active = now
            if (not self.triggered and now - self._run_start >= self.min_duration
                    and now >= self._cooldown_until):
                self.triggered, self._event_start = True, self._run_start
                tick.started = True
        elif self._run_start is not None and now - self._last_active > self.grace:
            tick.ended = self._finish(now)
        return tick

    def flush(self, now: float) -> Optional[Tuple[float, float]]:
        return self._finish(now) if self._run_start is not None else None

    def _finish(self, now: float):
        ended = None
        if self.triggered:
            ended = (self._event_start, max(self._last_active - self._event_start, 0.0))
            self._cooldown_until = now + self.cooldown
        self.triggered, self._run_start, self._event_start = False, None, None
        return ended


class PerclosTracker:
    """PERCLOS = fraction of time eyes were closed over a sliding window."""
    MIN_COVERAGE = 10.0   # seconds of data before the value is trusted

    def __init__(self, window: float = 60.0):
        self.window = window
        self._samples = deque()     # (t, dt, closed)
        self._last_t: Optional[float] = None
        self._closed = 0.0
        self._total = 0.0

    def update(self, now: float, closed: bool) -> float:
        dt = 0.0 if self._last_t is None else min(now - self._last_t, 0.5)
        self._last_t = now
        self._samples.append((now, dt, closed))
        self._total += dt
        self._closed += dt if closed else 0.0
        while self._samples and now - self._samples[0][0] > self.window:
            _, d, c = self._samples.popleft()
            self._total -= d
            self._closed -= d if c else 0.0
        return self.value

    @property
    def value(self) -> float:
        return self._closed / self._total if self._total >= self.MIN_COVERAGE else 0.0
