"""Roman Hindi (Hinglish) -> Devanagari so a Hindi voice can read it.
Strategy: (1) dictionary of common Hinglish words + English loanwords (accurate),
(2) rule-based phonetic fallback (approximate), (3) ALL-CAPS short words are spelled letter by letter.
KNOWN LIMITS: unknown names/English words may be mispronounced (e.g. 'Rahul' -> add it to the
pronunciation dictionary). Devanagari text and punctuation are never touched."""
from __future__ import annotations
import re

_DICT = """
main=मैं mai=मैं mein=में mei=में hai=है hain=हैं ho=हो hoon=हूँ hun=हूँ tha=था thi=थी the=थे hoga=होगा hogi=होगी honge=होंगे
kya=क्या kyun=क्यों kyu=क्यों kyon=क्यों kaise=कैसे kaisa=कैसा kaisi=कैसी kab=कब kahan=कहाँ kaha=कहा kaun=कौन kis=किस kisi=किसी
kuch=कुछ koi=कोई kitna=कितना kitni=कितनी kitne=कितने nahi=नहीं nahin=नहीं na=ना haan=हाँ ji=जी accha=अच्छा acha=अच्छा achha=अच्छा
achchha=अच्छा bahut=बहुत bohot=बहुत bahot=बहुत bhi=भी hi=ही to=तो toh=तो par=पर pe=पे lekin=लेकिन magar=मगर aur=और ya=या ki=कि
jo=जो jab=जब tab=तब agar=अगर isliye=इसलिए kyunki=क्योंकि kyuki=क्योंकि phir=फिर fir=फिर abhi=अभी ab=अब aaj=आज kal=कल parso=परसों
raat=रात din=दिन subah=सुबह shaam=शाम mera=मेरा meri=मेरी mere=मेरे tera=तेरा teri=तेरी tere=तेरे tumhara=तुम्हारा tumhari=तुम्हारी
tumhare=तुम्हारे hamara=हमारा hamari=हमारी hamare=हमारे uska=उसका uski=उसकी uske=उसके unka=उनका apna=अपना apni=अपनी apne=अपने
aapka=आपका aapki=आपकी aapke=आपके tum=तुम tu=तू tujhe=तुझे mujhe=मुझे hum=हम humein=हमें hamein=हमें aap=आप woh=वो wo=वो vo=वो
yeh=ये ye=ये yah=यह is=इस us=उस un=उन yahan=यहाँ yaha=यहाँ wahan=वहाँ waha=वहाँ idhar=इधर udhar=उधर se=से ko=को ka=का ke=के
tak=तक liye=लिए saath=साथ sath=साथ bina=बिना baad=बाद pehle=पहले pahle=पहले andar=अंदर bahar=बाहर upar=ऊपर neeche=नीचे
karna=करना kar=कर karo=करो karta=करता karti=करती karte=करते kiya=किया kiye=किए karenge=करेंगे karunga=करूँगा karungi=करूँगी
ja=जा jao=जाओ jana=जाना jaana=जाना gaya=गया gayi=गयी gaye=गए jaa=जा jata=जाता jati=जाती jate=जाते jaunga=जाऊँगा
aa=आ aao=आओ aana=आना aane=आने aaya=आया aayi=आयी aaye=आए aata=आता aati=आती de=दे do=दो dena=देना diya=दिया di=दी
dekho=देखो dekhna=देखना dekha=देखा dekhta=देखता le=ले lo=लो lena=लेना liya=लिया bol=बोल bolo=बोलो bolna=बोलना bola=बोला
sun=सुन suno=सुनो sunna=सुनना suna=सुना samajh=समझ samjha=समझा samajhna=समझना chal=चल chalo=चलो chalna=चलना chalta=चलता
ruk=रुक ruko=रुको bata=बता batao=बताओ batana=बताना bataya=बताया pata=पता lag=लग laga=लगा lagta=लगता lagti=लगती lagi=लगी
mil=मिल mila=मिला mili=मिली milte=मिलते milna=मिलना chahiye=चाहिए chahta=चाहता chahti=चाहती chahte=चाहते sakta=सकता
sakti=सकती sakte=सकते raha=रहा rahi=रही rahe=रहे rahta=रहता wala=वाला wali=वाली wale=वाले sab=सब sabko=सबको sabhi=सभी
har=हर ek=एक teen=तीन char=चार paanch=पाँच log=लोग aadmi=आदमी ladka=लड़का ladki=लड़की bachcha=बच्चा bacche=बच्चे dost=दोस्त
yaar=यार bhai=भाई behen=बहन bahan=बहन maa=माँ mummy=मम्मी papa=पापा ghar=घर paani=पानी pani=पानी khana=खाना khaana=खाना
chai=चाय paisa=पैसा paise=पैसे kaam=काम kam=कम zyada=ज़्यादा jyada=ज़्यादा thoda=थोड़ा thodi=थोड़ी bada=बड़ा badi=बड़ी
bade=बड़े chhota=छोटा naya=नया nayi=नयी purana=पुराना bura=बुरा sahi=सही galat=गलत sach=सच jhooth=झूठ mushkil=मुश्किल
aasan=आसान pyaar=प्यार pyar=प्यार dil=दिल zindagi=ज़िंदगी duniya=दुनिया waqt=वक़्त samay=समय kahani=कहानी baat=बात
baatein=बातें dar=डर darr=डर khushi=खुशी gussa=गुस्सा bhagwan=भगवान ram=राम krishna=कृष्ण arjun=अर्जुन ajeeb=अजीब
nikla=निकला nikal=निकल amber=अंबर hindi=हिंदी
ok=ओके okay=ओके hello=हेलो bye=बाय sorry=सॉरी please=प्लीज़ thanks=थैंक्स thank=थैंक you=यू phone=फ़ोन mobile=मोबाइल
video=वीडियो audio=ऑडियो voice=वॉइस app=ऐप application=एप्लीकेशन software=सॉफ़्टवेयर computer=कंप्यूटर laptop=लैपटॉप
internet=इंटरनेट wifi=वाईफ़ाई whatsapp=व्हाट्सऐप youtube=यूट्यूब instagram=इंस्टाग्राम facebook=फ़ेसबुक google=गूगल
office=ऑफ़िस school=स्कूल college=कॉलेज class=क्लास teacher=टीचर student=स्टूडेंट exam=एग्ज़ाम result=रिज़ल्ट time=टाइम
date=डेट night=नाइट morning=मॉर्निंग friend=फ़्रेंड family=फ़ैमिली boss=बॉस sir=सर madam=मैडम problem=प्रॉब्लम
solution=सॉल्यूशन idea=आइडिया plan=प्लान project=प्रोजेक्ट job=जॉब work=वर्क business=बिज़नेस love=लव life=लाइफ़ movie=मूवी
film=फ़िल्म song=सॉन्ग game=गेम party=पार्टी birthday=बर्थडे car=कार bike=बाइक bus=बस train=ट्रेन road=रोड city=सिटी
doctor=डॉक्टर hospital=हॉस्पिटल police=पुलिस message=मैसेज call=कॉल number=नंबर free=फ़्री super=सुपर fast=फ़ास्ट
story=स्टोरी horror=हॉरर channel=चैनल subscribe=सब्सक्राइब like=लाइक share=शेयर comment=कमेंट important=इम्पॉर्टेंट
english=इंग्लिश hinglish=हिंग्लिश welcome=वेलकम good=गुड happy=हैप्पी sad=सैड nice=नाइस cool=कूल best=बेस्ट great=ग्रेट
naam=नाम nizamuddin=निज़ामुद्दीन nizam=निज़ाम rahul=राहुल rohit=रोहित amit=अमित sumit=सुमित ankit=अंकित ankita=अंकिता rohan=रोहन
vikas=विकास vishal=विशाल suresh=सुरेश ramesh=रमेश mahesh=महेश dinesh=दिनेश ajay=अजय vijay=विजय sanjay=संजय manoj=मनोज deepak=दीपक
pooja=पूजा puja=पूजा priya=प्रिया neha=नेहा sneha=स्नेहा anjali=अंजलि sunita=सुनीता kavita=कविता ravi=रवि raj=राज shyam=श्याम
sita=सीता radha=राधा hanuman=हनुमान shiva=शिव ganesh=गणेश mohammad=मोहम्मद muhammad=मुहम्मद mohd=मोहम्मद ahmed=अहमद ali=अली
imran=इमरान salman=सलमान aamir=आमिर amir=अमीर faizan=फ़ैज़ान irfan=इरफ़ान shahrukh=शाहरुख़ khan=ख़ान sharma=शर्मा verma=वर्मा
gupta=गुप्ता singh=सिंह kumar=कुमार yadav=यादव delhi=दिल्ली mumbai=मुंबई india=इंडिया bharat=भारत ghaziabad=गाज़ियाबाद
"""
_h, _rest = _DICT.split("ok=ओके", 1); _rest = "ok=ओके" + _rest
_e, _n = _rest.split("naam=नाम", 1); _n = "naam=नाम" + _n
def _parse(t): return dict(x.split("=", 1) for x in t.split())
HINDI_DICT, ENGLISH_DICT, NAMES_DICT = _parse(_h), _parse(_e), _parse(_n)
DICT = {**ENGLISH_DICT, **HINDI_DICT, **NAMES_DICT}

LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "ए बी सी डी ई एफ़ जी एच आई जे के एल एम एन ओ पी क्यू आर एस टी यू वी डब्ल्यू एक्स वाई ज़ेड".split()))

CONS_MULTI = {"chh": "छ", "ch": "च", "kh": "ख", "gh": "घ", "jh": "झ", "th": "थ", "dh": "ध",
              "ph": "फ", "bh": "भ", "sh": "श", "ck": "क"}
CONS_ONE = dict(k="क", g="ग", j="ज", t="त", d="द", n="न", p="प", b="ब", m="म", y="य", r="र", l="ल",
                v="व", w="व", s="स", h="ह", z="ज़", f="फ़", q="क़", x="क्स")
VOW_MULTI = {"aa": "aa", "ee": "ee", "ii": "ee", "oo": "oo", "uu": "oo", "ai": "ai", "au": "au", "ei": "e"}
IND = {"a": "अ", "aa": "आ", "i": "इ", "ee": "ई", "u": "उ", "oo": "ऊ", "e": "ए", "ai": "ऐ", "o": "ओ", "au": "औ"}
MATRA = {"a": "", "aa": "ा", "i": "ि", "ee": "ी", "u": "ु", "oo": "ू", "e": "े", "ai": "ै", "o": "ो", "au": "ौ"}
CONJ = {("s", "t"), ("s", "k"), ("s", "p"), ("s", "m"), ("s", "n"), ("k", "t"), ("p", "t")}


def _tokens(w: str):
    out, i = [], 0
    while i < len(w):
        c = w[i]
        if c == "c":  # c: soft before e/i, else k; 'ch' handled below
            if w[i:i + 3] == "chh": out.append(("c", "chh", "छ")); i += 3; continue
            if w[i:i + 2] == "ch": out.append(("c", "ch", "च")); i += 2; continue
            if w[i:i + 2] == "ck": out.append(("c", "k", "क")); i += 2; continue
            out.append(("c", "s" if w[i + 1:i + 2] in ("e", "i", "y") else "k",
                        "स" if w[i + 1:i + 2] in ("e", "i", "y") else "क")); i += 1; continue
        for L in (3, 2):
            if w[i:i + L] in CONS_MULTI:
                out.append(("c", w[i:i + L], CONS_MULTI[w[i:i + L]])); i += L; break
        else:
            if w[i:i + 2] in VOW_MULTI: out.append(("v", VOW_MULTI[w[i:i + 2]], None)); i += 2
            elif c in "aeiou": out.append(("v", c, None)); i += 1
            elif c in CONS_ONE: out.append(("c", c, CONS_ONE[c])); i += 1
            else: i += 1  # unknown char: drop
    return out


def _rule_word(w: str) -> str:
    toks = _tokens(w); out: list[str] = []; prev = None; prev_r = ""
    for i, (kind, rom, dev) in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else None; last = i == len(toks) - 1
        if kind == "c":
            if (rom in ("n", "m") and prev == "v" and nxt and nxt[0] == "c"
                    and nxt[1] not in ("y", "v", "r", "h", "n", "m", "w")):
                out.append("ं"); prev = "n"; continue  # anusvara: karenge -> करेंगे
            if prev == "c" and (rom in ("y", "r", "v", "w") or (prev_r, rom) in CONJ or prev_r == rom):
                out.append("्")
            out.append(dev); prev, prev_r = "c", rom
        else:
            if prev == "c":
                m = "ा" if (rom == "a" and last) else "ी" if (rom == "i" and last) else MATRA[rom]
                out.append(m)
            else:
                out.append(IND[rom])
            prev = "v"
    return "".join(out)


def word_to_devanagari(word: str) -> str:
    lw = word.lower()
    if lw in DICT: return DICT[lw]
    if word.isupper() and 2 <= len(word) <= 6: return " ".join(LETTERS[c] for c in word)  # AI, USA
    return _rule_word(lw)


def romanize_to_devanagari(text: str) -> str:
    return re.sub(r"[A-Za-z]+", lambda m: word_to_devanagari(m.group(0)), text)


# ---- mixed Hindi + English voices -------------------------------------------------
LATIN = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
AMBIG = {"is", "us", "un", "to", "do", "the", "hi", "main", "par", "pe"}   # real English words too
HAS_WORD = re.compile(r"[\w\u0900-\u097F]")


def split_runs(text: str) -> list[tuple[str, str]]:
    """Split into [("hi", text), ("en", text), ...]. Known Roman-Hindi words/names become Devanagari
    (Hindi run); other Latin words go to the English voice. Ambiguous words (is, to, do, the...)
    stay English when they sit next to an English word."""
    toks = [(m.start(), m.end(), m.group(0)) for m in LATIN.finditer(text)]
    lang = []
    for _, _, w in toks:
        lw = w.lower()
        lang.append("hi" if (lw in HINDI_DICT or lw in NAMES_DICT) and lw not in AMBIG else
                    "amb" if lw in AMBIG and lw in HINDI_DICT else "en")
    def adjacent(i, j):
        return 0 <= j < len(toks) and not re.search(r"[^\s]", text[min(toks[i][1], toks[j][1]):max(toks[i][0], toks[j][0])])
    for i, l in enumerate(lang):
        if l == "amb":
            near_en = any(adjacent(i, j) and lang[j] == "en" for j in (i - 1, i + 1))
            lang[i] = "en" if near_en else "hi"
    runs: list[tuple[str, str]] = []
    def add(l, t):
        if not t: return
        if runs and runs[-1][0] == l: runs[-1] = (l, runs[-1][1] + t)
        else: runs.append((l, t))
    pos = 0
    for (a, b, w), l in zip(toks, lang):
        gap = text[pos:a]
        keep_en = (l == "en" and runs and runs[-1][0] == "en" and not HAS_WORD.search(gap)
                   and not re.search(r"[.!?।,;:]", gap))
        add("en" if keep_en else "hi", gap)
        add(l, w if l == "en" else DICT.get(w.lower(), word_to_devanagari(w)))
        pos = b
    add("hi", text[pos:])
    out: list[tuple[str, str]] = []   # silent (punctuation-only) runs join the previous run
    for l, t in runs:
        if out and not HAS_WORD.search(t): out[-1] = (out[-1][0], out[-1][1] + t)
        else: out.append((l, t))
    if len(out) > 1 and not HAS_WORD.search(out[0][1]): out[1] = (out[1][0], out[0][1] + out[1][1]); out.pop(0)
    return out
