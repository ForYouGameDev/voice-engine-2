"""Storytelling analysis: tags each sentence (narration / dialogue / question / exclamation / suspense)
and maps it to small, safe delivery changes. Only used when a storytelling preset is chosen."""
from __future__ import annotations
import re
from .chunker import split_sentences

QUOTES = "“\"‘«"
CLOSERS = "”\"’» "


def classify(sentence: str) -> str:
    s = sentence.strip()
    if not s: return "narration"
    if s[0] in QUOTES: return "dialogue"
    core = s.rstrip(CLOSERS)
    if core.endswith(("...", "…", "—", "-")): return "suspense"
    if core.endswith("!"): return "exclaim"
    if core.endswith("?"): return "question"
    return "narration"


def adjust(kind: str, emotion: str, intensity: int) -> tuple[str, int, float, float]:
    """-> (emotion, intensity, speed_mul, pause_mul)"""
    up = lambda n: min(100, intensity + n)
    return {"narration": (emotion, intensity, 1.0, 1.0),
            "dialogue": (emotion, up(10), 1.0, 0.9),
            "exclaim": (emotion, up(25), 1.03, 1.0),
            "question": (emotion, intensity, 0.98, 1.1),
            "suspense": (emotion, up(10), 0.90, 1.8)}[kind]


def paragraphs(text: str) -> list[list[tuple[str, str]]]:
    """[[(sentence, kind), ...] per paragraph]"""
    out = []
    for par in (p.strip() for p in re.split(r"\n\s*\n|\n", text)):
        if par: out.append([(s, classify(s)) for s in split_sentences(par)])
    return out
