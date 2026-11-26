"""Voice-direction tags like [Whisper softly] / [Pause]. Tags are NEVER spoken."""
from __future__ import annotations
import re
from dataclasses import dataclass, field

TAG = re.compile(r"\[([A-Za-z][^\[\]\n]{0,39})\]")


@dataclass(frozen=True)
class Effect:
    emotion: str | None = None      # preset name, None = use the global setting
    intensity: int | None = None
    speed_mul: float = 1.0


@dataclass
class Segment:
    text: str = ""
    effect: Effect = field(default_factory=Effect)
    pause_ms: int = 0  # silence segment when text == ""


MAP = {
    "normal": Effect("neutral", 0), "neutral": Effect("neutral", 0),
    "whisper": Effect("whisper", 80), "whisper softly": Effect("whisper", 80),
    "speak slowly": Effect(None, None, 0.85), "slowly": Effect(None, None, 0.85),
    "excited": Effect("excited", 75), "angry": Effect("angry", 75),
    "speak with fear": Effect("fearful", 75), "fear": Effect("fearful", 75),
    "emotional": Effect("emotional", 75), "sad": Effect("sad", 75),
    "calm": Effect("calm", 70), "dramatic": Effect("dramatic", 75), "horror": Effect("horror", 75),
}


def parse_directives(text: str, enabled: bool = True) -> tuple[list[Segment], list[str]]:
    warnings: list[str] = []
    if not enabled: return [Segment(text)], warnings
    segs: list[Segment] = []; eff = Effect(); pos = 0
    for m in TAG.finditer(text):
        if text[pos:m.start()].strip(): segs.append(Segment(text[pos:m.start()], eff))
        name = m.group(1).strip().lower(); pos = m.end()
        if name == "pause": segs.append(Segment("", eff, 800))
        elif name in MAP: eff = MAP[name]
        else: warnings.append(f"Unknown tag [{m.group(1)}] removed (not spoken).")
    if text[pos:].strip(): segs.append(Segment(text[pos:], eff))
    return segs, list(dict.fromkeys(warnings))
