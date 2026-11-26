"""Chatterbox Multilingual (MIT licence; Hindi listed among its 23 languages by the model card).
HONEST STATUS: written from the public model card/README; NOT run in the dev sandbox (no torch/GPU there).
- Works fully offline: HF_HUB_OFFLINE=1 is forced; weights must already be in <models>/chatterbox.
- Real emotion control = exaggeration + cfg_weight (+ temperature). No speed parameter (we do NOT pitch-shift to fake it).
- Cancel is checked between chunks only (a running chunk cannot be interrupted in-process).
- Runs in-process for now (separate venv/subprocess isolation is a later task)."""
from __future__ import annotations
import importlib.util, os
from pathlib import Path
import numpy as np
from .base_adapter import BaseTTSAdapter, Capabilities, EngineError, EngineNotInstalled

LANGS = "ar da de el en es fi fr he hi it ja ko ms nl no pl pt ru sv sw tr zh".split()


def ckpt_dir(models_dir: Path) -> Path: return Path(models_dir) / "chatterbox"


def is_installed(models_dir: Path) -> tuple[bool, str]:
    if importlib.util.find_spec("chatterbox") is None:
        return False, "Python package 'chatterbox-tts' not installed in this environment"
    d = ckpt_dir(models_dir)
    if not d.exists() or not any(d.iterdir()):
        return False, "Model files missing in models/chatterbox (download needs your confirmation)"
    return True, "ok"


class ChatterboxAdapter(BaseTTSAdapter):
    id = "chatterbox"; name = "Chatterbox Multilingual (emotion + Hindi)"

    def __init__(self, models_dir: Path, device: str = "cpu", threads: int = 2):
        super().__init__(); self.models_dir = Path(models_dir); self.device = device
        self.threads = threads; self.model = None; self.ref_audio: str | None = None

    def initialize(self, voice: str | None = None) -> None:
        ok, msg = is_installed(self.models_dir)
        if not ok: raise EngineNotInstalled(msg)
        os.environ["HF_HUB_OFFLINE"] = "1"  # never touch the network
        try:
            import torch
            torch.set_num_threads(max(1, self.threads))
            if self.device == "cuda" and not torch.cuda.is_available(): self.device = "cpu"
            from chatterbox.mtl_tts import ChatterboxMultilingualTTS
            loader = getattr(ChatterboxMultilingualTTS, "from_local", None)
            if loader is None: raise EngineError("Installed chatterbox version has no from_local(); update it.")
            self.model = loader(str(ckpt_dir(self.models_dir)), self.device)
        except EngineError: raise
        except MemoryError: raise EngineError("Out of memory loading Chatterbox. Use a larger RAM profile or Piper.")
        except Exception as e: raise EngineError(f"Chatterbox failed to load: {type(e).__name__}: {e}")
        if voice and Path(voice).suffix.lower() == ".wav" and Path(voice).exists(): self.ref_audio = voice

    def unload(self) -> None:
        self.model = None
        try:
            import gc, torch; gc.collect()
            if torch.cuda.is_available(): torch.cuda.empty_cache()
        except Exception: pass

    def generate(self, text, *, speed=1.0, seed=None, language="hi", style=None):
        if self.model is None: raise EngineError("Engine not initialized.")
        self.validate_input(text, "hi" if language == "hinglish" else language)
        st = style or {}
        try:
            import torch
            if seed is not None: torch.manual_seed(seed)
            kw = dict(language_id="hi" if language == "hinglish" else language,
                      exaggeration=st.get("exaggeration", 0.5), cfg_weight=st.get("cfg_weight", 0.5),
                      temperature=st.get("temperature", 0.8))
            if self.ref_audio: kw["audio_prompt_path"] = self.ref_audio
            wav = self.model.generate(text, **kw)
            a = wav.detach().cpu().float().numpy().reshape(-1)
        except MemoryError: raise EngineError("Out of memory during generation. Lower chunk size or RAM-heavy settings.")
        except Exception as e: raise EngineError(f"Chatterbox generation failed: {type(e).__name__}: {e}")
        return a.astype(np.float32), int(self.model.sr)

    def get_supported_languages(self): return LANGS + ["hinglish"]
    def get_capabilities(self):
        return Capabilities(cloning=True, emotion=False, emotion_params=True, speed=False, seed=True, languages=LANGS)
    def get_memory_estimate(self): return 3000  # rough, unverified
    def health_check(self): return is_installed(self.models_dir)
