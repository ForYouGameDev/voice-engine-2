"""TEST-ONLY engine: returns tones, not speech. Enabled with LVS_TEST_MODE=1."""
from __future__ import annotations
import time
import numpy as np
from .base_adapter import BaseTTSAdapter, Capabilities, Cancelled, EngineError


class ToneAdapter(BaseTTSAdapter):
    id = "test-tone"; name = "Test tone (no speech)"
    def __init__(self, delay: float = 0.0, fail_on: set[str] | None = None, emotion: bool = False, speed: bool = True, sr: int = 16000, prosody: bool = False):
        super().__init__(); self.delay = delay; self.fail_on = fail_on or set()
        self.emotion, self.speed_ok, self.sr, self.prosody = emotion, speed, sr, prosody; self.calls: list[str] = []; self.styles: list = []; self.speeds: list = []
    def initialize(self, voice=None): pass
    def generate(self, text, *, speed=1.0, seed=None, language="hi", style=None):
        self.validate_input(text, language)
        if self._cancel.is_set(): raise Cancelled()
        if self.delay: time.sleep(self.delay)
        if text in self.fail_on: raise EngineError("forced failure")
        self.calls.append(text); self.styles.append(style); self.speeds.append(speed); sr = self.sr
        n = int(sr * 0.04 * len(text.split()) / max(0.5, speed)) + 800
        t = np.arange(n) / sr; f = 200 + (sum(map(ord, text)) % 200)
        return (0.4 * np.sin(2 * np.pi * f * t)).astype(np.float32), sr
    def get_supported_languages(self): return []
    def get_capabilities(self): return Capabilities(emotion_params=self.emotion, speed=self.speed_ok, prosody=self.prosody)
    def get_memory_estimate(self): return 1
