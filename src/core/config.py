"""App configuration: JSON-backed, atomic writes, safe defaults."""
from __future__ import annotations
import json, os, sys, tempfile
from dataclasses import dataclass, asdict, field
from pathlib import Path

# Frozen (PyInstaller) build: app folder = folder of the .exe, not the bundled source path.
ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]


def default_data_dir() -> Path:
    # Portable mode: if a "portable.flag" file sits next to app, keep data there.
    if (ROOT / "portable.flag").exists():
        return ROOT
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "LocalVoiceStudio"


@dataclass
class AppConfig:
    ram_profile: str = "8"            # "4","6","8","12","16","24","32","custom"
    power_mode: str = "balanced"      # ultra_safe | cool_quiet | balanced | performance | custom
    low_ram_mode: str = "auto"        # engines with a low-memory mode (Indic Parler): auto | on | off
    language: str = "hi"
    default_engine: str = ""          # empty until user picks / installs one
    model_dir: str = ""               # empty -> <data_dir>/models
    monitoring_enabled: bool = True
    monitoring_interval_s: float = 2.0
    custom: dict = field(default_factory=lambda: {
        "memory_budget_mb": 2048, "threads": 2, "prefer_gpu": False,
        "gpu_budget_mb": 0, "chunk_chars": 200, "max_jobs": 1, "low_power": True})

    @property
    def models_path(self) -> Path:
        return Path(self.model_dir) if self.model_dir else default_data_dir() / "models"


def config_path(data_dir: Path | None = None) -> Path:
    return (data_dir or default_data_dir()) / "config.json"


def load_config(data_dir: Path | None = None) -> AppConfig:
    p = config_path(data_dir)
    cfg = AppConfig()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        for k, v in raw.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass  # missing/corrupt config -> defaults
    return cfg


def save_config(cfg: AppConfig, data_dir: Path | None = None) -> Path:
    p = config_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(asdict(cfg), f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)  # atomic
    return p
