from __future__ import annotations
import re, wave
from pathlib import Path
import numpy as np


class ExportError(Exception): pass


def safe_name(name: str) -> str:
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return n or "output"


def export_audio(path: str | Path, audio: np.ndarray, sr: int, *, subtype: str = "PCM_16") -> Path:
    p = Path(path)
    if p.suffix.lower() not in (".wav", ".flac", ".ogg", ".mp3"):
        raise ExportError(f"Unsupported format '{p.suffix}'.")
    try: p.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e: raise ExportError(f"Cannot create folder: {e}")
    a = np.clip(audio, -1.0, 1.0)
    if p.suffix.lower() == ".wav" and subtype == "PCM_16":
        try:
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
                w.writeframes((a * 32767).astype("<i2").tobytes())
            return p
        except OSError as e: raise ExportError(str(e))
    try:
        import soundfile as sf
        sf.write(str(p), a, sr, subtype=subtype if p.suffix.lower() == ".wav" else None)
    except ImportError: raise ExportError("soundfile is required for this format.")
    except Exception as e: raise ExportError(f"Export failed: {e}")
    return p
