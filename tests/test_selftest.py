import importlib.util
from src.core.selftest import run

def test_selftest_writes_report(tmp_path):
    out = tmp_path / "s.txt"; code = run(str(out)); txt = out.read_text(encoding="utf-8")
    assert "pipeline ok" in txt            # pure-python part must always pass
    if importlib.util.find_spec("PySide6"): # full check where Qt exists (CI)
        assert code == 0 and "SELFTEST OK" in txt
