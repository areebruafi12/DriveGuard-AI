"""Audio alerts (pygame). Tones are synthesised on first run -> no asset files to ship."""
import wave
from typing import Optional

import numpy as np

from config import Settings, SOUND_DIR

SR = 22050
PATTERNS = {
    "yawn": [(600, 0.25)],
    "distraction": [(800, 0.15), (0, 0.10), (800, 0.15)],
    "noface": [(500, 0.30), (0, 0.10), (400, 0.30)],
    "drowsy": [(1000, 0.20), (0, 0.08)] * 3,
    "danger": [(1200, 0.15), (0, 0.05)] * 6,
}


def _segment(freq: float, dur: float) -> np.ndarray:
    n = int(SR * dur)
    if freq == 0:
        return np.zeros(n)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.ones(n)
    f = max(min(int(SR * 0.01), n // 2), 1)
    env[:f], env[-f:] = np.linspace(0, 1, f), np.linspace(1, 0, f)
    return 0.6 * np.sin(2 * np.pi * freq * t) * env


def generate_sounds(folder=SOUND_DIR) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, pattern in PATTERNS.items():
        path = folder / f"{name}.wav"
        if path.exists():
            continue
        data = np.concatenate([_segment(f, d) for f, d in pattern])
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((data * 32767).astype(np.int16).tobytes())


class AlertManager:
    def __init__(self, s: Settings):
        self.cooldown = s.alert_cooldown
        self.enabled = s.sound_enabled
        self._last = {}
        self._sounds = {}
        self.last_alert: Optional[str] = None
        if self.enabled:
            try:
                import pygame
                pygame.mixer.init()
                generate_sounds()
                self._sounds = {n: pygame.mixer.Sound(str(SOUND_DIR / f"{n}.wav")) for n in PATTERNS}
            except Exception as e:          # no audio device, headless server, etc.
                print(f"[alerts] audio disabled: {e}")
                self.enabled = False

    def play(self, kind: Optional[str], now: float) -> bool:
        if not kind:
            return False
        self.last_alert = kind
        if not self.enabled or now - self._last.get(kind, -1e9) < self.cooldown:
            return False
        self._last[kind] = now
        self._sounds[kind].play()
        return True

    def toggle_mute(self) -> bool:
        if self._sounds:
            self.enabled = not self.enabled
        return self.enabled
