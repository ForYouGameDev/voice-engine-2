import re
from src.text.hinglish import romanize_to_devanagari as r, word_to_devanagari as w
from src.text.pronunciation import PronunciationDict
from src.core.audio_pipeline import generate_audio, GenSettings
from src.engines.test_adapter import ToneAdapter

def test_dictionary_sentences_from_spec():
    assert r("Ek raat Amber apne ghar se bahar nikla.") == "एक रात अंबर अपने घर से बाहर निकला."
    assert r("Mujhe yahan kuch ajeeb lag raha hai.") == "मुझे यहाँ कुछ अजीब लग रहा है."
    assert r("Tum yahan nahi aane chahiye the!") == "तुम यहाँ नहीं आने चाहिए थे!"

def test_rule_fallback_for_unknown_words():
    assert w("pyaar") == "प्यार" and w("kitaab") == "किताब"
    assert w("samajhdaar") == "समझदार" and w("prem") == "प्रेम" and w("karenge") == "करेंगे"

def test_acronyms_spelled_and_devanagari_untouched():
    assert r("AI") == "ए आई"
    assert r("मैं happy hoon") == "मैं हैप्पी हूँ"
    assert r("नमस्ते, 123!") == "नमस्ते, 123!"

def test_pipeline_hinglish_mode_sends_only_devanagari(tmp_path):
    p = PronunciationDict(tmp_path / "p.json"); p.add("Rahul", "राहुल")
    ad = ToneAdapter()
    generate_audio("Rahul ne kaha: 5 aam chahiye!", ad, GenSettings(language="hinglish", text_mode="hinglish_to_hindi"), pron=p)
    t = " ".join(ad.calls)
    assert not re.search("[A-Za-z]", t) and "राहुल" in t and "पाँच" in t

def test_preserve_mode_keeps_roman():
    ad = ToneAdapter(); generate_audio("kya haal hai", ad, GenSettings(language="en", text_mode="preserve"))
    assert ad.calls == ["kya haal hai"]

def test_user_name_nizamuddin():
    assert r("Mera naam Nizamuddin hai.") == "मेरा नाम निज़ामुद्दीन है."
    assert r("Rahul aur Pooja") == "राहुल और पूजा"
