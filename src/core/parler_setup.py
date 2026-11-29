"""One-click Indic Parler-TTS setup, run from inside the app AFTER the user confirms.

Does exactly what installer/setup_parler.ps1 does, but with progress, a live log, Cancel, and a token prompt
when the model is gated. Nothing is stored except files under <models>/parler/. The Hugging Face token (if the
user supplies one) is passed to the child process through its environment only; it is never written to disk or
to the log.
HONEST STATUS: the step runner is tested with fake commands. The real pip/Hugging Face steps were NOT run in the
dev sandbox (no network, no torch), so the first real run on a PC is the real test."""
from __future__ import annotations
import os, queue, re, shutil, subprocess, threading, time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..engines.parler_adapter import paths, is_installed

MODEL_ID = "ai4bharat/indic-parler-tts"
TOK_ID = "google/flan-t5-large"
GIT_URL = "git+https://github.com/huggingface/parler-tts.git"
ZIP_URL = "https://github.com/huggingface/parler-tts/archive/refs/heads/main.zip"   # used when Git is not installed
TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"
MIN_FREE_GB = 8   # rough estimate (model several GB + PyTorch + pip cache); not measured

_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_GATED = re.compile(r"\b401\b|\b403\b|gated|restricted|must be authenticated|access to model", re.I)

DOWNLOAD_CODE = (
    "import sys\n"
    "from huggingface_hub import snapshot_download as d\n"
    f"d('{MODEL_ID}', local_dir=sys.argv[1])\n"
    f"d('{TOK_ID}', local_dir=sys.argv[2], allow_patterns=['*.json', 'spiece.model', '*.model'])\n"
    "print('MODEL_DOWNLOAD_OK')\n")


_NET = re.compile(r"could not resolve host|failed to connect|connection (reset|aborted|timed out)|timed out|temporary failure in name resolution|"
                  r"remote end hung up|ssl|read timed out|network is unreachable", re.I)
NET_HINT = ("\n\nThis looks like an internet/DNS problem reaching github.com or the download server (not a bug in the app). Try: "
            "check the connection, turn a VPN on/off, or set DNS to 1.1.1.1 / 8.8.8.8, then press Install again (finished steps are skipped). "
            "To test, run in Command Prompt:  git ls-remote https://github.com/descriptinc/audiotools")


class SetupError(Exception): pass
class SetupCancelled(Exception): pass
class GatedError(SetupError): pass   # model needs a Hugging Face login/token: the UI can ask for one and retry


@dataclass
class Step:
    name: str
    argv: list
    detect_gated: bool = False
    skip: Optional[Callable[[], bool]] = None
    retries: int = 0          # extra attempts on transient network errors only


def find_python() -> Optional[list]:
    """System Python (NOT the app's own, which may be a frozen .exe) used only to create the separate venv."""
    names = ([["py", "-3.11"], ["py", "-3.12"], ["py", "-3.10"]] if os.name == "nt"
             else [["python3.11"], ["python3.12"], ["python3.10"]])
    for cmd in names:
        if shutil.which(cmd[0]) is None: continue
        try:
            r = subprocess.run(cmd + ["-c", "import sys; print(sys.version_info[0])"], capture_output=True, text=True,
                               timeout=30, creationflags=_NOWIN)
            if r.returncode == 0: return cmd
        except Exception: pass
    return None


def build_steps(models_dir: Path, py_cmd: list, have_git: bool) -> list[Step]:
    root, vpy, model, tok = paths(models_dir)
    vpy = str(vpy); pip = [vpy, "-m", "pip", "install"]
    return [
        Step("Creating separate Python environment", list(py_cmd) + ["-m", "venv", str(root / "venv")], skip=lambda: Path(vpy).exists()),
        Step("Updating pip", pip + ["--upgrade", "pip"]),
        Step("Installing PyTorch (CPU build)", pip + ["torch", "--index-url", TORCH_CPU_INDEX], retries=2),
        Step("Installing audio/model helper packages", pip + ["soundfile", "numpy", "huggingface_hub"], retries=2),
        Step("Installing parler-tts from GitHub", pip + [GIT_URL if have_git else ZIP_URL], retries=3),
        Step("Downloading the model (several GB; resumes if interrupted)", [vpy, "-c", DOWNLOAD_CODE, str(model), str(tok)], detect_gated=True, retries=2),
    ]


def _kill_tree(p: subprocess.Popen):
    try:
        if os.name == "nt": subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=_NOWIN)
        else: p.kill()
    except Exception: pass
    try: p.kill()
    except Exception: pass


def _run_one(step: Step, env: dict, log, cancel: threading.Event, secret: Optional[str]):
    p = subprocess.Popen(step.argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                         encoding="utf-8", errors="replace", env=env, creationflags=_NOWIN)
    q: queue.Queue = queue.Queue()
    def reader():
        for line in p.stdout: q.put(line)
        q.put(None)
    threading.Thread(target=reader, daemon=True).start()
    tail: list[str] = []
    while True:
        if cancel.is_set():
            _kill_tree(p)
            try: p.wait(timeout=5)
            except Exception: pass
            raise SetupCancelled()
        try: line = q.get(timeout=0.2)
        except queue.Empty: continue
        if line is None: break
        line = line.rstrip()
        if not line: continue
        if secret: line = line.replace(secret, "***")
        log(line); tail.append(line); tail[:] = tail[-40:]
    return p.wait(), tail


def run_steps(steps: list[Step], progress, log, cancel: threading.Event, token: Optional[str] = None, extra_env: Optional[dict] = None):
    env = dict(os.environ); env.update({"PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                                        "HF_HUB_DISABLE_TELEMETRY": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"})
    env.update(extra_env or {})
    if token: env["HF_TOKEN"] = token
    n = len(steps)
    for i, s in enumerate(steps):
        if cancel.is_set(): raise SetupCancelled()
        label = f"[{i + 1}/{n}] {s.name}"
        if s.skip and s.skip():
            log(f"{label}: already done, skipping"); continue
        progress(i * 100 // n, label); log(f"== {label}")
        attempt = 0
        while True:
            rc, tail = _run_one(s, env, log, cancel, token)
            if rc == 0: break
            text = "\n".join(tail[-15:])
            if s.detect_gated and _GATED.search(text):
                if token: raise SetupError("The Hugging Face token was rejected or has no access to this model. Open the model page on "
                                           "huggingface.co, accept its conditions with the same account, then retry.\n\n" + text)
                raise GatedError("The model needs a Hugging Face login.\n\n" + text)
            if attempt < s.retries and _NET.search("\n".join(tail)):
                attempt += 1; wait = 5 * attempt; log(f"-- network error, retrying in {wait}s (attempt {attempt + 1}/{s.retries + 1})")
                for _ in range(wait * 5):
                    if cancel.is_set(): raise SetupCancelled()
                    time.sleep(0.2)
                continue
            raise SetupError(f"{s.name} failed (exit code {rc}). Last lines:\n{text}" + (NET_HINT if _NET.search("\n".join(tail)) else ""))
    progress(100, "Done")


def preflight(models_dir: Path, min_free_gb: float | None = None) -> tuple[list, bool]:
    py = find_python()
    if not py:
        raise SetupError("Python 3.11 was not found (the 'py' launcher is needed). Install it from python.org/downloads, "
                         "tick 'py launcher', then try again. (3.10 and 3.12 also work but are less tested.)")
    have_git = shutil.which("git") is not None
    d = Path(models_dir)
    while not d.exists() and d.parent != d: d = d.parent
    free = shutil.disk_usage(d).free / 1e9
    need = MIN_FREE_GB if min_free_gb is None else min_free_gb
    if free < need:
        raise SetupError(f"Only {free:.1f} GB free on the models drive; about {need} GB is recommended (estimate). "
                         "Free some space or use 'Change folder…' to pick another drive.")
    return py, have_git


def setup_parler(models_dir: Path, progress, log, cancel: threading.Event, token: Optional[str] = None):
    py, have_git = preflight(models_dir)
    if not have_git: log("Git not found: installing parler-tts from a GitHub zip instead (works without Git unless a dependency needs it).")
    paths(models_dir)[0].mkdir(parents=True, exist_ok=True)
    run_steps(build_steps(models_dir, py, have_git), progress, log, cancel, token)
    ok, msg = is_installed(models_dir)
    if not ok: raise SetupError("Setup finished but verification failed: " + msg)
