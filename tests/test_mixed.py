import numpy as np
from src.text.hinglish import split_runs
from src.audio.stitching import resample_linear, match_rms
from src.core.audio_pipeline import generate_audio, GenSettings
from src.engines.test_adapter import ToneAdapter

def langs(t): return [(l, x.strip()) for l, x in split_runs(t)]

def test_english_word_inside_hindi():
    assert langs("मुझे phone चाहिए।") == [("hi", "मुझे"), ("en", "phone"), ("hi", "चाहिए।")]

def test_roman_hindi_becomes_devanagari_english_stays():
    assert langs("mujhe phone chahiye") == [("hi", "मुझे"), ("en", "phone"), ("hi", "चाहिए")]

def test_english_phrase_kept_together_and_ambiguous_words():
    assert langs("आज Good morning दोस्तो") == [("hi", "आज"), ("en", "Good morning"), ("hi", "दोस्तो")]
    assert langs("this is good") == [("en", "this is good")]          # 'is' must not become इस
    assert langs("main ghar jaa raha hoon") [0] == ("hi", "मैं घर जा रहा हूँ")

def test_commas_break_english_runs():
    assert [(l, t.strip()) for l, t in split_runs("hello, world")] == [("en", "hello,"), ("en", "world")]

def test_resample_and_rms():
    a = np.sin(np.arange(22050) / 20).astype(np.float32)
    assert abs(len(resample_linear(a, 22050, 16000)) - 16000) <= 1
    assert abs(float(np.sqrt(np.mean(match_rms(a * 0.1) ** 2))) - 0.08) < 0.005

def test_pipeline_routes_voices_and_resamples():
    hi, en = ToneAdapter(sr=22050), ToneAdapter(sr=16000)
    r = generate_audio("मुझे phone चाहिए। Good morning दोस्तो।", hi, GenSettings(text_mode="mixed_voices"), en_adapter=en)
    assert r.sr == 22050 and r.duration_s > 0.5
    assert en.calls and all(c.isascii() for c in en.calls) and "phone" in " ".join(en.calls)
    assert hi.calls and not any(ch.isascii() and ch.isalpha() for c in hi.calls for ch in c)

def test_mixed_without_english_voice_falls_back_with_warning():
    hi = ToneAdapter(); r = generate_audio("मुझे phone चाहिए।", hi, GenSettings(text_mode="mixed_voices"))
    assert any("No English voice" in w for w in r.warnings)
    assert not any(ch.isascii() and ch.isalpha() for c in hi.calls for ch in c) and "फ़ोन" in " ".join(hi.calls)
