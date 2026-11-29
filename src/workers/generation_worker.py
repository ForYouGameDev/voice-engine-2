"""Runs generation off the UI thread. One worker = one job; UI prevents duplicates."""
from __future__ import annotations
import threading, time
from pathlib import Path
from PySide6.QtCore import QThread, Signal
from ..core.audio_pipeline import generate_audio, GenSettings, GenerationError
from ..core.hardware_detection import detect
from ..core.resource_manager import build_plan, pick_low_ram
from ..engines import parler_adapter
from ..engines.engine_registry import get_adapter
from ..engines.base_adapter import Cancelled, EngineError
from ..audio.audio_export import export_audio
from ..text.pronunciation import PronunciationDict


class GenerationWorker(QThread):
    progress = Signal(int, int, str)
    finished_ok = Signal(str, dict)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, cfg, text: str, engine_id: str, voice: str | None, settings: GenSettings,
                 out_dir: Path, pron_path: Path | None = None, english_voice: str | None = None):
        super().__init__()
        self.cfg, self.text, self.engine_id, self.voice = cfg, text, engine_id, voice
        self.settings, self.out_dir, self.pron_path = settings, out_dir, pron_path
        self.english_voice = english_voice; self._en = None
        self._cancel = threading.Event(); self._adapter = None

    def request_cancel(self):
        self._cancel.set()
        if self._adapter: self._adapter.cancel()
        if self._en: self._en.cancel()

    def run(self):
        adapter = None; en = None
        try:
            hw = detect(); plan = build_plan(self.cfg.ram_profile, self.cfg.power_mode, hw, self.cfg.custom)
            self.settings.chunk_chars = min(self.settings.chunk_chars, plan.chunk_chars)
            if hw.ram_available_mb is not None and hw.ram_available_mb < 700:
                raise GenerationError("Not enough free RAM (<700 MB). Close other apps and retry.")
            notes: list[str] = []; low = False
            mode = getattr(self.cfg, "low_ram_mode", "auto")
            if self.engine_id == "parler":
                low, note = pick_low_ram(mode, parler_adapter.MEM_FP32_MB, parler_adapter.MEM_LOW_MB, plan.memory_budget_mb)
                if note: notes.append(note)
            adapter = self._adapter = get_adapter(self.engine_id, self.cfg.models_path,
                                                  "cuda" if plan.use_gpu else "cpu", plan.threads, low_ram=low)
            need = adapter.get_memory_estimate()
            if need > plan.memory_budget_mb:
                hint = " Set 'Low-RAM mode' to auto/on in Performance." if adapter.supports_low_ram and not low else ""
                raise GenerationError(f"{adapter.name} needs about {need} MB but your current budget is "
                                      f"{plan.memory_budget_mb} MB (RAM profile / free memory). Pick a larger "
                                      f"profile, close other apps, or use a lighter engine.{hint}")
            self.progress.emit(0, 1, "Loading model…")
            adapter.initialize(self.voice)
            if self.settings.text_mode == "mixed_voices" and self.english_voice and self.engine_id == "piper":
                en = self._en = get_adapter("piper", self.cfg.models_path, "cpu", plan.threads)
                en.initialize(self.english_voice)
            pron = PronunciationDict(self.pron_path) if self.pron_path else None
            res = generate_audio(self.text, adapter, self.settings, cancel=self._cancel, pron=pron, en_adapter=en,
                                 progress=lambda d, t, s: self.progress.emit(d, t, s))
            path = self.out_dir / time.strftime("voice_%Y%m%d_%H%M%S.wav")
            export_audio(path, res.audio, res.sr)
            self.finished_ok.emit(str(path), {"duration": res.duration_s, "elapsed": res.elapsed_s,
                                              "rtf": res.rtf, "chunks": res.chunks,
                                              "warnings": notes + res.warnings + plan.warnings})
        except Cancelled:
            self.cancelled.emit()
        except MemoryError:
            self.failed.emit("Out of memory. Choose a lower RAM profile / smaller chunks and retry.")
        except (GenerationError, EngineError, OSError, ValueError) as e:
            self.failed.emit(str(e))
        except Exception as e:  # never die silently
            self.failed.emit(f"Unexpected error: {type(e).__name__}: {e}")
        finally:
            for a in (adapter, en):
                if a:
                    try: a.unload()
                    except Exception: pass
