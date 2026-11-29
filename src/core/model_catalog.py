"""What can be installed from the Model Manager. Everything is explicit, with source + licence.
Nothing here downloads by itself; installs run only after the user confirms."""
from __future__ import annotations
import json, shutil, subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from .downloader import download, safe_extract_zip, DownloadError
from ..engines import parler_adapter, mithi_adapter

HOSTS = ("github.com", "huggingface.co")  # only these sources are allowed
_HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN"
_VOICE_LICENCE = ("Weights MIT; dataset reported as CC BY-NC-SA 4.0 -> treat output as NON-COMMERCIAL "
                  "unless you verify otherwise.")


@dataclass(frozen=True)
class FileSpec:
    url: str
    rel_path: str   # relative to the models folder


@dataclass(frozen=True)
class CatalogItem:
    id: str; name: str; kind: str; files: tuple; size_label: str; licence: str; note: str = ""
    extract_zip: bool = False
    check_path: str = ""   # engine: file that must exist after install


def _voice(v: str, desc: str) -> CatalogItem:
    n = f"hi_IN-{v}-medium"
    return CatalogItem(f"piper-voice-{v}", f"Hindi voice: {v} ({desc})", "voice",
                       (FileSpec(f"{_HF}/{v}/medium/{n}.onnx", f"piper/voices/{n}.onnx"),
                        FileSpec(f"{_HF}/{v}/medium/{n}.onnx.json", f"piper/voices/{n}.onnx.json")),
                       "≈ 60 MB", _VOICE_LICENCE, "Piper voice, works offline after download.")


CATALOG: list[CatalogItem] = [
    CatalogItem("piper-engine", "Piper engine (Windows)", "engine",
                (FileSpec("https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip",
                          "_downloads/piper_windows_amd64.zip"),),
                "≈ 20-25 MB", "MIT", "Official Piper release 2023.11.14-2. If the download says 'not found', "
                "the asset name changed: use the manual steps in the README.",
                extract_zip=True, check_path="piper/piper.exe"),
    _voice("pratham", "male"), _voice("priyamvada", "female"), _voice("rohan", "male"),
    CatalogItem("piper-voice-en-ljspeech", "English voice: ljspeech (female, US)", "voice",
                (FileSpec("https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx",
                          "piper/voices/en_US-ljspeech-medium.onnx"),
                 FileSpec("https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx.json",
                          "piper/voices/en_US-ljspeech-medium.onnx.json")),
                "≈ 60 MB", "Listed as public domain (LJ Speech) by a third-party voice index; check the voice's MODEL_CARD.",
                "Used for English words inside Hindi text (mixed mode)."),
]

CATALOG.append(CatalogItem(
    "parler-indic", "Indic Parler-TTS (emotion by description, Hindi)", "manual", (), "several GB (check on Hugging Face)",
    "Apache-2.0 (per model card)",
    "One-click install from the app (asks first): separate Python environment (needs Python 3.11), Git optional. "
    "Manual fallback: installer\\setup_parler.ps1. "
    "Slow on CPU, roughly 4-5 GB RAM. If the model is gated, accept its conditions on Hugging Face first."))

CATALOG.append(CatalogItem(
    "mithi-flash", "Mithi v1 Flash (light, Hindi, 2 voices)", "manual", (), "≈ 200 MB model (+ ~1-2 GB packages, estimate)",
    "Apache-2.0 (per model card)",
    "One-click install from the app (asks first): separate Python environment (needs Python 3.11). Small and CPU-friendly "
    "(about 3 s per sentence on a fast 4-thread CPU per the model card; slower on older CPUs). Flat emotion (model card)."))

_MANUAL = {"parler-indic": (parler_adapter, "parler"), "mithi-flash": (mithi_adapter, "mithi")}


def get_item(item_id: str) -> CatalogItem:
    for i in CATALOG:
        if i.id == item_id: return i
    raise KeyError(item_id)


def validate_catalog() -> None:
    for it in CATALOG:
        for f in it.files:
            u = urlparse(f.url)
            assert u.scheme == "https" and u.hostname in HOSTS, f"bad source {f.url}"
            assert ".." not in Path(f.rel_path).parts and not Path(f.rel_path).is_absolute()


def is_installed(item: CatalogItem, models_dir: Path) -> bool:
    models_dir = Path(models_dir)
    if item.kind == "manual": return _MANUAL[item.id][0].is_installed(models_dir)[0]
    if item.kind == "engine":
        return (models_dir / item.check_path).exists()
    return all((models_dir / f.rel_path).exists() and (models_dir / f.rel_path).stat().st_size > 0 for f in item.files)


def delete_item(item: CatalogItem, models_dir: Path) -> None:
    models_dir = Path(models_dir)
    if item.kind == "manual":
        d = models_dir / _MANUAL[item.id][1]
        if d.exists() and d.resolve().parent == models_dir.resolve(): shutil.rmtree(d)
        return
    if item.kind == "engine":  # remove the engine but KEEP downloaded voices
        d = models_dir / "piper"
        if d.exists():
            for c in d.iterdir():
                if c.name == "voices": continue
                shutil.rmtree(c) if c.is_dir() else c.unlink()
        return
    for f in item.files: (models_dir / f.rel_path).unlink(missing_ok=True)


def verify_item(item: CatalogItem, models_dir: Path) -> tuple[bool, str]:
    models_dir = Path(models_dir)
    if not is_installed(item, models_dir): return False, "Not installed."
    if item.kind == "manual": return _MANUAL[item.id][0].is_installed(models_dir)
    if item.kind == "voice":
        onnx, js = (models_dir / f.rel_path for f in item.files)
        if onnx.stat().st_size < 1_000_000: return False, "Voice file is too small (incomplete download?)."
        try:
            sr = json.loads(js.read_text(encoding="utf-8"))["audio"]["sample_rate"]
        except Exception: return False, "Voice config (.json) is unreadable."
        return True, f"OK (size {onnx.stat().st_size // 1_000_000} MB, {sr} Hz). Hash check not available."
    exe = models_dir / item.check_path
    try:
        r = subprocess.run([str(exe), "--help"], capture_output=True, text=True, timeout=15)
        out = (r.stdout or "") + (r.stderr or "")
        return (r.returncode == 0 or "model" in out.lower()), "Piper runs." if out else "No output from Piper."
    except Exception as e:
        return False, f"Cannot run Piper: {e}"


def install_item(item: CatalogItem, models_dir: Path, progress=None, cancel=None, **dl_kw) -> None:
    if item.kind == "manual": raise DownloadError("This item is installed with the setup script (see its note).")
    models_dir = Path(models_dir); models_dir.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(models_dir).free
    if free < 500 * 1024 * 1024: raise DownloadError("Less than 500 MB free disk space.")
    for f in item.files:
        dest = models_dir / f.rel_path
        download(f.url, dest, progress=progress, cancel=cancel, **dl_kw)
        if item.extract_zip:
            safe_extract_zip(dest, models_dir); dest.unlink(missing_ok=True)
    if item.kind == "engine" and not (models_dir / item.check_path).exists():
        raise DownloadError(f"Install finished but {item.check_path} was not found in the archive.")
