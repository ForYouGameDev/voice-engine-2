"""Mithi v1 Flash (Apache-2.0): a small (~99M params, ~197 MB) Hindi/Indian-language TTS that runs on CPU.
Runs in an ISOLATED worker process like Indic Parler (its own venv: <models>/mithi/venv, model in <models>/mithi/model).
Voices: Satvik (male), Charvi (female). No emotion control: the model card says intonation/emotion are flatter than
human speech, so emotion is only approximated by the app (volume/pauses). No speed or seed control.
HONEST STATUS: protocol/adapter tested with a fake worker; the real model was NOT run in the dev sandbox, and the
`mithi_tts` API calls follow the model card (Mithi(".", device=...), synthesize(text, lang=, voice=), save(audio, path))."""
from __future__ import annotations
from pathlib import Path
from .base_adapter import Capabilities, EngineError, EngineNotInstalled
from .parler_adapter import ParlerAdapter
from .piper_adapter import read_wav

MODEL_ID = "Oomni/mithi-v1-flash"
VOICES = {"Satvik": "male", "Charvi": "female"}
MEM_MB = 1500   # rough guess (small weights + PyTorch + spaCy + text encoder); NOT measured


def paths(models_dir: Path):
    root = Path(models_dir) / "mithi"
    return root, root / "venv" / "Scripts" / "python.exe", root / "model", root / ".setup_complete"


def is_installed(models_dir: Path) -> tuple[bool, str]:
    root, py, model, marker = paths(models_dir)
    if not py.exists(): return False, "Separate environment missing (install Mithi from Model Manager)"
    if not (model / "config.json").exists(): return False, "Model files missing in models/mithi/model"
    if not marker.exists(): return False, "Setup did not finish (press Install in Model Manager again)"
    return True, "ok"


WORKER_SRC = r'''
import os, sys, json
_proto = sys.stdout; sys.stdout = sys.stderr          # library prints must not corrupt the protocol
def send(o): _proto.write(json.dumps(o, ensure_ascii=False) + "\n"); _proto.flush()
S = {}
for line in sys.stdin:
    try:
        r = json.loads(line); c = r["cmd"]
        if c == "init":
            import torch
            torch.set_num_threads(int(r["threads"]))
            os.chdir(r["model_dir"]); sys.path.insert(0, r["model_dir"])
            from mithi_tts import Mithi
            S["tts"] = Mithi(".", device=r["device"]); send({"ok": True})
        elif c == "gen":
            import soundfile as sf
            tmp = r["out"] + ".src.wav"
            S["tts"].save(S["tts"].synthesize(r["prompt"], lang=r["lang"], voice=r["voice"]), tmp)
            d, sr = sf.read(tmp, dtype="float32")                      # normalise to 16-bit WAV for the app
            sf.write(r["out"], d, sr, subtype="PCM_16"); os.remove(tmp)
            send({"ok": True, "sr": int(sr)})
        elif c == "quit":
            break
    except Exception as e:
        send({"ok": False, "error": f"{type(e).__name__}: {e}"})
'''


class MithiAdapter(ParlerAdapter):
    id = "mithi"; name = "Mithi v1 Flash (light, Hindi)"
    supports_low_ram = False

    def initialize(self, voice: str | None = None) -> None:
        py = self.python_exe
        if self.worker_source is None:
            ok, msg = is_installed(self.models_dir)
            if not ok: raise EngineNotInstalled(msg)
            py = str(paths(self.models_dir)[1])
        _, _, model, _ = paths(self.models_dir)
        self.speaker = voice if voice in VOICES else "Charvi"
        r = self._start_worker(py, self.worker_source or WORKER_SRC,
                               {"cmd": "init", "model_dir": str(model), "device": self.device, "threads": self.threads})
        if not r.get("ok"): self.unload(); raise EngineError(f"Mithi failed to load: {r.get('error')}")

    def generate(self, text, *, speed=1.0, seed=None, language="hi", style=None):
        import tempfile, time
        self.validate_input(text, language); self.reset_cancel()
        out = str((self._tmp or Path(tempfile.gettempdir())) / f"o_{time.time_ns()}.wav")
        try:
            r = self._rpc({"cmd": "gen", "prompt": text, "lang": "en" if language == "en" else "hi",
                           "voice": self.speaker.lower(), "out": out}, self.gen_timeout)
            if not r.get("ok"): raise EngineError(f"Mithi: {r.get('error')}")
            return read_wav(out)
        finally:
            Path(out).unlink(missing_ok=True); Path(out + ".src.wav").unlink(missing_ok=True)

    def get_capabilities(self):
        return Capabilities(cloning=False, emotion=False, emotion_params=False, prosody=False, speed=False, seed=False,
                            languages=["hi", "en"])
    def get_memory_estimate(self): return MEM_MB
    def health_check(self): return is_installed(self.models_dir)
