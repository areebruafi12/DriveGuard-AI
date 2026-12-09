"""Per-session summary (JSON) + loaders used by analytics / reports."""
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from config import REPORT_DIR, Settings
from src.analytics.scoring import compute_score
from src.monitoring.safety_engine import EVENT_TYPES


def build_summary(session_id, started, ended, frames, status_seconds, counts, calibration,
                  danger_counts=None, paused_s=0.0, driver="", vehicle=""):
    duration = max(ended - started - paused_s, 1e-6)
    total = sum(counts.values())
    return {
        "session_id": session_id,
        "started_at": datetime.fromtimestamp(started).isoformat(timespec="seconds"),
        "ended_at": datetime.fromtimestamp(ended).isoformat(timespec="seconds"),
        "duration_s": round(duration, 1),
        "paused_s": round(paused_s, 1),
        "frames": frames,
        "avg_fps": round(frames / duration, 1),
        "total_events": total,
        "events_per_hour": round(total / duration * 3600, 1),
        "counts": counts,
        "danger_counts": danger_counts or {},
        "status_seconds": {k: round(v, 1) for k, v in status_seconds.items()},
        "calibration": calibration,
        "driver": driver, "vehicle": vehicle,
    }


def save_summary(summary: dict, folder: Path = REPORT_DIR) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{summary['session_id']}.json"
    path.write_text(json.dumps(summary, indent=2))
    return path


def load_summary_dicts(folder: Path = REPORT_DIR) -> list:
    out = []
    for p in sorted(Path(folder).glob("*.json")):
        try:
            out.append(json.loads(p.read_text()))
        except Exception:
            continue
    return out


def score_summary(d: dict, s: Settings) -> dict:
    return compute_score(s, d.get("counts", {}), d.get("danger_counts", {}),
                         d.get("status_seconds", {}), d.get("duration_s", 0.0))


def load_summaries(folder: Path = REPORT_DIR, settings: Optional[Settings] = None) -> pd.DataFrame:
    """One row per session; the score is recomputed with the CURRENT scoring weights."""
    s = settings or Settings.load()
    rows = []
    for d in load_summary_dicts(folder):
        sc = score_summary(d, s)
        row = {"session_id": d["session_id"], "started_at": d.get("started_at"),
               "duration_s": d.get("duration_s", 0), "avg_fps": d.get("avg_fps", 0),
               "total_events": d.get("total_events", 0), "events_per_hour": d.get("events_per_hour", 0),
               "driver": d.get("driver", ""), "vehicle": d.get("vehicle", ""),
               "score": sc["score"], "grade": sc["grade"]}
        for t in EVENT_TYPES:
            row[t] = d.get("counts", {}).get(t, 0)
        for k in ("NORMAL", "WARNING", "DANGER"):
            row[f"{k}_s"] = d.get("status_seconds", {}).get(k, 0.0)
        rows.append(row)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["started_at"] = pd.to_datetime(df["started_at"])
        df = df.sort_values("started_at").reset_index(drop=True)
    return df
