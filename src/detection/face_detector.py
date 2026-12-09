"""MediaPipe Face Landmarker wrapper (Tasks API). Returns pixel landmarks (478, 2)."""
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

from config import MODEL_PATH, MODEL_URL


def ensure_model(path: Path = MODEL_PATH) -> Path:
    path = Path(path)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading face_landmarker.task -> {path} ...")
    try:
        urllib.request.urlretrieve(MODEL_URL, path)
    except Exception as e:
        raise RuntimeError(
            f"Could not download the model ({e}). Download it manually from\n{MODEL_URL}\n"
            f"and save it as {path}") from e
    return path


class FaceDetector:
    def __init__(self, model_path: Path = MODEL_PATH):
        import mediapipe as mp
        from mediapipe.tasks import python as mpp
        from mediapipe.tasks.python import vision
        self._mp = mp
        opts = vision.FaceLandmarkerOptions(
            base_options=mpp.BaseOptions(model_asset_path=str(ensure_model(model_path))),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(opts)
        self._last_ts = 0

    def detect(self, frame_bgr: np.ndarray):
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        ts = max(int(time.monotonic() * 1000), self._last_ts + 1)   # must strictly increase
        self._last_ts = ts
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        res = self._landmarker.detect_for_video(image, ts)
        if not res.face_landmarks:
            return None
        return np.array([[p.x * w, p.y * h] for p in res.face_landmarks[0]], dtype=np.float64)

    def close(self):
        self._landmarker.close()
