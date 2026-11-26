from src.text.pronunciation import PronunciationDict
from src.text.emotion_parser import parse_directives

def test_pron_whole_word_unicode(tmp_path):
    p = PronunciationDict(tmp_path / "p.json"); p.add("ISRO", "इसरो"); p.add("राम", "रामा"); p.save()
    q = PronunciationDict(tmp_path / "p.json")
    assert q.apply("isro और राम, रामायण") == "इसरो और रामा, रामायण"

def test_tags_never_spoken():
    segs, w = parse_directives("Hi [Whisper softly] shh [Pause] [Normal] ok [Bogus] end")
    assert all("[" not in s.text for s in segs)
    assert any(s.pause_ms == 800 for s in segs) and any("Unknown" in x for x in w)
    assert segs[1].effect.emotion == "whisper" and segs[-1].effect.emotion == "neutral"

def test_directives_disabled_keeps_text():
    segs, _ = parse_directives("a [Pause] b", enabled=False)
    assert segs[0].text == "a [Pause] b"
