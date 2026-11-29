import sys, pytest
from src.core.resource_manager import pick_low_ram, build_plan
from src.core.hardware_detection import HardwareInfo
from src.core.config import AppConfig
from src.engines import parler_adapter as pa
from src.engines.engine_registry import get_adapter

ECHO = r'''
import sys, json
_p = sys.stdout; sys.stdout = sys.stderr
for line in sys.stdin:
    r = json.loads(line)
    if r["cmd"] == "init": _p.write(json.dumps({"ok": True, "dtype": r["dtype"]}) + "\n"); _p.flush()
    elif r["cmd"] == "quit": break
'''

def test_auto_only_when_full_mode_does_not_fit_but_low_fits():
    assert pick_low_ram("auto", 4500, 2800, 3277)[0] is True       # 8 GB profile: 40% of 8192 MB = 3276 MB
    assert pick_low_ram("auto", 4500, 2800, 5000) == (False, "")   # plenty of room: keep full precision
    use, _ = pick_low_ram("auto", 4500, 2800, 2000); assert use is False   # even low-RAM would not fit: do not pretend
    assert pick_low_ram("on", 4500, 2800, 99999)[0] is True and pick_low_ram("off", 4500, 2800, 100) == (False, "")

def test_8gb_profile_blocks_full_mode_but_allows_low_ram_mode():
    hw = HardwareInfo(8192, 6000, 2, 4, 10.0, 50000, None)
    budget = build_plan("8", "balanced", hw).memory_budget_mb
    assert pa.MEM_FP32_MB > budget >= pa.MEM_LOW_MB                 # this was the silent blocker on 8 GB
    assert pick_low_ram("auto", pa.MEM_FP32_MB, pa.MEM_LOW_MB, budget)[0] is True

def test_adapter_requests_dtype_and_reports_estimate(tmp_path):
    for low, dt, mem in ((False, "float32", pa.MEM_FP32_MB), (True, "bfloat16", pa.MEM_LOW_MB)):
        a = pa.ParlerAdapter(tmp_path, python_exe=sys.executable, worker_source=ECHO, init_timeout=20, low_ram=low)
        a.initialize()
        try: assert a.dtype_used == dt and a.get_memory_estimate() == mem and a.supports_low_ram
        finally: a.unload()

def test_registry_passes_low_ram_and_config_default(tmp_path):
    assert get_adapter("parler", tmp_path, "cpu", 2, low_ram=True).low_ram is True
    assert get_adapter("parler", tmp_path).low_ram is False
    assert AppConfig().low_ram_mode == "auto" and get_adapter("piper", tmp_path).supports_low_ram is False

def test_real_worker_source_still_compiles_and_converts_bf16_output():
    compile(pa.WORKER_SRC, "w", "exec")
    assert ".float().numpy()" in pa.WORKER_SRC      # bf16 tensors cannot go to numpy directly
