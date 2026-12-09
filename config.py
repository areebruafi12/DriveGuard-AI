"""Central configuration: paths + user-tunable Settings (persisted to data/settings.json)."""
import json
from dataclasses import dataclass, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "models" / "face_landmarker.task"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
LOG_PATH = ROOT / "data" / "logs" / "events.csv"
REPORT_DIR = ROOT / "data" / "reports"
SETTINGS_PATH = ROOT / "data" / "settings.json"
SOUND_DIR = ROOT / "assets" / "sounds"
ASSETS_DIR = ROOT / "assets"
WORKFLOW_PATH = ROOT / "data" / "workflows.json"
NOTIF_LOG_PATH = ROOT / "data" / "logs" / "notifications.csv"


@dataclass
class Settings:
    # identity (shown in reports / notifications)
    driver_name: str = "Driver"
    vehicle_id: str = "Vehicle-01"
    # camera
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480
    # calibration (personal baselines are measured at session start)
    use_calibration: bool = True
    calibration_seconds: float = 8.0
    # fallback / pre-calibration thresholds
    ear_threshold: float = 0.21        # eyes "closed" below this
    mar_threshold: float = 0.50        # mouth "yawning" above this
    yaw_threshold: float = 25.0        # degrees away from baseline (left/right)
    pitch_threshold: float = 20.0      # degrees away from baseline (up/down)
    # durations (seconds a condition must persist before it becomes an event)
    eye_closure_seconds: float = 1.5
    yawn_seconds: float = 1.5
    distraction_seconds: float = 2.0
    distraction_danger_seconds: float = 4.0
    no_face_seconds: float = 2.0
    event_cooldown: float = 3.0        # min gap between two events of same type
    # fatigue rules
    perclos_window: float = 60.0
    perclos_threshold: float = 0.20    # fraction of time eyes closed in window
    yawn_fatigue_count: int = 3        # yawns ...
    yawn_fatigue_window_min: float = 10.0  # ... within this many minutes -> DANGER
    # safety score (0-100): penalties per event, time spent in WARNING/DANGER
    score_w_drowsiness: float = 10.0
    score_w_yawning: float = 3.0
    score_w_distraction: float = 5.0
    score_w_face_lost: float = 2.0
    score_danger_mult: float = 1.5       # extra weight for events that reached DANGER severity
    score_w_danger_sec: float = 0.15     # penalty per second in DANGER
    score_w_warning_sec: float = 0.05    # penalty per second in WARNING
    score_normalize: bool = True         # long sessions are scored per reference window
    score_ref_minutes: float = 30.0
    # alerts
    sound_enabled: bool = True
    alert_cooldown: float = 5.0

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        if SETTINGS_PATH.exists():
            try:
                data = json.loads(SETTINGS_PATH.read_text())
                for k, v in data.items():
                    if hasattr(s, k):
                        setattr(s, k, type(getattr(s, k))(v))
            except Exception:
                pass
        return s

    def save(self) -> None:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps(asdict(self), indent=2))
