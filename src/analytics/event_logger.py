"""Append-only CSV event log + loader."""
import csv
from datetime import datetime
from pathlib import Path

import pandas as pd

from config import LOG_PATH

COLUMNS = ["event_id", "session_id", "event_type", "severity", "timestamp", "duration_s"]
TS_FMT = "%Y-%m-%d %H:%M:%S"


class EventLogger:
    def __init__(self, path: Path = LOG_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            with open(self.path, "w", newline="") as f:
                csv.writer(f).writerow(COLUMNS)
        with open(self.path, newline="") as f:
            self._next_id = max(sum(1 for _ in f) - 1, 0) + 1

    def log(self, session_id: str, event_type: str, severity: str,
            start_ts: float, duration: float) -> int:
        eid = self._next_id
        with open(self.path, "a", newline="") as f:
            csv.writer(f).writerow([eid, session_id, event_type, severity,
                                    datetime.fromtimestamp(start_ts).strftime(TS_FMT),
                                    round(duration, 2)])
        self._next_id += 1
        return eid


def load_events(path: Path = LOG_PATH) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(path)
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df
