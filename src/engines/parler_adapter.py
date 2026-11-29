"""Indic Parler-TTS (AI4Bharat + Hugging Face, Apache-2.0) via an ISOLATED worker process.
Why isolated: the parler-tts library is installed from GitHub with its own pinned dependencies and can
conflict with the app / other engines. The worker keeps the model loaded between sentences.
Emotion works through a text DESCRIPTION (e.g. "sad ... highly expressive ... slow pace").
HONEST STATUS: protocol/adapter tested with a fake worker; the real model was NOT run in the dev sandbox.
Hindi emotion is 'not extensively tested' according to the model card."""
from __future__ import annotations
import json, os, queue, subprocess, tempfile, threading, time
from pathlib import Path
import numpy as np
from .base_adapter import BaseTTSAdapter, Capabilities, EngineError, EngineNotInstalled, Cancelled
from .piper_adapter import read_wav

SPEAKERS = {"Divya": "female, recommended", "Rohit": "male, recommended", "Aman": "male", "Rani": "female"}  # Hindi, per model card

EMO = {"neutral": "neutral", "happy": "happy", "sad": "sad", "angry": "angry", "fearful": "fearful",
       "horror": "fearful and tense", "whisper": "soft, quiet and intimate", "excited": "happy, surprised and energetic",
       "calm": "calm and gentle", "serious": "serious, news-like", "cinematic": "dramatic narration",
       "emotional": "sad and emotional", "dramatic": "intense, dramatic narration", "storytelling": "warm storytelling narration",
       "motivational": "energetic and encouraging", "custom": "neutral"}


def build_description(speaker: str, style: dict, speed: float = 1.0) -> str:
    emo = EMO.get(style.get("emotion", "neutral"), "neutral"); lvl = style.get("level", 60)
    expr = "slightly expressive" if lvl < 30 else "expressive" if lvl < 70 else "highly expressive and animated"
    pace = "slow pace" if speed < 0.92 else "fast pace" if speed > 1.08 else "moderate pace"
    return (f"{speaker} speaks in a {emo} tone with {expr} delivery at a {pace} and moderate pitch. "
            "The recording is very clear audio, very close up, with no background noise.")


MEM_FP32_MB = 4500   # rough (~0.94B params in fp32 = 3.75 GB weights + runtime). Estimate, not measured.
MEM_LOW_MB = 2800    # rough (bf16 weights ~1.9 GB + runtime). Estimate, not measured.


def paths(models_dir: Path):
    root = Path(models_dir) / "parler"
    return root, root / "venv" / "Scripts" / "python.exe", root / "model", root / "desc-tokenizer"


def is_installed(models_dir: Path) -> tuple[bool, str]:
    root, py, model, tok = paths(models_dir)
    if not py.exists(): return False, "Separate environment missing (run setup_parler.ps1)"
    if not (model / "config.json").exists(): return False, "Model files missing in models/parler/model"
    if not tok.exists() or not any(tok.iterdir()): return False, "Description tokenizer missing (models/parler/desc-tokenizer)"
    return True, "ok"


WORKER_SRC = r'''
import os, sys, json
os.environ["HF_HUB_OFFLINE"] = "1"; os.environ["TRANSFORMERS_OFFLINE"] = "1"
_proto = sys.stdout; sys.stdout = sys.stderr          # library prints must not corrupt the protocol
def send(o): _proto.write(json.dumps(o, ensure_ascii=False) + "\n"); _proto.flush()
S = {}
for line in sys.stdin:
    try:
        r = json.loads(line); c = r["cmd"]
        if c == "init":
            import torch, soundfile
            from parler_tts import ParlerTTSForConditionalGeneration
            from transformers import AutoTokenizer
            torch.set_num_threads(int(r["threads"]))
            dt = getattr(torch, r.get("dtype") or "float32")
            try:    # low_cpu_mem_usage avoids a 2x RAM peak while loading; dtype may be bfloat16 in low-RAM mode
                m = ParlerTTSForConditionalGeneration.from_pretrained(r["model_dir"], torch_dtype=dt, low_cpu_mem_usage=True)
            except Exception:   # safe fallback: plain full-precision load
                m = ParlerTTSForConditionalGeneration.from_pretrained(r["model_dir"]); dt = torch.float32
            m = m.to(r["device"]); m.eval()
            import gc; gc.collect()
            S.update(torch=torch, sf=soundfile, m=m, dev=r["device"],
                     tok=AutoTokenizer.from_pretrained(r["model_dir"]), dtok=AutoTokenizer.from_pretrained(r["tok_dir"]))
            send({"ok": True, "dtype": str(dt).replace("torch.", "")})
        elif c == "gen":
            t, dev = S["torch"], S["dev"]
            if r.get("seed") is not None: t.manual_seed(int(r["seed"]))
            d = S["dtok"](r["description"], return_tensors="pt").to(dev)
            p = S["tok"](r["prompt"], return_tensors="pt").to(dev)
            with t.no_grad():
                g = S["m"].generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                    prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
            sr = int(S["m"].config.sampling_rate)
            S["sf"].write(r["out"], g.cpu().float().numpy().squeeze(), sr, subtype="PCM_16")
            send({"ok": True, "sr": sr})
        elif c == "quit":
            break
    except Exception as e:
        send({"ok": False, "error": f"{type(e).__name__}: {e}"})
'''


class ParlerAdapter(BaseTTSAdapter):
    id = "parler"; name = "Indic Parler-TTS (emotion by description)"

    def __init__(self, models_dir: Path, device: str = "cpu", threads: int = 2, python_exe: str | None = None,
                 worker_source: str | None = None, init_timeout: float = 900, gen_timeout: float = 900, low_ram: bool = False):
        super().__init__(); self.low_ram = low_ram; self.dtype_used: str | None = None; self.models_dir = Path(models_dir); self.device = device; self.threads = threads
        self.python_exe, self.worker_source = python_exe, worker_source
        self.init_timeout, self.gen_timeout = init_timeout, gen_timeout
        self.proc: subprocess.Popen | None = None; self.q: queue.Queue = queue.Queue()
        self.speaker = "Divya"; self.last_description = ""; self._err: list[str] = []; self._tmp: Path | None = None

    # --- process plumbing
    def _reader(self, proc):
        for line in proc.stdout: self.q.put(line)
        self.q.put(None)
    def _drain_err(self, proc):
        for line in proc.stderr: self._err.append(line); self._err[:] = self._err[-40:]

    def _rpc(self, req: dict, timeout: float) -> dict:
        if not self.proc or self.proc.poll() is not None: raise EngineError("Parler worker is not running.")
        try:
            self.proc.stdin.write((json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8")); self.proc.stdin.flush()
        except (OSError, ValueError) as e:   # dead pipe: BrokenPipeError on POSIX, often EINVAL (Errno 22) on Windows
            self._kill()
            raise EngineError(f"Parler worker is not running ({type(e).__name__}): " + "".join(self._err)[-400:])
        end = time.time() + timeout
        while True:
            if self._cancel.is_set(): self._kill(); raise Cancelled()
            try: line = self.q.get(timeout=0.1)
            except queue.Empty:
                if time.time() > end: self._kill(); raise EngineError("Parler worker timed out.")
                continue
            if line is None:
                if self._cancel.is_set(): raise Cancelled()   # we killed it ourselves
                self._kill()   # worker is gone; drop the handle so the next call fails fast and cleanly
                raise EngineError("Parler worker exited: " + "".join(self._err)[-400:])
            try: return json.loads(line)
            except json.JSONDecodeError: continue   # stray text

    def _kill(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None: p.kill()

    # --- adapter API
    def initialize(self, voice: str | None = None) -> None:
        py = self.python_exe
        if self.worker_source is None:
            ok, msg = is_installed(self.models_dir)
            if not ok: raise EngineNotInstalled(msg)
            py = str(paths(self.models_dir)[1])
        root, _, model, tok = paths(self.models_dir)
        self.speaker = voice if voice in SPEAKERS else "Divya"
        r = self._start_worker(py, self.worker_source or WORKER_SRC, {"cmd": "init", "model_dir": str(model), "tok_dir": str(tok),
                               "device": self.device, "threads": self.threads, "dtype": "bfloat16" if self.low_ram else "float32"})
        self.dtype_used = r.get("dtype")
        if not r.get("ok"): self.unload(); raise EngineError(f"Parler failed to load: {r.get('error')}")

    def _start_worker(self, py, source: str, init_req: dict) -> dict:
        """Shared by the Parler and Mithi adapters: write worker script, spawn it, send the init request."""
        self._tmp = Path(tempfile.mkdtemp(prefix="lvs_tts_"))
        script = self._tmp / "worker.py"; script.write_text(source, encoding="utf-8")
        self.reset_cancel(); self.q = queue.Queue(); self._err = []
        self.proc = subprocess.Popen([py, str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, cwd=str(self._tmp))
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._drain_err, args=(self.proc,), daemon=True).start()
        return self._rpc(init_req, self.init_timeout)

    def generate(self, text, *, speed=1.0, seed=None, language="hi", style=None):
        self.validate_input(text, language); self.reset_cancel()
        self.last_description = build_description(self.speaker, style or {}, speed)
        out = str((self._tmp or Path(tempfile.gettempdir())) / f"o_{time.time_ns()}.wav")
        r = self._rpc({"cmd": "gen", "prompt": text, "description": self.last_description, "seed": seed, "out": out},
                      self.gen_timeout)
        if not r.get("ok"): raise EngineError(f"Parler: {r.get('error')}")
        try: return read_wav(out)
        finally: Path(out).unlink(missing_ok=True)

    def cancel(self):
        super().cancel(); self._kill()

    def unload(self):
        p = self.proc
        if p and p.poll() is None:
            try: p.stdin.write(b'{"cmd":"quit"}\n'); p.stdin.flush(); p.wait(timeout=3)
            except Exception: pass
        self._kill()

    def get_supported_languages(self): return ["hi", "en", "hinglish"]
    def get_capabilities(self):
        return Capabilities(cloning=False, emotion=True, emotion_params=True, speed=True, seed=True, languages=["hi", "en"])
    supports_low_ram = True
    def get_memory_estimate(self): return MEM_LOW_MB if self.low_ram else MEM_FP32_MB   # rough, unverified
    def health_check(self): return is_installed(self.models_dir)
