"""Driver safety score (0-100) with user-defined weights."""
from config import Settings
from src.monitoring.safety_engine import DROWSY, YAWN, DISTRACT, NOFACE

GRADES = [(90, "Excellent", "#22c55e"), (75, "Good", "#84cc16"),
          (60, "Fair", "#f59e0b"), (0, "At risk", "#ef4444")]
LABELS = {DROWSY: "Drowsiness", YAWN: "Yawning", DISTRACT: "Distraction", NOFACE: "Face lost"}


def grade_for(score: float):
    for thr, name, color in GRADES:
        if score >= thr:
            return name, color
    return GRADES[-1][1], GRADES[-1][2]


def weights(s: Settings) -> dict:
    return {DROWSY: s.score_w_drowsiness, YAWN: s.score_w_yawning,
            DISTRACT: s.score_w_distraction, NOFACE: s.score_w_face_lost}


def compute_score(s: Settings, counts: dict, danger_counts: dict,
                  status_seconds: dict, duration_s: float) -> dict:
    """score = 100 - penalty.  penalty = sum(count*w + danger_count*w*(mult-1))
    + DANGER_s*w_danger + WARNING_s*w_warning, scaled by min(1, ref/duration) if normalising."""
    pen = {}
    for t, w in weights(s).items():
        c, d = counts.get(t, 0), (danger_counts or {}).get(t, 0)
        pen[LABELS[t]] = c * w + d * w * (s.score_danger_mult - 1.0)
    pen["Time in DANGER"] = status_seconds.get("DANGER", 0.0) * s.score_w_danger_sec
    pen["Time in WARNING"] = status_seconds.get("WARNING", 0.0) * s.score_w_warning_sec
    raw = sum(pen.values())
    factor = 1.0
    if s.score_normalize and duration_s > 0:
        factor = min(1.0, (s.score_ref_minutes * 60.0) / duration_s)
    penalty = raw * factor
    score = max(0.0, min(100.0, 100.0 - penalty))
    grade, color = grade_for(score)
    return {"score": round(score, 1), "grade": grade, "color": color,
            "penalty": round(penalty, 1), "raw_penalty": round(raw, 1),
            "factor": round(factor, 3),
            "breakdown": {k: round(v * factor, 1) for k, v in pen.items()}}
