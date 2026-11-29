"""One-click Mithi v1 Flash setup (separate venv, CPU PyTorch, model from Hugging Face, its requirements, spaCy model).
Same runner as the Parler setup (progress, log, cancel, network retries). Real pip/Hugging Face steps NOT run in the dev
sandbox. The model's requirements.txt is installed after PyTorch-CPU; if it pins a different torch the log will show it."""
from __future__ import annotations
import threading
from pathlib import Path
from ..engines.mithi_adapter import paths, is_installed, MODEL_ID
from .parler_setup import Step, run_steps, preflight, SetupError, TORCH_CPU_INDEX

MIN_FREE_GB = 3   # rough estimate (PyTorch + packages + ~200 MB model); not measured

DOWNLOAD_CODE = ("import sys\nfrom huggingface_hub import snapshot_download as d\n"
                 f"d('{MODEL_ID}', local_dir=sys.argv[1])\nprint('MODEL_DOWNLOAD_OK')\n")
IMPORT_CHECK = "import sys\nsys.path.insert(0, sys.argv[1])\nimport mithi_tts\nprint('MITHI_IMPORT_OK')\n"


def build_steps(models_dir: Path, py_cmd: list) -> list[Step]:
    root, vpy, model, _ = paths(models_dir)
    vpy = str(vpy); pip = [vpy, "-m", "pip", "install"]
    return [
        Step("Creating separate Python environment", list(py_cmd) + ["-m", "venv", str(root / "venv")], skip=lambda: Path(vpy).exists()),
        Step("Updating pip", pip + ["--upgrade", "pip"]),
        Step("Installing PyTorch (CPU build)", pip + ["torch", "--index-url", TORCH_CPU_INDEX], retries=2),
        Step("Installing helper packages", pip + ["soundfile", "numpy", "huggingface_hub"], retries=2),
        Step("Downloading the Mithi model (~200 MB)", [vpy, "-c", DOWNLOAD_CODE, str(model)], retries=2),
        Step("Installing Mithi requirements", pip + ["-r", str(model / "requirements.txt")], retries=2),
        Step("Downloading the spaCy English model", [vpy, "-m", "spacy", "download", "en_core_web_sm"], retries=2),
        Step("Checking that Mithi can be imported", [vpy, "-c", IMPORT_CHECK, str(model)]),
    ]


def setup_mithi(models_dir: Path, progress, log, cancel: threading.Event, token=None):
    from .parler_setup import find_python  # noqa (kept here so tests can monkeypatch parler_setup.find_python)
    py, _ = preflight(models_dir, MIN_FREE_GB)
    paths(models_dir)[0].mkdir(parents=True, exist_ok=True)
    marker = paths(models_dir)[3]; marker.unlink(missing_ok=True)
    run_steps(build_steps(models_dir, py), progress, log, cancel)
    marker.write_text("ok", encoding="utf-8")
    ok, msg = is_installed(models_dir)
    if not ok: raise SetupError("Setup finished but verification failed: " + msg)
