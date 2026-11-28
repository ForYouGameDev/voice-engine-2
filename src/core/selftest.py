"""Headless smoke test used by CI on the BUILT .exe:  LocalVoiceStudio.exe --selftest out.txt"""
from __future__ import annotations
import os
from pathlib import Path


def run(out_path: str) -> int:
    lines: list[str] = []; code = 0
    try:
        from .audio_pipeline import generate_audio, GenSettings
        from ..engines.test_adapter import ToneAdapter
        r = generate_audio("नमस्ते दोस्तो। Kya haal hai", ToneAdapter(),
                           GenSettings(text_mode="hinglish_to_hindi"))
        lines.append(f"pipeline ok {r.duration_s:.2f}s")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ..ui.main_window import MainWindow, QSS
        from .config import AppConfig
        app = QApplication([]); app.setStyleSheet(QSS); MainWindow(AppConfig()); lines.append("ui ok")
        lines.append("SELFTEST OK")
    except Exception as e:
        lines.append(f"FAIL {type(e).__name__}: {e}"); code = 1
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    return code
