from src.text.emotions import resolve, PRESETS, STORY_PRESETS, NEUTRAL, EmotionParams
from src.core.audio_pipeline import generate_audio, GenSettings, GenerationError
from src.engines.test_adapter import ToneAdapter
import pytest

def test_intensity_interpolates():
    assert resolve("angry", 0) == resolve("neutral", 100) == NEUTRAL
    full, half = resolve("angry", 100), resolve("angry", 50)
    assert NEUTRAL.exaggeration < half.exaggeration < full.exaggeration
    assert full.exaggeration == PRESETS["angry"].exaggeration

def test_all_presets_within_safe_bounds():  # no exaggerated pitch/speed
    for n in PRESETS:
        p = resolve(n, 100)
        assert 0.8 <= p.speed_mul <= 1.2 and 0.25 <= p.exaggeration <= 2.0 and 0.5 <= p.pause_mul <= 2.0

def test_no_fake_sarcasm_and_story_presets_valid():
    assert "sarcastic" not in PRESETS
    assert all(e in PRESETS for e, _ in STORY_PRESETS.values()) and "Horror Story" in STORY_PRESETS

def test_unknown_emotion_and_custom():
    with pytest.raises(KeyError): resolve("nope")
    assert resolve("custom", 0, EmotionParams(exaggeration=1.2)).exaggeration == 1.2

def test_style_only_sent_to_emotion_capable_engine():
    a = ToneAdapter(emotion=True); generate_audio("एक।", a, GenSettings(emotion="horror", intensity=100))
    assert a.styles[0]["exaggeration"] == PRESETS["horror"].exaggeration
    b = ToneAdapter(emotion=False); r = generate_audio("एक।", b, GenSettings(emotion="horror", intensity=100))
    assert b.styles == [None] and any("approximated" in w for w in r.warnings)
    assert b.speeds[0] < 1.0   # horror slows speech where speed control exists

def test_no_speed_engine_warns_and_ignores():
    a = ToneAdapter(emotion=True, speed=False); r = generate_audio("एक।", a, GenSettings(speed=1.3))
    assert a.speeds == [1.0] and any("speed" in w for w in r.warnings)

def test_tag_overrides_global_and_story_preset():
    a = ToneAdapter(emotion=True)
    generate_audio("शांत। [Excited] अरे वाह!", a, GenSettings(emotion="calm", intensity=100))
    assert a.styles[0]["exaggeration"] < a.styles[1]["exaggeration"]
    a2 = ToneAdapter(emotion=True); generate_audio("रात।", a2, GenSettings(story_preset="Horror Story"))
    assert a2.styles[0]["exaggeration"] > 0.5
    with pytest.raises(GenerationError): generate_audio("x", ToneAdapter(), GenSettings(story_preset="Bogus", language="en"))

def test_pause_scaling_longer_for_horror():
    n = generate_audio("एक।\nदो।", ToneAdapter(), GenSettings()).duration_s
    h = generate_audio("एक।\nदो।", ToneAdapter(), GenSettings(emotion="horror", intensity=100)).duration_s
    assert h > n
