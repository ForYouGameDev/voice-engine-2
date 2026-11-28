from src.text.story import classify, adjust, paragraphs
from src.core.audio_pipeline import generate_audio, GenSettings, prosody_style
from src.text.emotions import resolve
from src.engines.test_adapter import ToneAdapter

def test_classify():
    assert classify("“रुको,” उसने कहा।") == "dialogue"
    assert classify("वह चुप हो गया...") == "suspense" and classify("वाह!") == "exclaim"
    assert classify("क्या तुम आए?") == "question" and classify("राम घर गया।") == "narration"

def test_adjust_bounds_and_roles():
    e, i, sx, px = adjust("exclaim", "dramatic", 90)
    assert i == 100 and px == 1.0 and 1.0 < sx < 1.1
    assert adjust("suspense", "dramatic", 50)[3] > 1.5 and adjust("suspense", "dramatic", 50)[2] < 1.0

def test_paragraph_split():
    ps = paragraphs("एक।\nदो? तीन!\n\n“चार।”")
    assert [[k for _, k in p] for p in ps] == [["narration"], ["question", "exclaim"], ["dialogue"]]

SAMPLE = "वह आया।\nक्या तुम तैयार हो?\nवह चुप हो गया...\nरुक जाओ!"

def test_story_preset_changes_delivery_per_sentence():
    a = ToneAdapter(prosody=True)
    generate_audio(SAMPLE, a, GenSettings(story_preset="Mahabharat Storytelling", variation=0.0))
    assert len(a.calls) == 4                       # sentence by sentence
    assert len(set(a.speeds)) >= 3                 # question / suspense / exclaim differ from narration
    assert a.styles[3]["noise_scale"] > a.styles[0]["noise_scale"]   # exclamation more expressive

def test_off_means_no_automatic_changes():
    a = ToneAdapter(prosody=True)
    generate_audio(SAMPLE, a, GenSettings(variation=0.0))
    assert len(set(round(x, 6) for x in a.speeds)) == 1

def test_variation_toggle_and_determinism():
    s1, s2 = ToneAdapter(), ToneAdapter()
    generate_audio("एक बात।\nदूसरी बात।\nतीसरी।", s1, GenSettings(variation=0.03))
    generate_audio("एक बात।\nदूसरी बात।\nतीसरी।", s2, GenSettings(variation=0.03))
    assert s1.speeds == s2.speeds and all(0.96 <= x <= 1.04 for x in s1.speeds)

def test_prosody_style_bounds_and_piper_warning():
    for n in ("neutral", "dramatic", "whisper"):
        st = prosody_style(resolve(n, 100)); assert 0.5 <= st["noise_scale"] <= 0.9 and 0.6 <= st["noise_w"] <= 1.0
    r = generate_audio("एक।", ToneAdapter(prosody=True), GenSettings(emotion="sad", intensity=80))
    assert any("pitch/rhythm" in w and "Chatterbox" in w for w in r.warnings)

def test_sample_script_runs_and_tags_not_spoken():
    from pathlib import Path
    txt = (Path(__file__).parents[1] / "samples" / "mahabharat_abhimanyu.txt").read_text(encoding="utf-8")
    a = ToneAdapter(prosody=True); r = generate_audio(txt, a, GenSettings(story_preset="Mahabharat Storytelling"))
    assert r.duration_s > 5 and all("[" not in c for c in a.calls) and len(a.calls) >= 8
