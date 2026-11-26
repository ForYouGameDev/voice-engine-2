"""Paragraph -> sentence -> clause chunking. Never breaks words/numbers/decimals;
protects abbreviations; keeps quoted dialogue together."""
from __future__ import annotations
import re
from dataclasses import dataclass

ABBR = ["Dr", "Mr", "Mrs", "Ms", "Prof", "Sr", "Jr", "St", "vs", "etc", "No", "डॉ", "श्री", "श्रीमती"]
WORD = r"[\w\u0900-\u097F]"  # \w alone misses Devanagari matras
RE_ABBR = re.compile(r"(?<!" + WORD + r")(" + "|".join(map(re.escape, ABBR)) + r")\.")
RE_INITIAL = re.compile(r"(?<!" + WORD + r")([A-Z])\.(?=\s[A-Z])")
RE_END = re.compile(r"[.!?।॥…]+[\"”’')\]]*(?=\s|$)")
RE_CLAUSE = re.compile(r"(?<=[,;:،—])\s+")
OPEN, CLOSE = "“‘", "”’"


@dataclass
class Chunk:
    text: str
    pause_after: str  # "clause" | "sentence" | "paragraph"


def _quotes_open(s: str) -> bool:
    return s.count("“") > s.count("”") or s.count('"') % 2 == 1


def split_sentences(par: str) -> list[str]:
    p = RE_ABBR.sub("\\1\u0001", par)
    p = RE_INITIAL.sub("\\1\u0001", p)
    out, start = [], 0
    for m in RE_END.finditer(p):
        out.append(p[start:m.end()].strip()); start = m.end()
    if p[start:].strip(): out.append(p[start:].strip())
    merged: list[str] = []
    for s in out:  # keep dialogue inside open quotes together
        if merged and _quotes_open(merged[-1]): merged[-1] += " " + s
        else: merged.append(s)
    return [s.replace("\u0001", ".") for s in merged if s]


def _pack(pieces: list[str], max_chars: int) -> list[str]:
    out, cur = [], ""
    for p in pieces:
        if cur and len(cur) + 1 + len(p) > max_chars: out.append(cur); cur = p
        else: cur = (cur + " " + p).strip()
    if cur: out.append(cur)
    return out


def split_long(sentence: str, max_chars: int) -> list[str]:
    if len(sentence) <= max_chars: return [sentence]
    parts = _pack(RE_CLAUSE.split(sentence), max_chars)
    final: list[str] = []
    for p in parts:
        final.extend([p] if len(p) <= max_chars else _pack(p.split(), max_chars))  # whole words only
    return final


def chunk_text(text: str, max_chars: int = 200) -> list[Chunk]:
    max_chars = max(40, max_chars)
    chunks: list[Chunk] = []
    pars = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    for pi, par in enumerate(pars):
        group: list[str] = []  # sentences waiting to be packed
        pieces: list[tuple[str, str]] = []  # (text, pause)
        for s in split_sentences(par):
            subs = split_long(s, max_chars)
            for j, sub in enumerate(subs):
                pieces.append((sub, "sentence" if j == len(subs) - 1 else "clause"))
        cur, cur_pause = "", "sentence"
        for txt, pause in pieces:
            if cur and len(cur) + 1 + len(txt) > max_chars:
                chunks.append(Chunk(cur, cur_pause)); cur = txt
            else:
                cur = (cur + " " + txt).strip()
            cur_pause = pause
        if cur: chunks.append(Chunk(cur, cur_pause))
        if chunks: chunks[-1].pause_after = "paragraph"
    return chunks
