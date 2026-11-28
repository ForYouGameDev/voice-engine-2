"""Piper via its CLI (subprocess = isolated from our env, cancellable).
Supports both CLI flavours (old '--output_file/--length_scale', new '--output-file/--length-scale').
LIMITATION: CLI reloads the (small) voice per chunk. Not verified against real Piper in the dev sandbox."""
from __future__ import annotations
import json, shutil, subprocess, sys, tempfile, time, wave
from pathlib import Path
import numpy as np
from .base_adapter import (BaseTTSAdapter, Capabilities, EngineError, EngineNotInstalled, Cancelled)


def find_exe(models_dir: Path) -> str | None:
    for n in ("piper.exe", "piper"):
        p = models_dir / "piper" / n
        if p.exists(): return str(p)
    for n in ("piper.exe", "piper"):  # pip-installed piper-tts inside the venv
        p = Path(sys.executable).parent / n
        if p.exists(): return str(p)
    return shutil.which("piper")


def list_voices(models_dir: Path) -> list[Path]:
    d = models_dir / "piper" / "voices"
    return sorted(d.glob("*.onnx")) if d.exists() else []


def read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path, "rb") as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2: raise EngineError(f"Unexpected WAV sample width {sw}.")
    a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1: a = a.reshape(-1, ch).mean(axis=1)
    return a, sr


class PiperAdapter(BaseTTSAdapter):
    id = "piper"; name = "Piper (lightweight)"

    def __init__(self, models_dir: Path):
        super().__init__(); self.models_dir = Path(models_dir)
        self.exe: str | None = None; self.model: Path | None = None
        self._help = ""; self._proc: subprocess.Popen | None = None

    def initialize(self, voice: str | None = None) -> None:
        self.exe = find_exe(self.models_dir)
        if not self.exe: raise EngineNotInstalled("Piper executable not found (see README: Piper setup).")
        voices = list_voices(self.models_dir)
        pick = [v for v in voices if voice in (v.stem, str(v))] if voice else voices[:1]
        if not pick: raise EngineNotInstalled("No Piper voice (.onnx + .onnx.json) found in models/piper/voices.")
        self.model = pick[0]
        if not Path(str(self.model) + ".json").exists():
            raise EngineNotInstalled(f"Missing config file {self.model.name}.json")
        try:
            self._help = subprocess.run([self.exe, "--help"], capture_output=True, text=True, timeout=15).stdout \
                         + subprocess.run([self.exe, "--help"], capture_output=True, text=True, timeout=15).stderr
        except Exception as e:
            raise EngineError(f"Cannot run Piper: {e}")

    def _flag(self, name: str) -> str:
        return f"--{name}" if f"--{name}" in self._help else f"--{name.replace('_', '-')}"

    def generate(self, text, *, speed=1.0, seed=None, language="hi", style=None):
        if not self.model: raise EngineError("Engine not initialized.")
        self.validate_input(text, language); self.reset_cancel()
        with tempfile.TemporaryDirectory() as td:
            out = str(Path(td) / "o.wav")
            cmd = [self.exe, "--model", str(self.model), self._flag("output_file"), out,
                   self._flag("length_scale"), f"{1.0 / max(0.5, min(2.0, speed)):.3f}"]
            st = style or {}
            if "noise_scale" in st: cmd += [self._flag("noise_scale"), f"{st['noise_scale']:.3f}"]
            if "noise_w" in st: cmd += [self._flag("noise_w"), f"{st['noise_w']:.3f}"]
            self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.PIPE)
            try:
                self._proc.stdin.write((" ".join(text.split()) + "\n").encode("utf-8")); self._proc.stdin.close()
                while self._proc.poll() is None:
                    if self._cancel.is_set():
                        self._proc.kill(); raise Cancelled()
                    time.sleep(0.05)
                if self._proc.returncode != 0:
                    err = self._proc.stderr.read().decode("utf-8", "replace")[-300:]
                    raise EngineError(f"Piper failed: {err}")
                return read_wav(out)
            finally:
                self._proc = None

    def cancel(self):
        super().cancel()
        if self._proc and self._proc.poll() is None: self._proc.kill()

    def get_supported_languages(self): return []  # decided by the installed voice, not guessed
    def get_capabilities(self): return Capabilities(cloning=False, emotion=False, prosody=True, speed=True, seed=False)
    def get_memory_estimate(self): return 200

    def health_check(self):
        if not find_exe(self.models_dir): return False, "Piper executable missing"
        if not list_voices(self.models_dir): return False, "No voices installed"
        return True, "ok"
