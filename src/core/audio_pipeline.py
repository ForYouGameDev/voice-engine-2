"""text -> directives -> normalize -> pronunciation -> chunks -> engine -> stitch -> normalize."""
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
from ..text.hinglish import romanize_to_devanagari
from ..audio.stitching import stitch, normalize_peak, silence


class GenerationError(Exception): pass


@dataclass
class GenSettings:
    language: str = "hi"
    speed: float = 1.0
    volume: float = 1.0
    sentence_pause_ms: int = 350
    paragraph_pause_ms: int = 700
    clause_pause_ms: int = 120
    text_mode: str = "normalize"   # normalize | preserve | hinglish_to_hindi (Roman Hindi -> Devanagari)
    use_directives: bool = True
    chunk_chars: int = 200
    crossfade_ms: int = 8
    seed: int | None = None
    emotion: str = "neutral"       # preset name or "custom"
    intensity: int = 60            # 0-100
    story_preset: str = ""         # "" = off (no automatic changes)
    custom_emotion: EmotionParams | None = None


@dataclass
class GenResult:
    audio: np.ndarray; sr: int; chunks: int; duration_s: float
    elapsed_s: float; warnings: list[str] = field(default_factory=list)
    @property
    def rtf(self) -> float: return self.elapsed_s / self.duration_s if self.duration_s else 0.0


def plan_jobs(text: str, s: GenSettings, pron: PronunciationDict | None = None):
    segs, warns = parse_directives(text, s.use_directives)
    h2h = s.text_mode == "hinglish_to_hindi"
    opts = (NormalizeOptions(mode="normalize", lang="hi") if h2h else
            NormalizeOptions(mode=s.text_mode, lang=s.language if s.language in ("hi", "en") else "hinglish"))
    emo, inten = s.emotion, s.intensity
    if s.story_preset:
        if s.story_preset not in STORY_PRESETS: raise GenerationError(f"Unknown storytelling preset '{s.story_preset}'")
        emo, inten = STORY_PRESETS[s.story_preset]
    jobs = []  # ("speech", text, pause_ms, speed, vol, style) | ("pause", ms)
    base_pm = {"clause": s.clause_pause_ms, "sentence": s.sentence_pause_ms, "paragraph": s.paragraph_pause_ms}
    for seg in segs:
        if not seg.text.strip():
            if seg.pause_ms: jobs.append(("pause", seg.pause_ms))
            continue
        name = seg.effect.emotion or emo
        try: ep = resolve(name, seg.effect.intensity if seg.effect.emotion else inten, s.custom_emotion)
        except KeyError as e: raise GenerationError(str(e))
        t = normalize(seg.text, opts)
        if pron: t = pron.apply(t)       # user overrides first (e.g. Rahul -> राहुल)
        if h2h: t = romanize_to_devanagari(t)
        style = {"exaggeration": ep.exaggeration, "cfg_weight": ep.cfg_weight, "temperature": ep.temperature}
        for c in chunk_text(t, s.chunk_chars):
            jobs.append(("speech", c.text, int(base_pm[c.pause_after] * ep.pause_mul),
                         max(0.5, min(2.0, s.speed * ep.speed_mul * seg.effect.speed_mul)), ep.volume_mul, style))
    return jobs, warns


def generate_audio(text: str, adapter: BaseTTSAdapter, s: GenSettings, *,
                   progress: Callable[[int, int, str], None] | None = None,
                   cancel: threading.Event | None = None,
                   pron: PronunciationDict | None = None, retries: int = 1) -> GenResult:
    if not text or not text.strip(): raise GenerationError("Please enter some text.")
    jobs, warns = plan_jobs(text, s, pron)
    speech = [j for j in jobs if j[0] == "speech"]
    if not speech: raise GenerationError("Nothing to speak after text processing.")
    caps = adapter.get_capabilities()
    wants_emotion = (s.emotion != "neutral" or bool(s.story_preset)) and (s.intensity > 0 or s.story_preset)
    if wants_emotion and not caps.emotion_params:
        warns.append(f"{adapter.name} has no emotion model: emotion is approximated with "
                     f"{'speed, ' if caps.speed else ''}volume and pauses only.")
    if not caps.speed and s.speed != 1.0:
        warns.append(f"{adapter.name} has no speed control: speed setting ignored.")
    t0 = time.time(); parts: list[tuple[np.ndarray, int]] = []; sr = None; done = 0
    for j in jobs:
        if cancel and cancel.is_set(): adapter.cancel(); raise Cancelled()
        if j[0] == "pause":
            if sr is not None: parts.append((silence(j[1], sr), 0))
            continue
        _, txt, pause, speed, vol, style = j
        for attempt in range(retries + 1):
            try:
                a, r = adapter.generate(txt, speed=speed if caps.speed else 1.0, seed=s.seed, language=s.language,
                                        style=style if caps.emotion_params else None); break
            except Cancelled: raise
            except EngineError as e:
                if attempt == retries: raise GenerationError(f"Chunk {done + 1}/{len(speech)} failed: {e}")
        if sr is None: sr = r
        elif r != sr: raise GenerationError("Engine returned inconsistent sample rates.")
        parts.append((a * vol, pause)); done += 1
        if progress: progress(done, len(speech), txt[:60])
    audio = normalize_peak(stitch(parts, sr, s.crossfade_ms)) * max(0.0, min(1.5, s.volume))
    audio = np.clip(audio, -1.0, 1.0).astype(np.float32)
    return GenResult(audio, sr, done, len(audio) / sr, time.time() - t0, list(dict.fromkeys(warns)))
