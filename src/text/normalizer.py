"""Text normalization for Hindi / English / Hinglish. Devanagari-safe:
only NFC normalization is applied (never strips ZWJ/ZWNJ or matras)."""
from __future__ import annotations
import re, unicodedata
from dataclasses import dataclass

HI = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
      "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस "
      "छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस "
      "उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ "
      "छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी "
      "अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे "
      "चौरानवे पंचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
assert len(HI) == 100

EN_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
           "sixteen seventeen eighteen nineteen").split()
EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()

HI_MONTHS = "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()
EN_MONTHS = ("January February March April May June July August September October "
             "November December").split()
UNITS = {"km": ("किलोमीटर", "kilometers"), "kg": ("किलोग्राम", "kilograms"),
         "cm": ("सेंटीमीटर", "centimeters"), "m": ("मीटर", "meters"),
         "%": ("प्रतिशत", "percent"), "°C": ("डिग्री सेल्सियस", "degrees Celsius")}


def hi_int(n: int) -> str:
    if n < 100: return HI[n]
    if n < 1000:
        h, r = divmod(n, 100); return HI[h] + " सौ" + (" " + hi_int(r) if r else "")
    if n < 100000:
        t, r = divmod(n, 1000); return hi_int(t) + " हज़ार" + (" " + hi_int(r) if r else "")
    if n < 10**7:
        l, r = divmod(n, 10**5); return hi_int(l) + " लाख" + (" " + hi_int(r) if r else "")
    c, r = divmod(n, 10**7); return hi_int(c) + " करोड़" + (" " + hi_int(r) if r else "")


def en_int(n: int) -> str:
    if n < 20: return EN_ONES[n]
    if n < 100:
        t, r = divmod(n, 10); return EN_TENS[t] + ("-" + EN_ONES[r] if r else "")
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            q, r = divmod(n, size); return en_int(q) + " " + name + (" " + en_int(r) if r else "")
    raise ValueError(n)


def number_to_words(s: str, lang: str = "hi") -> str:
    s = s.replace(",", "")
    words = HI if lang == "hi" else EN_ONES
    def digits(d: str) -> str: return " ".join(words[int(c)] for c in d)
    if "." in s:
        a, b = s.split(".", 1)
        return number_to_words(a or "0", lang) + (" दशमलव " if lang == "hi" else " point ") + digits(b)
    if len(s) >= 12 or (len(s) >= 8 and s.startswith("0")) or (len(s) > 1 and s.startswith("0")):
        return digits(s)  # phone numbers, codes, huge values: digit by digit
    n = int(s)
    return hi_int(n) if lang == "hi" else en_int(n)


@dataclass
class NormalizeOptions:
    mode: str = "normalize"      # "normalize" | "preserve"
    lang: str = "hi"             # "hi" | "en" | "hinglish"
    urls: str = "skip"           # "skip" | "say"
    emojis: str = "skip"         # "skip" (description conversion not implemented)
    year_style: str = "number"   # "number" | "digits"


_NUM = r"\d[\d,]*(?:\.\d+)?"
RE_URL = re.compile(r"https?://\S+|www\.\S+")
RE_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")
RE_INR = re.compile(r"(?:₹|\bRs\.?|\bINR)\s?(" + _NUM + ")")
RE_USD = re.compile(r"\$\s?(" + _NUM + ")")
RE_UNIT = re.compile("(" + _NUM + r")\s?(km|kg|cm|m|%|°C)(?![A-Za-z])")
RE_DATE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
RE_TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")
RE_YEAR = re.compile(r"\b(1[89]\d\d|20\d\d)\b")
RE_NUM = re.compile(_NUM)
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize(text: str, opts: NormalizeOptions | None = None) -> str:
    o = opts or NormalizeOptions()
    t = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[ \t]+", " ", t)
    if o.mode == "preserve":
        return t.strip()
    L = "hi" if o.lang == "hi" else "en"
    t = t.translate(DEV_DIGITS)
    t = RE_URL.sub(" " if o.urls == "skip" else (" लिंक " if L == "hi" else " link "), t)
    t = RE_EMOJI.sub("", t)
    cur = ("रुपये", "rupees"); usd = ("डॉलर", "dollars")
    i = 0 if L == "hi" else 1
    t = RE_INR.sub(lambda m: f"{number_to_words(m.group(1), L)} {cur[i]}", t)
    t = RE_USD.sub(lambda m: f"{number_to_words(m.group(1), L)} {usd[i]}", t)
    t = RE_UNIT.sub(lambda m: f"{number_to_words(m.group(1), L)} {UNITS[m.group(2)][i]}", t)

    def date(m):
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (1 <= d <= 31 and 1 <= mo <= 12): return m.group(0)
        names = HI_MONTHS if L == "hi" else EN_MONTHS
        return f"{number_to_words(str(d), L)} {names[mo - 1]} {number_to_words(y, L)}"
    t = RE_DATE.sub(date, t)

    def clock(m):
        h, mi = int(m.group(1)), int(m.group(2))
        if h > 24 or mi > 59: return m.group(0)
        hw = number_to_words(str(h), L)
        if L == "hi":
            return f"{hw} बजे" if mi == 0 else f"{hw} बजकर {number_to_words(str(mi), L)} मिनट"
        return f"{hw} o'clock" if mi == 0 else f"{hw} " + (f"oh {en_int(mi)}" if mi < 10 else en_int(mi))
    t = RE_TIME.sub(clock, t)
    if o.year_style == "digits":
        t = RE_YEAR.sub(lambda m: " ".join((HI if L == "hi" else EN_ONES)[int(c)] for c in m.group(1)), t)
    t = RE_NUM.sub(lambda m: number_to_words(m.group(0), L), t)
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()
