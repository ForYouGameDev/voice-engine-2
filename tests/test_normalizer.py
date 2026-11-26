from src.text.normalizer import normalize, NormalizeOptions, hi_int, en_int, number_to_words

def test_hindi_numbers():
    assert hi_int(125) == "एक सौ पच्चीस"
    assert hi_int(2026) == "दो हज़ार छब्बीस"
    assert hi_int(125000) == "एक लाख पच्चीस हज़ार"
    assert hi_int(99) == "निन्यानवे" and hi_int(0) == "शून्य"

def test_english_numbers():
    assert en_int(125) == "one hundred twenty-five"
    assert en_int(2026) == "two thousand twenty-six"

def test_currency_units():
    assert normalize("₹500 मिले") == "पाँच सौ रुपये मिले"
    assert normalize("10 km दूर") == "दस किलोमीटर दूर"
    assert normalize("Rs. 50", NormalizeOptions(lang="en")) == "fifty rupees"
    assert normalize("5%") == "पाँच प्रतिशत"

def test_commas_decimals_phone():
    assert normalize("1,25,000") == "एक लाख पच्चीस हज़ार"
    assert normalize("3.5") == "तीन दशमलव पाँच"
    assert number_to_words("9876543210", "hi").split()[0] == "नौ"

def test_time_date():
    assert normalize("5:00") == "पाँच बजे"
    assert normalize("5:30") == "पाँच बजकर तीस मिनट"
    assert "जनवरी" in normalize("15/01/2026")
    bad = normalize("99/99/2026")  # invalid date is not turned into a month name
    assert "जनवरी" not in bad and "/" in bad

def test_devanagari_digits_and_integrity():
    assert normalize("१२५") == "एक सौ पच्चीस"
    s = "क़ाफ़ी अच्छा है। कृष्ण\u200d"
    assert normalize(s) == s  # nukta/ZWJ untouched

def test_urls_emoji_hinglish_preserve():
    assert "http" not in normalize("देखो https://x.com/a ठीक")
    assert normalize("अच्छा 😀 है") == "अच्छा है"
    assert normalize("Mujhe 5 aam chahiye", NormalizeOptions(lang="hinglish")) == "Mujhe five aam chahiye"
    assert normalize("मुझे 5  चाहिए", NormalizeOptions(mode="preserve")) == "मुझे 5 चाहिए"
