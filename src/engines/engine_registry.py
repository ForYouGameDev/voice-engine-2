from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
from .base_adapter import BaseTTSAdapter
from . import piper_adapter, chatterbox_adapter, parler_adapter, mithi_adapter


@dataclass
class EngineInfo:
    id: str; name: str; state: str; note: str  # state: ready | not_installed | not_integrated


def list_engines(models_dir: Path) -> list[EngineInfo]:
    ok, msg = piper_adapter.PiperAdapter(models_dir).health_check()
    cok, cmsg = chatterbox_adapter.is_installed(models_dir)
    pok, pmsg = parler_adapter.is_installed(models_dir)
    mok, mmsg = mithi_adapter.is_installed(models_dir)
    out = [EngineInfo("piper", "Piper (lightweight; approximated emotion)", "ready" if ok else "not_installed", msg),
           EngineInfo("chatterbox", "Chatterbox Multilingual (real emotion control, Hindi)",
                      "ready" if cok else "not_installed", cmsg),
           EngineInfo("parler", "Indic Parler-TTS (emotion by description, Hindi)", "ready" if pok else "not_installed", pmsg),
           EngineInfo("mithi", "Mithi v1 Flash (light, Hindi, flat emotion)", "ready" if mok else "not_installed", mmsg),
           EngineInfo("xtts", "XTTS-v2 (cloning)", "not_integrated", "Planned. Non-commercial licence.")]
    if os.environ.get("LVS_TEST_MODE") == "1":
        out.append(EngineInfo("test-tone", "Test tone (no speech)", "ready", "test mode"))
    return out


def get_adapter(engine_id: str, models_dir: Path, device: str = "cpu", threads: int = 2,
                low_ram: bool = False) -> BaseTTSAdapter:
    if engine_id == "piper": return piper_adapter.PiperAdapter(models_dir)
    if engine_id == "parler": return parler_adapter.ParlerAdapter(models_dir, device, threads, low_ram=low_ram)
    if engine_id == "mithi": return mithi_adapter.MithiAdapter(models_dir, device, threads)
    if engine_id == "chatterbox": return chatterbox_adapter.ChatterboxAdapter(models_dir, device, threads)
    if engine_id == "test-tone" and os.environ.get("LVS_TEST_MODE") == "1":
        from .test_adapter import ToneAdapter; return ToneAdapter()
    raise ValueError(f"Engine '{engine_id}' is not integrated.")
