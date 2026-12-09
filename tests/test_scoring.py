from config import Settings
from src.analytics.scoring import compute_score, grade_for


def test_perfect_session():
    r = compute_score(Settings(), {}, {}, {"NORMAL": 600}, 600)
    assert r["score"] == 100 and r["grade"] == "Excellent"


def test_weights_and_danger_multiplier():
    s = Settings()                          # drowsiness w=10, mult=1.5
    r = compute_score(s, {"DROWSINESS": 1}, {"DROWSINESS": 1}, {}, 600)
    assert r["score"] == 100 - 15


def test_custom_weights_change_score():
    s = Settings(); s.score_w_yawning = 20
    assert compute_score(s, {"YAWNING": 2}, {}, {}, 600)["score"] == 60


def test_time_penalties():
    s = Settings()
    r = compute_score(s, {}, {}, {"DANGER": 100, "WARNING": 100}, 600)
    assert abs(r["penalty"] - (100 * 0.15 + 100 * 0.05)) < 0.2


def test_normalisation_for_long_sessions():
    s = Settings()                          # ref 30 min
    short = compute_score(s, {"DROWSINESS": 2}, {}, {}, 1800)["score"]
    long_ = compute_score(s, {"DROWSINESS": 2}, {}, {}, 3600)["score"]
    assert long_ > short
    s.score_normalize = False
    assert compute_score(s, {"DROWSINESS": 2}, {}, {}, 3600)["score"] == short


def test_clamped_and_grades():
    assert compute_score(Settings(), {"DROWSINESS": 50}, {}, {}, 60)["score"] == 0
    assert grade_for(92)[0] == "Excellent" and grade_for(50)[0] == "At risk"
