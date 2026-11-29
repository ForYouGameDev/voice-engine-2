"""text -> directives -> normalize -> pronunciation -> (story analysis) -> chunks -> engine -> stitch -> normalize."""
from __future__ import annotations
import threading, time
from dataclasses import dataclass, field
from typing import Callable
import numpy as np
from ..engines.base_adapter import BaseTTSAdapter, EngineError, Cancelled
from ..text.normalizer import normalize, NormalizeOptions
from ..text.chunker import chunk_text
from ..text.emotion_parser import parse_directives
from ..text.emotions import resolve, STORY_PRESETS, EmotionParams
from ..text.pronunciation import PronunciationDict
from ..text.hinglish import romanize_to_devanagari, split_runs
from ..text.story import paragraphs, adjust
from ..audio.stitching import stitch, normalize_peak, silence, resample_linear, match_rms


class GenerationError(Exception): pass


@dataclass
class GenSettings:
    language: str = "hi"
    speed: float = 1.0
    volume: float = 1.0
    sentence_pause_ms: int = 350
    paragraph_pause_ms: int = 700
    clause_pause_ms: int = 120
    text_mode: str = "normalize"   # normalize | preserve | hinglish_to_hindi | mixed_voices
    use_directives: bool = True
    chunk_chars: int = 200
    crossfade_ms: int = 8
    seed: int | None = None
    emotion: str = "neutral"       # preset name or "custom"
    intensity: int = 60            # 0-100
    story_preset: str = ""         # "" = off (no automatic changes, no sentence analysis)
    custom_emotion: EmotionParams | None = None
    variation: float = 0.03        # small per-sentence speed variation against a flat rhythm; 0 = off


@dataclass
class GenResult:
    audio: np.ndarray; sr: int; chunks: int; duration_s: float
    elapsed_s: float; warnings: list[str] = field(default_factory=list)
    @property
    def rtf(self) -> float: return self.elapsed_s / self.duration_s if self.duration_s else 0.0


def prosody_style(ep: EmotionParams, emotion: str = "neutral", level: int = 60) -> dict:
    """Engine-agnostic style dict. noise_scale/noise_w feed Piper (pitch & rhythm variability);
    exaggeration/cfg/temperature feed Chatterbox. Starting values, not tuned by listening tests."""
    d = ep.exaggeration - 0.5
    return {"emotion": emotion, "level": level, "exaggeration": ep.exaggeration, "cfg_weight": ep.cfg_weight, "temperature": ep.temperature,
            "noise_scale": max(0.5, min(0.9, 0.667 + 0.5 * d)), "noise_w": max(0.6, min(1.0, 0.8 + 0.4 * d))}


def _jitter(txt: str, amount: float) -> float:
    """Deterministic +/-amount speed change so consecutive sentences are not metronomic."""
    return 1.0 + amount * (((sum(map(ord, txt)) % 7) - 3) / 3.0) if amount else 1.0


def plan_jobs(text: str, s: GenSettings, pron: PronunciationDict | None = None, has_en: bool = False):
    segs, warns = parse_directives(text, s.use_directives)
    mixed = s.text_mode == "mixed_voices" and has_en
    h2h = s.text_mode == "hinglish_to_hindi" or (s.text_mode == "mixed_voices" and not has_en)
    if s.text_mode == "mixed_voices" and not has_en:
        warns.append("No English voice selected: English words are converted to Devanagari (less accurate).")
    opts = (NormalizeOptions(mode="normalize", lang="hi") if (h2h or mixed) else
            NormalizeOptions(mode=s.text_mode, lang=s.language if s.language in ("hi", "en") else "hinglish"))
    emo, inten = s.emotion, s.intensity
    if s.story_preset:
        if s.story_preset not in STORY_PRESETS: raise GenerationError(f"Unknown storytelling preset '{s.story_preset}'")
        emo, inten = STORY_PRESETS[s.story_preset]
    base_pm = {"clause": s.clause_pause_ms, "sentence": s.sentence_pause_ms, "paragraph": s.paragraph_pause_ms}
    jobs = []  # ("speech", text, pause_ms, speed, vol, style, lang) | ("pause", ms)
    for seg in segs:
        if not seg.text.strip():
            if seg.pause_ms: jobs.append(("pause", seg.pause_ms))
            continue
        name = seg.effect.emotion or emo
        level = seg.effect.intensity if seg.effect.emotion else inten
        t = normalize(seg.text, opts)
        if pron: t = pron.apply(t)       # user overrides first (e.g. Rahul -> राहुल)
        if h2h: t = romanize_to_devanagari(t)
        pieces = []  # (text, pause_kind, emotion, level, speed_x, pause_x)
        if s.story_preset:               # sentence-by-sentence, each delivered according to its role
            for par in paragraphs(t):
                for i, (sen, kind) in enumerate(par):
                    e2, l2, sx, px = adjust(kind, name, level)
                    cs = chunk_text(sen, s.chunk_chars)
                    for j, c in enumerate(cs):
                        end = j == len(cs) - 1
                        kindp = ("paragraph" if i == len(par) - 1 else "sentence") if end else c.pause_after
                        pieces.append((c.text, kindp, e2, l2, sx, px))
        else:
            for c in chunk_text(t, s.chunk_chars): pieces.append((c.text, c.pause_after, name, level, 1.0, 1.0))
        for txt, kindp, e2, l2, sx, px in pieces:
            try: ep = resolve(e2, l2, s.custom_emotion)
            except KeyError as e: raise GenerationError(str(e))
            pause = int(base_pm[kindp] * ep.pause_mul * px)
            speed = max(0.5, min(2.0, s.speed * ep.speed_mul * seg.effect.speed_mul * sx * _jitter(txt, s.variation)))
            style = prosody_style(ep, e2, l2)
            runs = split_runs(txt) if mixed else [("hi", txt)]
            for k, (lang, rt) in enumerate(runs):
                if rt.strip():
                    jobs.append(("speech", rt.strip(), pause if k == len(runs) - 1 else 30, speed, ep.volume_mul, style, lang))
    return jobs, warns


def generate_audio(text: str, adapter: BaseTTSAdapter, s: GenSettings, *,
                   progress: Callable[[int, int, str], None] | None = None,
                   cancel: threading.Event | None = None,
                   pron: PronunciationDict | None = None, retries: int = 1,
                   en_adapter: BaseTTSAdapter | None = None) -> GenResult:
    if not text or not text.strip(): raise GenerationError("Please enter some text.")
    jobs, warns = plan_jobs(text, s, pron, has_en=en_adapter is not None)
    speech = [j for j in jobs if j[0] == "speech"]
    if not speech: raise GenerationError("Nothing to speak after text processing.")
    caps = adapter.get_capabilities()
    wants_emotion = (s.emotion != "neutral" or bool(s.story_preset)) and (s.intensity > 0 or s.story_preset)
    if wants_emotion and not caps.emotion_params:
        warns.append(f"{adapter.name} has no emotion model: emotion is approximated with "
                     f"{'speed, ' if caps.speed else ''}volume, pauses{' and pitch/rhythm variation' if caps.prosody else ''} only. "
                     "For real emotion use Chatterbox.")
    if not caps.speed and s.speed != 1.0:
        warns.append(f"{adapter.name} has no speed control: speed setting ignored.")
    t0 = time.time(); parts: list[tuple[np.ndarray, int]] = []; sr = None; done = 0
    for j in jobs:
        if cancel and cancel.is_set():
            adapter.cancel()
            if en_adapter: en_adapter.cancel()
            raise Cancelled()
        if j[0] == "pause":
            if sr is not None: parts.append((silence(j[1], sr), 0))
            continue
        _, txt, pause, speed, vol, style, lang = j
        ad = en_adapter if (lang == "en" and en_adapter) else adapter
        ad_caps = ad.get_capabilities()
        for attempt in range(retries + 1):
            try:
                a, r = ad.generate(txt, speed=speed if ad_caps.speed else 1.0, seed=s.seed,
                                   language="en" if ad is not adapter and lang == "en" else s.language,
                                   style=style if (ad_caps.emotion_params or ad_caps.prosody) else None); break
            except Cancelled: raise
            except EngineError as e:
                if attempt == retries: raise GenerationError(f"Chunk {done + 1}/{len(speech)} failed: {e}")
        if sr is None: sr = r
        elif r != sr: a = resample_linear(a, r, sr)   # two voices can have different sample rates
        if en_adapter: a = match_rms(a)                # keep both voices at similar loudness
        parts.append((a * vol, pause)); done += 1
        if progress: progress(done, len(speech), txt[:60])
    audio = normalize_peak(stitch(parts, sr, s.crossfade_ms)) * max(0.0, min(1.5, s.volume))
    audio = np.clip(audio, -1.0, 1.0).astype(np.float32)
    return GenResult(audio, sr, done, len(audio) / sr, time.time() - t0, list(dict.fromkeys(warns)))
