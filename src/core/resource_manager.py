"""Turns (RAM profile + power mode + live hardware) into concrete limits.
The profile is the user's TOTAL RAM; real available memory always wins."""
from __future__ import annotations
from dataclasses import dataclass
from .hardware_detection import HardwareInfo

PROFILES = {
    #  gb: (ram fraction for AI, chunk chars, max jobs, quality tier, gpu allowed)
    "4":  (0.30, 120, 1, "tiny",   False),
    "6":  (0.35, 150, 1, "small",  False),
    "8":  (0.40, 200, 1, "small",  True),
    "12": (0.45, 280, 1, "medium", True),
    "16": (0.50, 350, 2, "large",  True),
    "24": (0.50, 450, 2, "large",  True),
    "32": (0.50, 550, 2, "large",  True),
}
POWER = {  # thread fraction, forces CPU?, chunk multiplier, job cap
    "ultra_safe": (0.25, True, 0.6, 1),
    "cool_quiet": (0.33, True, 0.75, 1),
    "balanced":   (0.50, False, 1.0, 2),
    "performance": (0.75, False, 1.25, 2),
}
MIN_FREE_MB = 1024  # always leave this for the OS


@dataclass
class ResourcePlan:
    memory_budget_mb: int
    threads: int
    use_gpu: bool
    gpu_budget_mb: int
    chunk_chars: int
    max_jobs: int
    quality_tier: str
    warnings: list[str]


def build_plan(profile: str, power_mode: str, hw: HardwareInfo,
               custom: dict | None = None) -> ResourcePlan:
    warnings: list[str] = []
    threads_total = hw.cpu_threads or 2

    if profile == "custom":
        c = custom or {}
        budget = int(c.get("memory_budget_mb", 2048))
        threads = max(1, int(c.get("threads", 2)))
        gpu_ok = bool(c.get("prefer_gpu", False))
        chunk = int(c.get("chunk_chars", 200))
        jobs = max(1, int(c.get("max_jobs", 1)))
        tier = "small"
        gpu_budget = int(c.get("gpu_budget_mb", 0))
    else:
        frac, chunk, jobs, tier, gpu_ok = PROFILES.get(profile, PROFILES["8"])
        total_mb = int(profile) * 1024
        budget = int(total_mb * frac)
        tf, force_cpu, cm, jcap = POWER.get(power_mode, POWER["balanced"])
        threads = max(1, int(threads_total * tf))
        chunk = int(chunk * cm)
        jobs = min(jobs, jcap)
        if force_cpu:
            gpu_ok = False
        gpu_budget = 0

    # Real-world clamp: never trust the profile blindly.
    if hw.ram_available_mb is not None:
        safe = max(0, hw.ram_available_mb - MIN_FREE_MB)
        if budget > safe * 0.7:
            budget = int(safe * 0.7)
            warnings.append(f"Low available RAM; AI budget reduced to {budget} MB.")
            jobs = 1
        if hw.ram_available_mb < MIN_FREE_MB + 512:
            warnings.append("Very little free RAM. Close other apps before generating.")
            jobs = 1
    if profile != "custom" and hw.ram_total_mb and int(profile) * 1024 > hw.ram_total_mb * 1.25:
        warnings.append(f"Selected {profile} GB profile exceeds detected RAM "
                        f"({hw.ram_total_mb // 1024} GB).")

    use_gpu = False
    if gpu_ok and hw.gpu and hw.gpu.cuda and hw.gpu.vram_total_mb:
        free_vram = hw.gpu.vram_total_mb - (hw.gpu.vram_used_mb or 0)
        if free_vram >= 3000:
            use_gpu = True
            gpu_budget = gpu_budget or int(free_vram * 0.7)
        else:
            warnings.append("GPU has too little free VRAM; using CPU.")
    if hw.cpu_percent is not None and hw.cpu_percent > 85:
        threads = max(1, threads // 2)
        warnings.append("CPU already busy; threads reduced.")
    if hw.temperature_c is not None and hw.temperature_c > 85:
        threads = 1
        warnings.append(f"High temperature ({hw.temperature_c:.0f} °C); throttling.")

    return ResourcePlan(budget, threads, use_gpu, gpu_budget, max(60, chunk),
                        jobs, tier, warnings)


def pick_low_ram(mode: str, need_full_mb: int, need_low_mb: int, budget_mb: int) -> tuple[bool, str]:
    """Decide whether an engine with a low-memory mode should use it. Returns (use_low_ram, note for the user).
    auto: only when the normal mode would not fit the current memory budget but the low-RAM mode would.
    The note is honest: low-RAM mode (bf16 weights) trades some accuracy/speed risk for memory; not measured."""
    if mode == "on":
        return True, "Low-RAM mode is on (bf16 weights): uses about half the memory; speed/quality effect not measured."
    if mode == "off":
        return False, ""
    if need_full_mb > budget_mb and need_low_mb <= budget_mb:
        return True, (f"Low-RAM mode was enabled automatically: normal mode needs about {need_full_mb} MB but your "
                      f"budget is {budget_mb} MB. Listen to the result; if quality drops, close other apps / use a larger profile.")
    return False, ""
