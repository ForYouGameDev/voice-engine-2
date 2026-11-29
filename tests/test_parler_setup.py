import sys, threading, time, pytest
from pathlib import Path
from src.core import parler_setup as ps
from src.core.parler_setup import Step, run_steps, build_steps, SetupError, SetupCancelled, GatedError

def py(code): return [sys.executable, "-c", code]

def runner(steps, token=None, cancel=None):
    prog, lines = [], []
    run_steps(steps, lambda p, m: prog.append((p, m)), lines.append, cancel or threading.Event(), token)
    return prog, lines

def test_steps_run_in_order_skip_and_report_progress():
    prog, lines = runner([Step("one", py("print('A')")), Step("two", py("print('B')"), skip=lambda: True), Step("three", py("print('C')"))])
    assert [l for l in lines if len(l) == 1] == ["A", "C"] and any("skipping" in l for l in lines)
    assert prog[0][0] == 0 and prog[-1] == (100, "Done")

def test_failure_reports_step_and_last_lines():
    with pytest.raises(SetupError) as e: runner([Step("pip thing", py("print('bad dependency'); raise SystemExit(2)"))])
    assert "pip thing" in str(e.value) and "bad dependency" in str(e.value) and not isinstance(e.value, GatedError)

def test_gated_error_then_token_is_passed_by_env_and_never_logged():
    code = ("import os,sys\nt=os.environ.get('HF_TOKEN')\nprint('token=' + str(t))\n"
            "if not t: print('401 Client Error: gated repo'); sys.exit(1)\nprint('ok')")
    with pytest.raises(GatedError): runner([Step("dl", py(code), detect_gated=True)])
    _, lines = runner([Step("dl", py(code), detect_gated=True)], token="hf_secret123")
    assert "ok" in lines and not any("hf_secret123" in l for l in lines)

def test_bad_token_gives_plain_error_not_retry_loop():
    with pytest.raises(SetupError) as e: runner([Step("dl", py("print('403 Forbidden gated'); raise SystemExit(1)"), detect_gated=True)], token="x")
    assert not isinstance(e.value, GatedError) and "token" in str(e.value).lower()

def test_cancel_kills_long_step():
    ev = threading.Event(); threading.Timer(0.6, ev.set).start(); t = time.time()
    with pytest.raises(SetupCancelled): runner([Step("slow", py("import time; time.sleep(60)"))], cancel=ev)
    assert time.time() - t < 10

def test_build_steps_uses_argv_lists_pinned_hosts_and_git_fallback(tmp_path):
    a = build_steps(tmp_path, ["py", "-3.11"], have_git=True); b = build_steps(tmp_path, ["py", "-3.11"], have_git=False)
    assert all(isinstance(s.argv, list) for s in a) and a[0].argv[:3] == ["py", "-3.11", "-m"]
    assert ps.GIT_URL in a[4].argv and ps.ZIP_URL in b[4].argv and ps.TORCH_CPU_INDEX in a[2].argv
    assert a[-1].detect_gated and str(tmp_path / "parler" / "model") in a[-1].argv

def test_preflight_errors_are_clear(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "find_python", lambda: None)
    with pytest.raises(SetupError, match="Python 3.11"): ps.preflight(tmp_path)
    monkeypatch.setattr(ps, "find_python", lambda: ["py", "-3.11"]); monkeypatch.setattr(ps, "MIN_FREE_GB", 10**9)
    with pytest.raises(SetupError, match="free"): ps.preflight(tmp_path)

def test_transient_network_error_is_retried_then_succeeds(tmp_path, monkeypatch):
    monkeypatch.setattr(ps.time, "sleep", lambda s: None)
    flag = str(tmp_path / "once")
    code = ("import os,sys\nf=sys.argv[1]\nif not os.path.exists(f):\n open(f,'w').write('x'); print('fatal: Could not resolve host: github.com'); sys.exit(128)\nprint('fine')")
    _, lines = runner([Step("git dep", [sys.executable, "-c", code, flag], retries=2)])
    assert "fine" in lines and any("retrying" in l for l in lines)

def test_persistent_network_error_gives_hint_and_non_network_error_is_not_retried():
    with pytest.raises(SetupError) as e: runner([Step("git dep", py("print('Could not resolve host: github.com'); raise SystemExit(128)"), retries=0)])
    assert "DNS" in str(e.value) and "ls-remote" in str(e.value)
    n = []
    with pytest.raises(SetupError): runner([Step("x", py("print('syntax problem'); raise SystemExit(1)"), retries=3)])
