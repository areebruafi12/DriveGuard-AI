from src.monitoring.monitors import SustainedEvent, PerclosTracker
from src.monitoring.safety_engine import SafetyEngine, FrameMetrics, DROWSY, YAWN, DISTRACT, NOFACE
from config import Settings


def run(ev, pattern, dt=0.05, t0=0.0):
    t, starts, ends = t0, 0, []
    for active in pattern:
        tick = ev.update(active, t)
        starts += tick.started
        if tick.ended:
            ends.append(tick.ended)
        t += dt
    return starts, ends, t


def test_blink_is_not_an_event():
    ev = SustainedEvent(1.5)
    starts, ends, _ = run(ev, [True] * 6 + [False] * 40)      # 0.3 s blink
    assert starts == 0 and ends == []


def test_long_closure_is_one_event_with_duration():
    ev = SustainedEvent(1.5)
    starts, ends, _ = run(ev, [True] * 60 + [False] * 20)     # 3 s
    assert starts == 1 and len(ends) == 1
    assert 2.8 < ends[0][1] < 3.1


def test_gap_within_grace_does_not_split():
    ev = SustainedEvent(1.5, grace=0.25)
    starts, ends, _ = run(ev, [True] * 30 + [False] * 3 + [True] * 30 + [False] * 20)
    assert starts == 1 and len(ends) == 1


def test_cooldown_blocks_duplicate():
    ev = SustainedEvent(1.0, cooldown=3.0)
    s1, e1, t = run(ev, [True] * 30 + [False] * 10)           # event, ends
    s2, e2, _ = run(ev, [True] * 30 + [False] * 10, t0=t)     # within cooldown -> blocked
    assert s1 == 1 and s2 == 0


def test_perclos():
    p = PerclosTracker(60)
    for i in range(1200):                                      # 60 s at 20 fps, 25% closed
        v = p.update(i * 0.05, closed=(i % 4 == 0))
    assert 0.2 < v < 0.3


def test_engine_yawn_suppresses_drowsy():
    eng = SafetyEngine(Settings())
    t = 0.0
    for _ in range(100):                                       # eyes squint + wide mouth
        eng.update(FrameMetrics(True, ear=0.1, mar=0.9), t); t += 0.05
    assert eng.counts[YAWN] == 1 and eng.counts[DROWSY] == 0


def test_engine_noface_and_distraction():
    eng = SafetyEngine(Settings())
    t = 0.0
    for _ in range(80):
        eng.update(FrameMetrics(False), t); t += 0.05
    for _ in range(80):
        eng.update(FrameMetrics(True, ear=0.3, mar=0.0, yaw=40), t); t += 0.05
    assert eng.counts[NOFACE] == 1 and eng.counts[DISTRACT] == 1
