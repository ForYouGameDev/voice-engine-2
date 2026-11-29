"""UI shell: dark theme, sidebar navigation, live dashboard. Pages not yet
implemented are shown honestly as 'Coming in Phase N'."""
from __future__ import annotations
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                               QListWidget, QStackedWidget, QLabel, QComboBox, QFormLayout)
from ..core import config as cfgmod
from ..core.hardware_detection import detect, suggest_ram_profile
from ..core.resource_manager import build_plan, PROFILES
from .studio_page import StudioPage
from .model_manager_page import ModelManagerPage

QSS = """
* { font-family: 'Segoe UI'; font-size: 13px; color: #111111; }
QMainWindow, QWidget { background: #f4f5f7; }
QListWidget { background: #e6e8ee; border: none; padding: 8px; outline: 0; }
QListWidget::item { padding: 10px 12px; border-radius: 6px; }
QListWidget::item:selected { background: #c9d3ff; color: #000000; }
QPlainTextEdit, QLineEdit { background: #ffffff; color: #000000; border: 1px solid #b8bcc8; border-radius: 6px; padding: 6px; }
QComboBox { background: #ffffff; color: #000000; border: 1px solid #b8bcc8; padding: 4px 8px; border-radius: 6px; }
QComboBox QAbstractItemView { background: #ffffff; color: #000000; selection-background-color: #c9d3ff; selection-color: #000000; }
QPushButton { background: #ffffff; color: #000000; border: 1px solid #9aa0b0; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { background: #e9ecff; }
QPushButton:disabled { color: #888888; background: #ececf0; }
QProgressBar { border: 1px solid #b8bcc8; border-radius: 6px; text-align: center; color: #000000; background: #ffffff; }
QProgressBar::chunk { background: #7c8cff; border-radius: 5px; }
QLabel#h1 { font-size: 20px; font-weight: 600; }
QLabel#warn { color: #8a4b00; }
QMessageBox QLabel { color: #000000; }
"""
PAGES = [("Studio", 2), ("Voice Cloning", 3), ("Voice Library", 6), ("Emotion Lab", 4),
         ("Batch Studio", 6), ("History", 6), ("Model Manager", 2), ("Performance", 7),
         ("Settings", 1)]


class Dashboard(QWidget):
    def __init__(self, cfg):
        super().__init__(); self.setObjectName("page"); self.cfg = cfg
        lay = QVBoxLayout(self)
        t = QLabel("Dashboard"); t.setObjectName("h1"); lay.addWidget(t)
        form = QFormLayout(); lay.addLayout(form)
        self.profile = QComboBox(); self.profile.addItems(list(PROFILES) + ["custom"])
        self.profile.setCurrentText(cfg.ram_profile)
        self.profile.currentTextChanged.connect(self._profile_changed)
        self.mode = QComboBox(); self.mode.addItems(["ultra_safe", "cool_quiet", "balanced", "performance"])
        self.mode.setCurrentText(cfg.power_mode)
        self.mode.currentTextChanged.connect(self._mode_changed)
        self.lowram = QComboBox(); self.lowram.addItems(["auto", "on", "off"])
        self.lowram.setCurrentText(getattr(cfg, "low_ram_mode", "auto")); self.lowram.currentTextChanged.connect(self._lowram_changed)
        self.lowram.setToolTip("Indic Parler-TTS: half-memory (bf16) loading. auto = only when the normal mode does not fit your RAM budget.")
        self.lbl = {k: QLabel("-") for k in ("engine", "ram", "cpu", "gpu", "temp", "plan")}
        form.addRow("RAM profile (GB)", self.profile); form.addRow("Power mode", self.mode)
        form.addRow("Low-RAM mode (Parler)", self.lowram)
        for k, n in (("engine", "Engine"), ("ram", "RAM"), ("cpu", "CPU"), ("gpu", "GPU"),
                     ("temp", "Temperature"), ("plan", "Active limits")):
            form.addRow(n, self.lbl[k])
        self.warn = QLabel(""); self.warn.setObjectName("warn"); self.warn.setWordWrap(True)
        lay.addWidget(self.warn); lay.addStretch()
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh)
        if cfg.monitoring_enabled:
            self.timer.start(int(cfg.monitoring_interval_s * 1000))
        self.refresh()

    def _profile_changed(self, v): self.cfg.ram_profile = v; cfgmod.save_config(self.cfg); self.refresh()
    def _lowram_changed(self, v): self.cfg.low_ram_mode = v; cfgmod.save_config(self.cfg); self.refresh()
    def _mode_changed(self, v): self.cfg.power_mode = v; cfgmod.save_config(self.cfg); self.refresh()

    def refresh(self):
        hw = detect(); p = build_plan(self.cfg.ram_profile, self.cfg.power_mode, hw, self.cfg.custom)
        self.lbl["engine"].setText(self.cfg.default_engine or "None installed: open Model Manager")
        if hw.ram_total_mb:
            self.lbl["ram"].setText(f"{hw.ram_available_mb} MB free of {hw.ram_total_mb} MB "
                                    f"(suggested profile: {suggest_ram_profile(hw.ram_total_mb)} GB)")
        self.lbl["cpu"].setText(f"{hw.cpu_threads} threads, {hw.cpu_percent}% used")
        self.lbl["gpu"].setText(f"{hw.gpu.name}, {hw.gpu.vram_total_mb} MB VRAM" if hw.gpu else "Not detected (CPU mode)")
        self.lbl["temp"].setText(f"{hw.temperature_c:.0f} °C" if hw.temperature_c else "Sensor unavailable (using load as fallback)")
        self.lbl["plan"].setText(f"AI RAM ≤ {p.memory_budget_mb} MB · {p.threads} threads · "
                                 f"chunk {p.chunk_chars} chars · jobs {p.max_jobs} · "
                                 f"{'GPU' if p.use_gpu else 'CPU'} · tier {p.quality_tier}")
        self.warn.setText("\n".join(p.warnings))


class MainWindow(QMainWindow):
    def __init__(self, cfg):
        super().__init__(); self.setWindowTitle("Local Voice Studio AI"); self.resize(1100, 700)
        root = QWidget(); self.setCentralWidget(root); lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.nav = QListWidget(); self.nav.setFixedWidth(190); lay.addWidget(self.nav)
        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        self.nav.addItem("Home"); self.stack.addWidget(Dashboard(cfg))
        for name, phase in PAGES:
            self.nav.addItem(name)
            if name == "Studio":
                self.studio = StudioPage(cfg); self.stack.addWidget(self.studio); continue
            if name == "Model Manager":
                mm = ModelManagerPage(cfg); self.stack.addWidget(mm)
                mm.changed.connect(self.studio.refresh_voices); continue
            w = QWidget(); w.setObjectName("page")
            l = QVBoxLayout(w); l.setAlignment(Qt.AlignCenter)
            l.addWidget(QLabel(f"{name}: not implemented yet (planned Phase {phase})"))
            self.stack.addWidget(w)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex); self.nav.setCurrentRow(0)


def run():
    import sys
    app = QApplication(sys.argv); app.setStyleSheet(QSS)
    w = MainWindow(cfgmod.load_config()); w.show(); sys.exit(app.exec())
