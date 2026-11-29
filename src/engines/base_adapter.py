from __future__ import annotations
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import numpy as np


class EngineError(Exception): pass
class EngineNotInstalled(EngineError): pass
class NotSupported(EngineError): pass
class Cancelled(Exception): pass


@dataclass
class Capabilities:
    cloning: bool = False
    emotion: bool = False
    speed: bool = True
    seed: bool = False
    prosody: bool = False         # pitch/rhythm variability knobs (not real emotion)
    emotion_params: bool = False  # real emotion/expressiveness controls (not just speed/volume)
    languages: list[str] = field(default_factory=list)


class BaseTTSAdapter(ABC):
    id = "base"; name = "Base"
    supports_low_ram = False      # True if the engine has a lower-memory loading mode
    def __init__(self):
        self._cancel = threading.Event()

    @abstractmethod
    def initialize(self, voice: str | None = None) -> None: ...
    def unload(self) -> None: pass
    @abstractmethod
    def generate(self, text: str, *, speed: float = 1.0, seed: int | None = None,
                 language: str = "hi", style: dict | None = None) -> tuple[np.ndarray, int]:
        """Return (mono float32 audio in [-1,1], sample_rate)."""
    def clone_voice(self, sample_path: str, name: str):
        raise NotSupported(f"{self.name} does not support voice cloning.")
    @abstractmethod
    def get_supported_languages(self) -> list[str]: ...
    @abstractmethod
    def get_capabilities(self) -> Capabilities: ...
    @abstractmethod
    def get_memory_estimate(self) -> int:
        """Approximate RAM in MB when loaded."""
    def validate_input(self, text: str, language: str) -> None:
        if not text.strip(): raise EngineError("Empty text.")
        langs = self.get_supported_languages()
        if langs and language not in langs:
            raise EngineError(f"{self.name} does not support language '{language}'.")
    def cancel(self) -> None: self._cancel.set()
    def reset_cancel(self) -> None: self._cancel.clear()
    def health_check(self) -> tuple[bool, str]: return True, "ok"
