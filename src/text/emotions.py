"""Emotion presets -> engine-specific parameters.
Values are STARTING POINTS chosen by hand (not tuned by listening tests yet).
Engines without an emotion model only receive speed/volume/pause changes."""
from __future__ import annotations
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class EmotionParams:
    exaggeration: float = 0.5   # Chatterbox: expressive intensity (valid ~0.25-2.0)
    cfg_weight: float = 0.5     # Chatterbox: pacing vs adherence (0-1)
    temperature: float = 0.8
    speed_mul: float = 1.0      # used only by engines with speed control
    volume_mul: float = 1.0
    pause_mul: float = 1.0


NEUTRAL = EmotionParams()
P = EmotionParams
PRESETS: dict[str, EmotionParams] = {
    "neutral": NEUTRAL,
    "happy": P(0.65, 0.45, 0.85, 1.05, 1.0, 0.9),
    "sad": P(0.60, 0.60, 0.75, 0.90, 0.90, 1.3),
    "angry": P(0.85, 0.35, 0.90, 1.05, 1.10, 0.8),
    "fearful": P(0.75, 0.40, 0.90, 1.05, 0.90, 1.1),
    "horror": P(0.70, 0.55, 0.75, 0.88, 0.85, 1.6),
    "whisper": P(0.40, 0.60, 0.70, 0.92, 0.55, 1.2),   # quiet delivery, not true whisper phonation
    "excited": P(0.85, 0.30, 0.90, 1.10, 1.0, 0.8),
    "calm": P(0.30, 0.60, 0.70, 0.93, 0.95, 1.2),
    "serious": P(0.45, 0.60, 0.70, 0.95, 1.0, 1.0),
    "cinematic": P(0.70, 0.50, 0.80, 0.92, 1.0, 1.4),
    "emotional": P(0.75, 0.50, 0.85, 0.93, 0.95, 1.2),
    "dramatic": P(0.90, 0.35, 0.85, 0.95, 1.0, 1.4),
    "storytelling": P(0.60, 0.45, 0.85, 0.97, 1.0, 1.2),
    "motivational": P(0.80, 0.40, 0.85, 1.03, 1.05, 0.9),
    # "sarcastic": intentionally absent - no engine here supports it reliably.
}
# Storytelling presets = (emotion, intensity 0-100). Pure suggestions; user can disable.
STORY_PRESETS: dict[str, tuple[str, int]] = {
    "Horror Story": ("horror", 80), "Mahabharat Storytelling": ("dramatic", 65),
    "Documentary": ("serious", 60), "Cinematic Trailer": ("cinematic", 85),
    "Emotional Story": ("emotional", 75), "News": ("serious", 40),
    "YouTube Narration": ("motivational", 45), "Casual Conversation": ("neutral", 0),
    "Motivational Story": ("motivational", 75), "Game Dialogue": ("dramatic", 55),
}


def _lerp(a: float, b: float, t: float) -> float: return a + (b - a) * t


def resolve(name: str, intensity: int = 60, custom: EmotionParams | None = None) -> EmotionParams:
    if name == "custom":
        base = custom or NEUTRAL; t = 1.0
    elif name in PRESETS:
        base = PRESETS[name]; t = max(0, min(100, intensity)) / 100
    else:
        raise KeyError(f"Unknown emotion '{name}'")
    n = NEUTRAL
    p = EmotionParams(*(_lerp(getattr(n, f), getattr(base, f), t) for f in
                        ("exaggeration", "cfg_weight", "temperature", "speed_mul", "volume_mul", "pause_mul")))
    return replace(p, exaggeration=max(0.25, min(2.0, p.exaggeration)), cfg_weight=max(0.0, min(1.0, p.cfg_weight)),
                   temperature=max(0.3, min(1.2, p.temperature)), speed_mul=max(0.8, min(1.2, p.speed_mul)),
                   volume_mul=max(0.3, min(1.3, p.volume_mul)), pause_mul=max(0.5, min(2.0, p.pause_mul)))
