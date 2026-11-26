from src.text.chunker import chunk_text, split_sentences

def test_hindi_sentences():
    s = split_sentences("राम घर गया। वह खुश था! क्या तुम आए?")
    assert s == ["राम घर गया।", "वह खुश था!", "क्या तुम आए?"]

def test_abbreviations_and_decimals():
    assert len(split_sentences("Dr. Sharma came. He paid 3.5 rupees.")) == 2
    assert len(split_sentences("श्री. राम आए। वे बैठे।")) == 2

def test_dialogue_kept_together():
    s = split_sentences('उसने कहा, “रुको। मत जाओ।” फिर वह चुप हो गया।')
    assert len(s) == 2 and s[0].endswith("”")

def test_chunk_size_words_intact():
    text = " ".join(["नमस्ते"] * 100) + "।"
    chunks = chunk_text(text, 60)
    assert all(len(c.text) <= 60 for c in chunks)
    assert " ".join(c.text for c in chunks).replace("।", "").split() == ["नमस्ते"] * 100

def test_paragraph_pause_and_long_word():
    ch = chunk_text("एक।\n\nदो।", 100)
    assert [c.pause_after for c in ch] == ["paragraph", "paragraph"]
    assert chunk_text("x" * 500, 100)[0].text == "x" * 500  # never break a word

def test_empty():
    assert chunk_text("  \n ", 100) == []
