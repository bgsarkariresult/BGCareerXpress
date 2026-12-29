#!/usr/bin/env python3
"""Paste किया हुआ क्विज़ टेक्स्ट -> प्रश्नों की सूची।

GitHub Actions के text box में paste करने पर लाइनें (Enter) मिट सकती हैं, इसलिए यह parser
लाइनों पर नहीं, निशानों पर चलता है:  1.  /  (a) a) A) (क)  /  सही उत्तर: उत्तर:  /  व्याख्या:

हर प्रश्न का रूप:
    {"n": 1, "head": "", "q": "...", "opts": [4], "ans": 0-3, "exp": "" }

Usage (जाँच के लिए):  python scripts/parse_quiz.py file.txt
"""
import hashlib
import json
import re
import sys

DEV = "ऀ-ॿ"
LETTERS = [("a", "A", "क"), ("b", "B", "ख"), ("c", "C", "ग"), ("d", "D", "घ")]

ANS_RE = re.compile(r"(?:सही\s*उत्तर|सही\s*जवाब|उत्तर|जवाब|Correct\s*Answer|Answer|Ans)\s*(?:[:：]|[\-–](?=[\s(]))", re.I)
EXP_RE = re.compile(r"(?:व्याख्या|स्पष्टीकरण|Explanation|Solution|हल)\s*[:：\-–]", re.I)
Q_RE = re.compile(r"(?:प्रश्न|सवाल|Question|Q)\s*[:：\-–]", re.I)
# 4 अंक वाले प्रश्न नंबर भी (1000+), पर साल (1900-2099) को नंबर न मानें
NUM_RE = re.compile(r"(?<![\d.,/])(\d{1,3}|(?!19|20)\d{4})\s*[.)।]\s*(?!\d)")
OPTWORD_RE = re.compile(r"(?:विकल्प|Options?)\s*[:：\-–]?\s*$", re.I)


def _marker(i):
    lo, up, hi = LETTERS[i]
    return re.compile(
        rf"\(\s*(?:{lo}|{up}|{hi})\s*\)"                          # (a) (A) (क)
        rf"|(?<![A-Za-z]){lo}\s*\)|(?<![A-Za-z]){up}\s*\)"         # a)  A)
        rf"|(?<![{DEV}]){hi}\s*\)"                                # क)
    )


MARKERS = [_marker(i) for i in range(4)]


def clean(t):
    t = re.sub(r"^[\s*•\-–,;|]+", "", t)
    t = re.sub(r"[\s*•\-–,;|]+$", "", t)
    return re.sub(r"\s+", " ", t).strip()


def find_options(block):
    """block में a,b,c,d निशानों की आखिरी पूरी शृंखला -> (start, [(s,e),...])"""
    hits = [[(m.start(), m.end()) for m in MARKERS[i].finditer(block)] for i in range(4)]
    for a in reversed(hits[0]):
        chain, pos = [a], a[1]
        for i in (1, 2, 3):
            nxt = next((h for h in hits[i] if h[0] >= pos), None)
            if not nxt:
                break
            chain.append(nxt)
            pos = nxt[1]
        if len(chain) == 4:
            return chain
    return None


def answer_index(text, opts):
    m = re.match(r"\s*(?:\(\s*([a-dA-Dक-घ])\s*\)|([a-dA-Dक-घ])\s*[).]|([A-Da-d])(?![A-Za-z]))", text)
    if m:
        ch = next(g for g in m.groups() if g)
        for i, trio in enumerate(LETTERS):
            if ch in trio:
                return i
    t = clean(text).lower()
    if t:
        for i, o in enumerate(opts):
            ol = o.lower()
            if t == ol or (len(t) > 2 and (t in ol or ol in t)):
                return i
    return None


# "प्रश्न 1एलोरा..." — नंबर के बाद '.' न हो तब भी
QNUM_RE = re.compile(r"(?:प्रश्न|सवाल|Question)\s*(?:संख्या|क्रमांक|No\.?)?\s*(?=\d)", re.I)
# "(IB ACIO Grade-II 18/01/2024 (Shift-03))" जैसा परीक्षा का नाम
EXAM_RE = re.compile(r"\(\s*([^()]*\d{1,2}/\d{1,2}/\d{2,4}[^()]*(?:\([^()]*\))?)\s*\)")


def strip_markdown(text):
    """ChatGPT/Gemini जैसे जवाब से कॉपी किया टेक्स्ट (####, **, ---) -> सादा टेक्स्ट"""
    text = re.sub(r"-{3,}\s*(?:क्या आप|अगर आप|यदि आप).*$", " ", text)            # आख़िर की बातचीत
    text = re.sub(r"#{2,}\s*\**\s*(?:पेज|पृष्ठ|Page)\s*\d+\s*\**", " ", text)      # "### **पेज 5**"
    text = re.sub(r"\*{2,}|#{2,}|-{3,}", " ", text)
    text = re.sub(r"\*?\(\s*नोट\s*:[^()]*व्याख्या[^()]*(?:\([^()]*\))?[^()]*(?:पेज|मुद्रित)[^()]*\)\*?", " ", text)
    text = re.sub(r"(?:प्रश्न|Question)\s*\d+\s*\(\s*व्याख्या[^()]*\)", " ", text)       # अगले पेज पर बची व्याख्या
    text = text.replace("*", " ")                                                      # bullet / italic (लाइन मिटने पर "।*" भी)
    return re.sub(r"\s+", " ", text).strip()


def word_starts(text):
    """'प्रश्न 1', 'प्रश्न 2' ... क्रम से -> [(start, stem_start)]"""
    marks = list(QNUM_RE.finditer(text))
    if len(marks) < 2:
        return []
    # पहला नंबर 1 होना ज़रूरी नहीं (जैसे प्रश्न 28 से शुरू)
    d, d2 = (re.match(r"\d+", text[m.end():]).group() for m in marks[:2])
    n = next((int(d[:k]) for k in range(len(d), 0, -1) if d2.startswith(str(int(d[:k]) + 1))), int(d))
    found, pos = [], 0
    while True:
        hit = None
        for want in (n, n + 1, n + 2):          # एक-दो नंबर छूट गए हों तब भी
            hit = next(((m, want) for m in marks
                        if m.start() >= pos and text.startswith(str(want), m.end())), None)
            if hit:
                break
        if not hit:
            break
        m, want = hit
        end = m.end() + len(str(want))
        end += re.match(r"\s*[.):।\-–]?\s*", text[end:]).end()
        found.append((m.start(), end))
        n, pos = want + 1, end
    # कम से कम 2 निशान हों और पहले के बाद विकल्प व उत्तर मिलें
    if len(found) < 2:
        return []
    first = text[found[0][1]:found[1][0]]
    return found if ANS_RE.search(first) and find_options(first) else []


def parse(raw):
    """-> (title, questions, warnings)"""
    text = re.sub(r"\s+", " ", raw.replace("：", ":")).strip()
    warnings, questions = [], []
    markdown = bool(re.search(r"#{3,}|\*\*", text))
    if markdown:
        text = strip_markdown(text)
    ans_pos = [m for m in ANS_RE.finditer(text)]
    if not ans_pos:
        return clean(text[:120]), [], ["कोई 'उत्तर:' नहीं मिला — हर प्रश्न के बाद 'सही उत्तर:' या 'उत्तर:' लिखें।"]
    marked = word_starts(text)
    if marked:
        title, qs, warns = build(text, marked, warnings)
        return ("" if markdown else title), qs, warns       # कॉपी किए जवाब की भूमिका शीर्षक नहीं
    nums = list(NUM_RE.finditer(text))

    # पहला प्रश्न: पहले उत्तर से पहले आने वाला वह नंबर जिसके बाद a-d विकल्प हों
    starts = []
    first_ans = ans_pos[0].start()
    for m in nums:
        if m.start() < first_ans and find_options(text[m.end():first_ans]):
            starts.append(m)
            numbers = [int(m.group(1))]
            break
    if not starts:
        return clean(text[:120]), [], ["पहला प्रश्न नहीं मिला — प्रश्न '1.' जैसे नंबर से शुरू करें और 4 विकल्प (a) (b) (c) (d) दें।"]

    # आगे के प्रश्न: पिछले उत्तर के बाद अगला क्रमांक (n+1)
    while True:
        cur = starts[-1]
        n = numbers[-1]
        cur_ans = next((a for a in ans_pos if a.start() > cur.end()), None)
        if not cur_ans:
            break
        want = str(n + 1)
        found = None
        for a in [x for x in ans_pos if x.start() > cur_ans.end()]:
            between = [m for m in nums if cur_ans.end() < m.start() and m.end() < a.start()]
            exact = [m for m in between if m.group(1) == want]
            glued = [m for m in between if m.group(1).endswith(want)]       # "पेज 63." -> प्रश्न 3
            anyn = between                                                  # नंबर छूट गया हो तब भी
            for group in (exact, glued, anyn):
                good = [m for m in group if find_options(text[m.end():a.start()])]
                if good:
                    found = good[-1]
                    break
            if found or between:
                break
        if not found:
            break
        starts.append(found)
        numbers.append(n + 1 if found.group(1).endswith(want) else int(found.group(1)))

    return build(text, [(m.start(), m.end()) for m in starts], warnings)


def build(text, starts, warnings):
    """starts = [(प्रश्न कहाँ से, प्रश्न का टेक्स्ट कहाँ से)] -> (title, questions, warnings)"""
    questions = []
    title = clean(text[:starts[0][0]])
    page_tail = re.compile(r"(?:पेज|पृष्ठ|Page|Pg\.?)\s*\d*\s*$", re.I)
    for k, st in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(text)
        block = page_tail.sub("", text[st[1]:end].rstrip())   # "पेज 6" जैसा बचा हिस्सा हटाओ
        n = k + 1
        am = ANS_RE.search(block)
        if not am:
            warnings.append(f"प्रश्न {n}: 'उत्तर:' नहीं मिला, छोड़ा गया")
            continue
        body, rest = block[:am.start()], block[am.end():]
        em = EXP_RE.search(rest)
        ans_text, exp = (rest[:em.start()], rest[em.end():]) if em else (rest, "")
        chain = find_options(body)
        if not chain:
            warnings.append(f"प्रश्न {n}: 4 विकल्प (a)(b)(c)(d) नहीं मिले, छोड़ा गया")
            continue
        opts = [clean(body[chain[i][1]:(chain[i + 1][0] if i < 3 else len(body))]) for i in range(4)]
        stem = body[:chain[0][0]]
        stem = OPTWORD_RE.sub("", stem.rstrip())
        head = ""
        exam = EXAM_RE.search(stem)
        if exam:
            head, stem = clean(exam.group(1)), stem[:exam.start()] + " " + stem[exam.end():]
        qm = Q_RE.search(stem)
        if qm:
            head, stem = clean(stem[:qm.start()]) or head, stem[qm.end():]
        stem = clean(stem)
        if not stem or not all(opts):
            warnings.append(f"प्रश्न {n}: प्रश्न या कोई विकल्प खाली है, छोड़ा गया")
            continue
        if re.search(r"उत्तर\s*गलत", ans_text):
            warnings.append(f"प्रश्न {n}: उत्तर के साथ 'गलत है' वाला नोट है — विकल्प/उत्तर ठीक करें, छोड़ा गया")
            continue
        ai = answer_index(ans_text, opts)
        if ai is None:
            warnings.append(f"प्रश्न {n}: उत्तर ({clean(ans_text)[:30]}) किसी विकल्प से नहीं मिला, छोड़ा गया")
            continue
        questions.append({"n": n, "head": head, "q": stem, "opts": opts, "ans": ai, "exp": clean(exp)})
    return title, questions, warnings


def job_key(text, voice, extra=""):
    flat = re.sub(r"\s+", " ", text).strip()
    return hashlib.sha1(("v4|" + voice + "|" + extra + "|" + flat).encode()).hexdigest()[:16]


if __name__ == "__main__":
    src = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
    t, qs, w = parse(src)
    print(json.dumps({"title": t, "count": len(qs), "warnings": w, "questions": qs}, ensure_ascii=False, indent=2))
