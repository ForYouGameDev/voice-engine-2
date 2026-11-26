from src.core.hardware_detection import HardwareInfo, GpuInfo, suggest_ram_profile
from src.core.resource_manager import build_plan


def hw(total=8192, avail=5000, cpu=40.0, gpu=None, temp=None):
    return HardwareInfo(total, avail, 4, 8, cpu, 50000, gpu, temp)


def test_4gb_cpu_only_one_job():
    p = build_plan("4", "balanced", hw(4096, 2500, gpu=GpuInfo("X", 8192, 0, 0, True)))
    assert not p.use_gpu and p.max_jobs == 1 and p.quality_tier == "tiny"


def test_low_available_ram_reduces_budget():
    p = build_plan("16", "balanced", hw(16384, 1800))
    assert p.memory_budget_mb <= 560 and p.warnings and p.max_jobs == 1


def test_cool_quiet_forces_cpu_and_fewer_threads():
    g = GpuInfo("RTX", 8192, 500, 5, True)
    assert build_plan("16", "balanced", hw(16384, 12000, gpu=g)).use_gpu
    q = build_plan("16", "cool_quiet", hw(16384, 12000, gpu=g))
    assert not q.use_gpu and q.threads <= 3


def test_gpu_rejected_when_vram_low():
    p = build_plan("16", "performance", hw(16384, 12000, gpu=GpuInfo("G", 4096, 2500, 0, True)))
    assert not p.use_gpu and any("VRAM" in w for w in p.warnings)


def test_high_temp_throttles_only_with_real_reading():
    assert build_plan("8", "performance", hw(temp=90)).threads == 1
    assert not any("temperature" in w for w in build_plan("8", "balanced", hw(temp=None)).warnings)


def test_custom_profile():
    p = build_plan("custom", "balanced", hw(), {"memory_budget_mb": 1000, "threads": 3, "max_jobs": 1})
    assert p.threads == 3 and p.memory_budget_mb <= 1000


def test_suggest_profile():
    assert suggest_ram_profile(15800) == "16" and suggest_ram_profile(3900) == "4"
    assert suggest_ram_profile(None) == "8"
