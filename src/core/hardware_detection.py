"""Hardware detection. Never invents values: unknown -> None."""
from __future__ import annotations
import shutil, subprocess
from dataclasses import dataclass
from pathlib import Path

try:
    import psutil
except ImportError:  # handled gracefully
    psutil = None


@dataclass
class GpuInfo:
    name: str
    vram_total_mb: int | None = None
    vram_used_mb: int | None = None
    util_percent: float | None = None
    cuda: bool = False


@dataclass
class HardwareInfo:
    ram_total_mb: int | None
    ram_available_mb: int | None
    cpu_cores: int | None
    cpu_threads: int | None
    cpu_percent: float | None
    disk_free_mb: int | None
    gpu: GpuInfo | None
    temperature_c: float | None = None  # None = no trustworthy sensor


def _nvidia_smi() -> GpuInfo | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total,memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True).stdout.strip().splitlines()[0]
        name, total, used, util = [x.strip() for x in out.split(",")]
        return GpuInfo(name, int(total), int(used), float(util), cuda=True)
    except Exception:
        return None


def _cpu_temp() -> float | None:
    if psutil is None or not hasattr(psutil, "sensors_temperatures"):
        return None  # not available on Windows via psutil; we do not guess
    try:
        temps = psutil.sensors_temperatures() or {}
        vals = [t.current for lst in temps.values() for t in lst if t.current]
        return max(vals) if vals else None
    except Exception:
        return None


def detect(path: str | Path = ".") -> HardwareInfo:
    if psutil is None:
        return HardwareInfo(None, None, None, None, None, None, _nvidia_smi())
    vm = psutil.virtual_memory()
    try:
        free = shutil.disk_usage(str(path)).free // (1024 * 1024)
    except OSError:
        free = None
    return HardwareInfo(
        ram_total_mb=vm.total // (1024 * 1024),
        ram_available_mb=vm.available // (1024 * 1024),
        cpu_cores=psutil.cpu_count(logical=False),
        cpu_threads=psutil.cpu_count(logical=True),
        cpu_percent=psutil.cpu_percent(interval=0.2),
        disk_free_mb=free,
        gpu=_nvidia_smi(),
        temperature_c=_cpu_temp(),
    )


def suggest_ram_profile(total_mb: int | None) -> str:
    if not total_mb:
        return "8"
    gb = total_mb / 1024
    for p in (32, 24, 16, 12, 8, 6, 4):
        if gb >= p * 0.9:  # reported total is slightly below nominal
            return str(p)
    return "4"
