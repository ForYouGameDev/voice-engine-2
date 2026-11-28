from __future__ import annotations
import numpy as np


def silence(ms: int, sr: int) -> np.ndarray:
    return np.zeros(int(sr * max(0, ms) / 1000), dtype=np.float32)


def trim_edges(a: np.ndarray, sr: int, thresh_db: float = -50.0, keep_ms: int = 25) -> np.ndarray:
    if a.size == 0: return a
    idx = np.flatnonzero(np.abs(a) > 10 ** (thresh_db / 20))
    if idx.size == 0: return a
    k = int(sr * keep_ms / 1000)
    return a[max(0, idx[0] - k): idx[-1] + k + 1]


def stitch(parts: list[tuple[np.ndarray, int]], sr: int, crossfade_ms: int = 8) -> np.ndarray:
    """parts = [(audio, pause_ms_after)]. Edge-trims, then joins. Crossfade ONLY where no pause
    separates two parts (no fades on every sentence)."""
    out = np.zeros(0, dtype=np.float32); prev_pause = None
    for audio, pause in parts:
        a = trim_edges(audio.astype(np.float32), sr)
        if out.size and prev_pause == 0 and a.size:
            n = min(int(sr * crossfade_ms / 1000), out.size, a.size)
            if n > 1:
                w = np.linspace(0, 1, n, dtype=np.float32)
                out[-n:] = out[-n:] * (1 - w) + a[:n] * w; a = a[n:]
        out = np.concatenate([out, a, silence(pause, sr)]); prev_pause = pause
    return out


def normalize_peak(a: np.ndarray, target_db: float = -1.0, max_gain_db: float = 18.0) -> np.ndarray:
    peak = float(np.max(np.abs(a))) if a.size else 0.0
    if peak < 1e-6: return a
    gain = min(10 ** (target_db / 20) / peak, 10 ** (max_gain_db / 20))
    return a * gain


def resample_linear(a: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Simple linear resampler (adequate for speech at close rates, e.g. 22.05k -> 16k)."""
    if sr_in == sr_out or a.size == 0: return a
    n = int(round(a.size * sr_out / sr_in))
    return np.interp(np.linspace(0, a.size - 1, n), np.arange(a.size), a).astype(np.float32)


def match_rms(a: np.ndarray, target: float = 0.08, max_gain_db: float = 12.0) -> np.ndarray:
    """Even out loudness between two different voices."""
    rms = float(np.sqrt(np.mean(a ** 2))) if a.size else 0.0
    if rms < 1e-5: return a
    g = max(10 ** (-max_gain_db / 20), min(10 ** (max_gain_db / 20), target / rms))
    return a * g
