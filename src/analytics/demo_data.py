"""Synthetic demo sessions so the dashboard / reports can be explored without a camera."""
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from config import LOG_PATH, REPORT_DIR
from src.analytics.event_logger import EventLogger, TS_FMT
from src.analytics.session_report import build_summary, save_summary
from src.monitoring.safety_engine import DROWSY, YAWN, DISTRACT, NOFACE

PREFIX = "DEMO-"


def seed_demo(n_sessions: int = 14, seed: int = 7, log_path: Path = LOG_PATH, report_dir: Path = REPORT_DIR):
    rnd = random.Random(seed)
    logger = EventLogger(log_path)
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    for i in range(n_sessions):
        day = now - timedelta(days=n_sessions - i)
        start = day.replace(hour=rnd.choice([7, 8, 13, 17, 18, 22]), minute=rnd.randint(0, 50))
        dur = rnd.choice([900, 1200, 1800, 2700, 3600, 5400])
        improve = 1.0 - 0.6 * i / n_sessions           # fewer events over time -> visible trend
        late = start.hour >= 21
        rates = {DROWSY: 0.35 + (0.8 if late else 0), YAWN: 1.6, DISTRACT: 1.4, NOFACE: 0.5}   # per 30 min
        sid = f"{PREFIX}{start:%Y%m%d-%H%M%S}"
        counts, danger, ev_rows = {}, {}, []
        for t, r in rates.items():
            k = max(0, round(rnd.gauss(r * improve * dur / 1800, 0.8)))
            counts[t], danger[t] = k, 0
            for _ in range(k):
                off = rnd.uniform(60, dur - 5)
                d = {DROWSY: rnd.uniform(1.5, 4), YAWN: rnd.uniform(1.5, 4), DISTRACT: rnd.uniform(2, 7),
                     NOFACE: rnd.uniform(2, 6)}[t]
                sev = "DANGER" if t == DROWSY or (t == DISTRACT and d >= 4) else "WARNING"
                danger[t] += sev == "DANGER"
                ev_rows.append((t, sev, start + timedelta(seconds=off), d))
        danger_s = sum(d for t, s, _, d in ev_rows if s == "DANGER") + rnd.uniform(0, 5)
        warn_s = sum(d for t, s, _, d in ev_rows if s == "WARNING") + rnd.uniform(0, 8)
        status = {"NORMAL": max(dur - danger_s - warn_s - 8, 0), "WARNING": warn_s, "DANGER": danger_s, "CALIBRATING": 8.0}
        calib = {"open_ear": round(rnd.uniform(0.27, 0.34), 3), "ear_threshold": round(rnd.uniform(0.2, 0.25), 3),
                 "rest_mar": round(rnd.uniform(0.02, 0.08), 3), "mar_threshold": 0.45,
                 "yaw_baseline": round(rnd.uniform(-4, 4), 2), "pitch_baseline": round(rnd.uniform(-5, 5), 2)}
        end = start + timedelta(seconds=dur)
        save_summary(build_summary(sid, start.timestamp(), end.timestamp(), int(dur * rnd.uniform(14, 24)),
                                   status, counts, calib, danger, 0.0, "Demo Driver", "Demo-Car"), report_dir)
        for t, sev, ts, d in sorted(ev_rows, key=lambda r: r[2]):
            logger.log(sid, t, sev, ts.timestamp(), d)


def clear_demo(log_path: Path = LOG_PATH, report_dir: Path = REPORT_DIR) -> int:
    n = 0
    for p in Path(report_dir).glob(f"{PREFIX}*.json"):
        p.unlink(); n += 1
    if Path(log_path).exists():
        df = pd.read_csv(log_path)
        keep = df[~df["session_id"].astype(str).str.startswith(PREFIX)]
        keep.to_csv(log_path, index=False)
    return n
