#!/usr/bin/env python3
"""किताब के OCR text से MCQ निकालना (सिर्फ़ text पर काम, कोई बाहरी tool नहीं)।

OCR में विकल्प के अक्षर अक्सर गलत पढ़े जाते हैं ((c) -> (०)), इसलिए विकल्प क्रम से पहचाने जाते हैं।
उत्तर का अक्षर साफ़ a-d न हो तो सवाल "शक वाला" माना जाता है — अंदाज़ा नहीं लगाया जाता।
"""
import difflib
import re

from parse_quiz import parse

DEV = re.compile(r"[ऀ-ॿ]")
QSTART = re.compile(r"^\s*(?:(\d{1,3}|L)\s*[.)]|Q\s*[\-.:)])(?!\d)\s*")
MARK = re.compile(r"\(\s*[^\s()]{1,2}\s*\)")
ANS = re.compile(r"Ans(?:wer)?\s*[.:]?\s*\(\s*([^()]{0,3}?)\s*\)\s*:?|सही\s*उत्तर\s*[:\-]?\s*\(?\s*([A-Da-d])\s*\)?")
EXP = re.compile(r"(?:व्याख्या|Explanation)\s*[:\-–—]+")
EXAM = re.compile(r"RRB|Shift|\d{1,2}/\d{1,2}/\d{4}")
FOOT = re.compile(r"YCT|click here|search on TG|-@", re.I)          # पन्ने के ऊपर-नीचे की छपी पंक्तियाँ


def drop_noise(text):
    """विकल्प/व्याख्या के बीच आई परीक्षा-नाम और पन्ने की पंक्तियाँ हटाएँ (text layer में ये बीच में आ जाती हैं)।"""
    return "\n".join(ln for ln in text.split("\n") if not (EXAM.search(ln) or FOOT.search(ln)))
PLAIN = re.compile(r"[A-Za-z][A-Za-z .,\-]{2,}|\d{1,6}")           # बिना हिंदी वाला भरोसेमंद विकल्प
FORMULA = re.compile(r"[»«#^{}\\=]|\d\s*[x×]\s*\d")                 # OCR घात/सूत्र बिगाड़ देता है


def one_line(t):
    return re.sub(r"\s+", " ", t).strip(" •*»|_\"'-–—")


TAG = re.compile(r"[\s(_\[]*\b(?:RRB|RPF|SSC|UPSC)\b.{0,60}?\d{1,2}/\d{1,2}/\d{4}(?:\s*\(\s*Shift[^)]*\))?[\s)\]]*")
JUNK = re.compile(r"CLICK|\|")


def clean_question(text):
    """प्रश्न के साथ चिपका परीक्षा का नाम और आख़िर का बचा शब्द हटाएँ (वरना आवाज़ में बोला जाता है)।"""
    text = one_line(TAG.sub(" ", text))
    return re.sub(r"\?\s+\S{1,6}$", "?", text)


def stray_latin(text):
    """हिंदी के बीच अधूरा अंग्रेज़ी शब्द (जैसे "fer फ्रेम") = OCR की गड़बड़"""
    bare = re.sub(r"\([^)]*\)", " ", text)
    return bool(DEV.search(bare) and re.search(r"(?<![A-Za-z])(?!rpm\b)[a-z]{3,}(?![A-Za-z])", bare))


def key_of(text):
    return re.sub(r"[\s।,.?!:;\"'“”‘’()\[\]\-–—_]+", "", text)


def ratio(a, b):
    return difflib.SequenceMatcher(None, key_of(a), key_of(b)).ratio()


def same_question(a, b):
    """दो बार आया एक ही प्रश्न? (एक OCR से और एक AI से हो तो वर्तनी का फ़र्क ज़्यादा चलता है)"""
    if a["ans"] != b["ans"] or ratio(" ".join(a["opts"]), " ".join(b["opts"])) < 0.85:
        return False
    short, long = sorted((key_of(a["q"]), key_of(b["q"])), key=len)
    if len(short) > 20 and short in long:
        return True
    mixed = bool(a.get("ai")) != bool(b.get("ai")) and a.get("page") == b.get("page")
    return ratio(a["q"], b["q"]) > (0.6 if mixed else 0.9)


def dedupe(questions):
    """दोहराए प्रश्न हटाएँ; AI वाला या छोटा (बिना कचरे वाला) रूप रखें।"""
    out = []
    for q in questions:
        k = next((i for i, u in enumerate(out) if same_question(u, q)), None)
        if k is None:
            out.append(q)
        elif (bool(q.get("ai")), -len(q["q"])) > (bool(out[k].get("ai")), -len(out[k]["q"])):
            out[k] = q
    return out


def hindi_only(text):
    """दोभाषी हिस्से से हिंदी रखें; पूरा अंग्रेज़ी हो तो वैसा ही रहने दें।"""
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if not DEV.search(text):
        return one_line(text)
    keep = [ln for ln in lines if DEV.search(ln) or len(re.findall(r"[A-Za-z]{2,}", ln)) < 4]
    out = one_line("\n".join(keep))
    left, sep, right = out.partition("/")
    if sep and DEV.search(right) and not DEV.search(left):
        return one_line(right)
    if sep and DEV.search(left) and not DEV.search(right):
        return one_line(left)
    return out


CROP = re.compile(r"^\s*[(C]\s*([abcd])o?\s*\)")
ANSWORD = re.compile(r"Ans\b[.:]?[ \t]*\S{0,5}")


def crop_letter(text):
    """सिर्फ़ उत्तर वाली कतरन का OCR -> a-d, पक्का न हो तो "?" """
    m = CROP.match(text)
    return m.group(1) if m else "?"


def set_answers(text, letters):
    """page के text के हर "Ans" पर कतरन से पढ़ा अक्षर लगाएँ (गिनती मिले तभी)।"""
    if len(ANSWORD.findall(text)) != len(letters):
        return text
    it = iter(letters)
    return ANSWORD.sub(lambda _: f"Ans. ({next(it)})", text)


STRAY_ANS = re.compile(r"(?m)^([ \t]*(?:\d{1,3}|L)[ \t]*[.)][ \t]*\n\s*)(Ans\. \([^)\n]*\)[ \t]*\n)")


def split_blocks(pages):
    """pages = [(page_no, text)] -> [(number|None, page_no, block_text)]"""
    blocks, cur = [], None
    for page, text in pages:
        text = STRAY_ANS.sub(r"\2\1", text)    # column OCR: अगला नंबर पिछले "Ans." से पहले आ जाता है
        for line in text.split("\n"):
            m = QSTART.match(line)
            # विकल्प पूरे होने से पहले का नंबर (व्याख्या की सूची आदि) नया सवाल नहीं
            if m:
                if cur:
                    blocks.append(cur)
                num = {"L": 1}.get(m.group(1)) or (int(m.group(1)) if m.group(1) else None)
                cur = [num, page, line[m.end():] + "\n"]
            elif cur:
                cur[2] += line + "\n"
    if cur:
        blocks.append(cur)
    out = []
    for b in blocks:
        if len(MARK.findall(b[2])) >= 2:
            out.append(b)
        elif out:                             # व्याख्या के अंदर की क्रमांक सूची
            out[-1][2] += b[2]
    return [tuple(b) for b in out]


def read_block(number, page, block):
    """एक block -> dict; "doubt" खाली हो तो सवाल साफ़ है।"""
    q = {"num": number, "page": page, "q": "", "opts": [], "ans": None, "exp": "", "doubt": ""}
    am = ANS.search(block)
    letter = (am.group(1) or am.group(2) or "").lower() if am else ""
    if letter in ("a", "b", "c", "d"):
        q["ans"] = "abcd".index(letter)
    marks = list(MARK.finditer(block))[:4]
    if len(marks) < 4:
        q["q"] = hindi_only(block[:marks[0].start()] if marks else block)
        q["doubt"] = "4 विकल्प नहीं मिले"
        return q
    stem = "\n".join(ln for ln in block[:marks[0].start()].split("\n") if not EXAM.search(ln))
    q["q"] = clean_question(hindi_only(stem))
    tail = block[marks[3].end():]
    cut = [m.start() for m in (EXP.search(tail), ANS.search(tail)) if m]
    last_end = marks[3].end() + (min(cut) if cut else len(tail))
    ends = [marks[1].start(), marks[2].start(), marks[3].start(), last_end]
    q["opts"] = [hindi_only(drop_noise(block[marks[i].end():ends[i]])) for i in range(4)]
    em = EXP.search(tail)
    if em:                                    # व्याख्या पहले, Ans. बाद में
        exp = tail[em.end():]
        a2 = ANS.search(exp)
        q["exp"] = hindi_only(drop_noise(exp[:a2.start()] if a2 else exp))
    elif am and am.start() >= marks[3].end():  # "Ans. (b) : व्याख्या"
        q["exp"] = hindi_only(drop_noise(block[am.end():]))
    if FORMULA.search(q["exp"]):
        q["exp"] = ""                         # गलत अंक पढ़कर सुनाने से अच्छा व्याख्या न हो
    if not q["q"] or not all(q["opts"]):
        q["doubt"] = "प्रश्न या विकल्प खाली"
    elif JUNK.search(q["q"]) or any(stray_latin(o) for o in q["opts"]):
        q["doubt"] = "OCR में कचरा/अधूरे शब्द"
    elif len(one_line(q["q"])) < 10 or "Ans" in q["q"] or any(
            MARK.search(o) and not PLAIN.search(o[:MARK.search(o).start()]) or "(d)" in o or "RRB" in o or "?" in o
            for o in q["opts"]):
        q["doubt"] = "प्रश्न और विकल्प खिसके हुए लगते हैं"
    elif max(len(o) for o in q["opts"]) > 150 or len(q["q"]) > 600:
        q["doubt"] = "हिस्से आपस में मिल गए लगते हैं"
    elif (len({o.lower() for o in q["opts"]}) < 4 or FORMULA.search(" ".join([q["q"], *q["opts"]]))
          or any(not DEV.search(o) and not PLAIN.fullmatch(o) for o in q["opts"])):
        q["doubt"] = "सूत्र/अंक शायद गलत पढ़े गए"
    elif q["ans"] is None:
        q["doubt"] = "उत्तर साफ़ नहीं पढ़ा गया"
    elif not to_text(q):
        q["doubt"] = "format जाँच में फेल"
    return q


def to_text(q, n=1):
    """queue वाला format। parse_quiz इसे वैसा ही न पढ़े तो व्याख्या हटाकर, फिर भी नहीं तो ""।"""
    if q["ans"] is None or len(q["opts"]) != 4:
        return ""
    for exp in (q["exp"], ""):
        exam = f"{q['exam']} प्रश्न: " if q.get("exam") else ""
        lines = [f"{n}. {exam}{q['q']}"] + [f"({c}) {o}" for c, o in zip("abcd", q["opts"])]
        lines.append(f"सही उत्तर: ({'abcd'[q['ans']]})")
        if exp:
            lines.append(f"व्याख्या: {exp}")
        text = "\n".join(lines) + "\n"
        got = parse(text)[1]
        if len(got) == 1 and got[0]["ans"] == q["ans"] and got[0]["opts"] == [one_line(o) for o in q["opts"]]:
            return text
    return ""
