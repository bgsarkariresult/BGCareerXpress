"""तस्वीर वाली स्लाइड-PDF (जैसे Jeet Rana Current Affairs): हर स्लाइड एक तस्वीर।

ढाँचा: "Q- ..." वाली स्लाइड (प्रश्न + A) B) C) D)) के ठीक बाद "Answer: B) ..." वाली स्लाइड (उत्तर + व्याख्या)।
उत्तर छपे हुए टेक्स्ट से आता है, हाथ के गोले से नहीं।
"""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import sh  # noqa: E402

DEV = re.compile(r"[\u0900-\u097F]")
Q_START = re.compile(r"^\W{0,3}[QqOo०]\s*[-–—.:]\s*")
OPT = re.compile(r"^\W{0,3}([A-Da-d])\s*[)\]}।.]\s*(.+)$")
ANS = re.compile(r"Ans\w*\s*[:\-–]?\s*\W{0,3}([A-Da-d])\s*[)\].]", re.I)
_cache = {}


def _doc(pdf):
    import fitz
    if str(pdf) not in _cache:
        _cache[str(pdf)] = fitz.open(str(pdf))
    return _cache[str(pdf)]


def is_image_deck(pdf):
    """चौड़े (स्लाइड) पन्ने और text लगभग नहीं -> True"""
    try:
        doc = _doc(pdf)
        n = len(doc)
        if n < 4:
            return False
        r = doc[0].rect
        if r.width / r.height < 1.4:
            return False
        probe = [i for i in (2, 5, 9, 14, 19, 27) if i < n]
        return all(len(doc[i].get_text().strip()) < 40 for i in probe)
    except Exception:  # noqa: BLE001
        return False


def _remove_ink(img):
    """हाथ से बनी नीली/हरी स्याही (गोले, रेखाएँ) सफ़ेद करो; काले और लाल छपे अक्षर रहते हैं"""
    import numpy as np
    from PIL import Image
    im = Image.open(img).convert("RGB")
    a = np.asarray(im).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    ink = ((b - r > 30) & (b > g - 10)) | ((g - r > 25) & (g > b + 10))
    a[ink] = 255
    Image.fromarray(a.astype("uint8")).save(img)


def slide_text(pdf, page, work):
    out = work / f"deck_{page}.txt"
    if out.exists():
        return out.read_text(encoding="utf-8")
    base = work / f"deck_{page}"
    sh(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "170", "-png", "-singlefile", str(pdf), str(base)])
    img = str(base) + ".png"
    _remove_ink(img)
    # बायाँ 'JEET RANA' पट्टा और ऊपर का शीर्ष हटाओ
    sh(["convert", img, "-gravity", "NorthWest", "-crop", "93%x83%+7%+17%", "+repage", img])
    tess = ["--tessdata-dir", os.environ["APNA_TESSDATA"]] if os.environ.get("APNA_TESSDATA") else []
    text = sh(["tesseract", img, "-", "-l", "hin+eng", "--psm", "6"] + tess)
    out.write_text(text, encoding="utf-8")
    try:
        os.remove(img)
    except OSError:
        pass
    return text


def _clean(t):
    t = re.sub(r"[^\w\s\u0900-\u097F/.,:;?!()%&'\"₹+\-–—=°]", " ", t)
    return re.sub(r"\s+", " ", t).strip(" -–—.")


def _hin_words(t):
    """हिंदी वाक्य से अंग्रेज़ी शोर-शब्द हटाओ (अंक/हिंदी शब्द/चिह्न रखो)"""
    keep = []
    for w in t.split():
        if DEV.search(w) or re.fullmatch(r"[\d.,:%/()₹+\-–?।]+", w) or re.fullmatch(r"\d+[A-Za-z]{1,3}", w) or w in ("3D", "CNG", "AI"):
            keep.append(w)
    return " ".join(keep)


def _opt_text(t):
    """विकल्प पंक्ति (शोर + 'B)' निशान + हिंदी / English) -> हिंदी भाग"""
    t = t.strip()
    m = re.search(r"(?:^|\s|[-_.=])[A-Da-d0-9८oO]{1,2}\s*[)\]]", t[:28])
    if m:
        t = t[m.end():]
    else:                                              # निशान नहीं पढ़ा: शुरू के 1-2 अक्षर के शोर-शब्द हटाओ
        t = re.sub(r"^(?:\S{1,2}\s*[-_=.~]*\s+)+(?=\S{3,})", "", t)
    t = t.split("/")[0] if DEV.search(t.split("/")[0]) else t
    t = _clean(t)
    return _hin_words(t) if DEV.search(t) else t


def _hindi_part(t):
    """'आईआईटी दिल्ली / IIT Delhi' -> 'आईआईटी दिल्ली' (हिंदी हो तो), वरना पूरा"""
    t = _clean(t)
    if DEV.search(t) and "/" in t:
        left = t.split("/")[0].strip()
        if DEV.search(left):
            return left
    return t


OPT_LINE = re.compile(r"^\W{0,3}([A-Za-z0-9\u0966-\u096F\u0900-\u0903]{1,2})\s*[)\]}]\s*(.+)$")


def parse_question(text):
    """स्लाइड का OCR -> {'q','opts'} या None। विकल्प-अक्षर OCR में बिगड़ते हैं (B->8, C->८), इसलिए क्रम से 4 पंक्तियाँ।"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if any(ANS.search(ln) for ln in lines[:6]):
        return None                                   # यह उत्तर वाली स्लाइड है
    opt_idx = [i for i, ln in enumerate(lines)
               if OPT_LINE.match(ln) or (" / " in ln and DEV.search(ln.split("/")[0]) and len(ln) > 8)]
    # लगातार 4 विकल्प-पंक्तियाँ (बीच में शोर की एक पंक्ति चल जाए)
    run = None
    for k in range(len(opt_idx) - 3):
        w = opt_idx[k:k + 4]
        if w[-1] - w[0] <= 7:
            run = w
            break
    if not run:
        return None
    first = run[0]
    stem_lines = [ln for ln in lines[:first] if not re.match(r"^\W*Railway\s+Current", ln)]
    qi = next((i for i, ln in enumerate(stem_lines) if re.match(r"^\W{0,3}[QqOo०]\b", ln) or Q_START.match(ln)), None)
    if qi is None:
        qi = next((i for i, ln in enumerate(stem_lines) if DEV.search(ln)), None)   # Q- पढ़ने में चूका
    if qi is None:
        return None
    stem = stem_lines[qi:]
    stem[0] = re.sub(r"^\W{0,3}[QqOo०]\s*[-–—.:]?\s*", "", stem[0])
    q_lines = [s_ for s_ in stem if DEV.search(s_)] or stem
    q = _clean(_hin_words(_clean(" ".join(q_lines)))) if any(DEV.search(x) for x in q_lines) else _clean(" ".join(q_lines))
    q = re.sub(r"^(?:\S{1,2}\s+)+(?=\S{3,})", "", q)           # शुरू के '4', 'व', '५5' जैसे शोर
    if "?" in q:
        q = q[:q.index("?") + 1]
    q = q[:230]
    o = [_opt_text(lines[i]) for i in run]
    if len(q) < 8 or not all(o):
        return None
    return {"q": q, "opts": o, "weak": _weak(q, o)}


def _weak(q, o):
    """शक की बातें: प्रश्न बिना '?' के छोटा, विकल्प बहुत छोटे/टूटे -> AI से जाँच"""
    bad = []
    if not q.rstrip().endswith("?"):
        bad.append("प्रश्न अधूरा लगता है")
    for x in o:
        letters = re.findall(r"[\u0900-\u097Fa-zA-Z0-9]", x)
        if len(letters) < 3 or len(x) > 60:
            bad.append("विकल्प टूटा लगता है")
            break
    if len(set(o)) < 4:
        bad.append("विकल्प दोहराए गए")
    return "; ".join(bad)


LETTER_FIX = {"a": 0, "b": 1, "c": 2, "d": 3, "8": 1, "6": 1, "0": 3, "o": 3, "८": 2, "c": 2}


def parse_answer(text):
    """उत्तर वाली स्लाइड -> (अक्षर 0-3 या None, उत्तर का हिंदी टेक्स्ट, व्याख्या) या None"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for i, ln in enumerate(lines[:6]):
        m = re.search(r"Ans\w*\s*[:\-–]?\s*\W{0,3}([A-Da-d8602८oO])\s*[)\].]\s*(.*)", ln, re.I)
        if m:
            letter = LETTER_FIX.get(m.group(1).lower())
            atext = _opt_text(m.group(2))
            exp = []
            for e in lines[i + 1:]:
                if DEV.search(e):
                    t = _clean(_hin_words(_clean(re.sub(r"^\W+", "", e))))
                    if len(t) > 12:
                        exp.append(t)
            return letter, atext, " ".join(exp)[:380]
    return None


def _sim(a, b):
    import difflib
    return difflib.SequenceMatcher(None, a, b).ratio()


def extract_page(pdf, page, work, total):
    """स्लाइड page -> सवाल dict की सूची (प्रश्न-स्लाइड हो और अगली स्लाइड में उत्तर मिले तो)"""
    qd = parse_question(slide_text(pdf, page, work))
    if not qd:
        return [], []
    ans = None
    for nxt in (page + 1, page + 2):
        if nxt > total:
            break
        ans = parse_answer(slide_text(pdf, nxt, work))
        if ans:
            break
    q = {"num": None, "page": page, "q": qd["q"], "opts": qd["opts"], "ans": None, "exp": "", "doubt": ""}
    if not ans:
        return [], [{**q, "doubt": "उत्तर वाली स्लाइड नहीं मिली"}]
    letter, atext, exp = ans
    sims = [_sim(atext, o) for o in qd["opts"]]
    best = max(range(4), key=lambda i: sims[i])
    if sims[best] >= 0.6 and sorted(sims)[-2] < sims[best] - 0.15:      # छपा उत्तर-शब्द विकल्पों से साफ़ मिलता है
        q["ans"] = best
    elif letter is not None:
        q["ans"] = letter
    else:
        return [], [{**q, "doubt": "उत्तर का अक्षर पक्का नहीं"}]
    q["exp"] = exp
    if atext and len(atext) >= 3 and (sims[q["ans"]] < 0.8 or len(qd["opts"][q["ans"]]) < 3):
        q["opts"][q["ans"]] = atext                     # सही विकल्प का साफ़ छपा रूप उत्तर-स्लाइड से
    if qd.get("weak"):
        return [], [{**q, "doubt": qd["weak"]}]
    return [q], []


if __name__ == "__main__":
    import json
    pdf, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    work = Path("/tmp/deckwork")
    work.mkdir(exist_ok=True)
    total = len(_doc(pdf))
    print("image deck:", is_image_deck(pdf), "pages", total)
    g = h = 0
    for p in range(a, b + 1):
        good, held = extract_page(pdf, p, work, total)
        g += len(good)
        h += len(held)
        for q in good + held:
            print(p, json.dumps(q, ensure_ascii=False)[:520])
    print("साफ़", g, "रुके", h)
