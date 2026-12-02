#!/usr/bin/env python3
"""पेज की फ़ोटो (या PDF) -> sets/<set>/questions.csv

Usage: python scripts/photo_extract.py <set>       (फ़ोटो pages/<set>/ से पढ़ी जाती हैं)

कोई AI मॉडल प्रश्न या उत्तर नहीं बनाता: Tesseract OCR पेज को पढ़ता है।
type=text  : टाइप किया हुआ प्रश्न (आकृति हो तो पेज से कटी तस्वीर भी)
type=photo : OCR पर भरोसा नहीं, इसलिए वीडियो में पेज से कटी प्रश्न की तस्वीर
answer     : पेज के "Ans. (b)" या उत्तर-कुंजी से। न मिले तो खाली - आप CSV में लिखें।
CSV में आपके किए सुधार दोबारा चलाने पर भी बने रहते हैं।
"""
import csv
import io
import json
import re
import statistics
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, save_json, sh  # noqa: E402

FIELDS = ["id", "qno", "type", "question", "A", "B", "C", "D", "answer", "figure", "photo", "source", "check", "answer_photo", "speech"]
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
WIDTH = 2400                                   # OCR के लिए पेज की चौड़ाई
DEV = re.compile(r"[ऀ-ॿ]")
QSTART = re.compile(r"^([\dIil|!]{1,3})\s*(?:[.…,]+$|[.…]+(?=\D))")
ANSLINE = re.compile(r"^\W{0,2}(Ans|Sol|Soln|Solution|व्याख्या|व्याख्‍या|\w{0,2}्\w{0,2}ख्?\w?[याा]\s*[-–])", re.I)
MARK = re.compile(r"[(（]\s*[^()\s]{1,2}\s*[)）]")
KEYPAIR = re.compile(r"(?<!\d)(\d{1,3})\s*[.,]\s*\(\s*([a-dA-D])\s*\)")
JUNKLINE = re.compile(r"(RRB|SSC|Shift|Exam|Telegram|@\w{4,}|Click Here|Ebooks|Practice Set)", re.I)


# ---------------- OCR ----------------
def tsv_words(img, lang, psm=6):
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        img.save(f.name)
        out = sh(["tesseract", f.name, "stdout", "-l", lang, "--psm", str(psm), "tsv"])
    rows = csv.reader(io.StringIO(out), delimiter="\t", quoting=csv.QUOTE_NONE)
    next(rows, None)
    groups = {}
    for r in rows:
        if len(r) < 12 or r[0] != "5" or not r[11].strip():
            continue
        groups.setdefault(tuple(r[2:5]), []).append(
            dict(x=int(r[6]), y=int(r[7]), w=int(r[8]), h=int(r[9]), c=float(r[10]), t=r[11].strip()))
    return list(groups.values())


def overlap(a, b):
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / min(a["w"] * a["h"], b["w"] * b["h"])


def boxed(words, x0, x1, y0, y1):
    got = [w for w in words if x0 <= w["x"] + w["w"] / 2 <= x1 and y0 <= w["y"] + w["h"] / 2 <= y1]
    return sorted(got, key=lambda w: w["x"])


def refine(p1, eng, hin):
    """ढाँचा (प्रश्न-क्रमांक, विकल्प के निशान, Ans.) मिले-जुले मोड से; बिगड़े शब्द सुधारो:
    अंग्रेज़ी शब्द अंग्रेज़ी-मोड से, हिंदी शब्द हिंदी-मोड से - हर शब्द की जगह देखकर।"""
    E = [w for ws in eng for w in ws if not DEV.search(w["t"])]
    H = [w for ws in hin for w in ws if DEV.search(w["t"])]
    eng_good = lambda w: (len(re.sub(r"[^A-Za-z]", "", w["t"])) >= 3 and w["c"] >= 80)
    for ws in p1:
        for w in ws:
            t = w["t"]
            x0, x1, y0, y1 = w["x"], w["x"] + w["w"], w["y"], w["y"] + w["h"]
            if "/" in t and len(t) > 2:                        # "English/हिंदी" एक ही शब्द में जुड़े हों
                left, right = t.split("/", 1)
                cut = x0 + w["w"] * (len(left) + 1) / len(t)
                e = [g for g in boxed(E, x0 - 4, cut + 8, y0, y1) if eng_good(g) or g["c"] >= 70]
                h = boxed(H, cut - 6, x1 + 4, y0, y1)
                if e and re.search(r"[A-Za-z]{3,}", " ".join(g["t"] for g in e)):
                    left = " ".join(g["t"].rstrip("/") for g in e)
                if h:
                    right = " ".join(g["t"] for g in h)
                w["t"] = left + "/" + right
                continue
            latin = bool(re.search(r"[A-Za-z]", t))
            if not DEV.search(t) and latin and w["c"] >= 80:    # साफ़ अंग्रेज़ी शब्द: जैसा है वैसा
                continue
            e = [g for g in boxed(E, x0 - 3, x1 + 3, y0, y1) if eng_good(g)]
            if e and w["c"] < 88 and (DEV.search(t) or latin):  # अंग्रेज़ी शब्द हिंदी कचरा बन गया
                w["t"], w["c"] = " ".join(g["t"] for g in e), max(g["c"] for g in e)
                continue
            h = boxed(H, x0, x1, y0, y1)
            new = " ".join(g["t"] for g in h)
            if h and (DEV.search(t) or latin or w["c"] < 70):   # हिंदी शब्द अंग्रेज़ी कचरा बन गया / कमज़ोर था
                c2 = sum(g["c"] for g in h) / len(h)
                if latin or c2 > w["c"] + 3:
                    w["t"], w["c"] = new, c2
    return p1


def ocr(img, lang="hin+eng", psm=6):
    lines = tsv_words(img, lang, psm)
    if lang == "hin+eng":
        lines = refine(lines, tsv_words(img, "eng", psm), tsv_words(img, "hin", psm))
    for ws in lines:
        ws.sort(key=lambda w: w["x"])
    lines.sort(key=lambda l: min(w["y"] for w in l))
    return lines


def line_text(words):
    return " ".join(w["t"] for w in words)


# ---------------- layout ----------------
def runs(mask, min_len):
    out, start = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_len:
                out.append((start, i))
            start = None
    return out


def gutter_columns(im, top, bottom):
    """बिना रेखा वाले पेज (2 या 3 कॉलम): ख़ाली खड़ी पट्टियों से कॉलम बाँटो"""
    g = np.array(im.convert("L"))[top:bottom]
    h, w = g.shape
    empty = (g < 150).sum(axis=0) < h * .02
    merged = []
    for a, b in runs(empty, 4):                     # पतली रेखा से टूटी पट्टियाँ जोड़ो
        if merged and a - merged[-1][1] <= 14:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    gutters = [(a, b) for a, b in merged if b - a >= w * .011 and w * .2 < (a + b) / 2 < w * .8]
    cuts = [(a + b) // 2 for a, b in gutters]
    if len(cuts) not in (1, 2):
        cuts = cuts[:2] if len(cuts) > 2 else []
    edges = [0] + cuts + [w]
    return [(edges[i], 0, edges[i + 1], im.height) for i in range(len(edges) - 1)]


def footer_top(im):
    """पेज के नीचे की काली पट्टी (किताब का फ़ुटर) हो तो उसकी शुरुआत"""
    g = np.array(im.convert("L"))
    h, w = g.shape
    dark = (g < 90).mean(axis=1) > .25
    for a, b in runs(dark[int(h * .85):], 12):
        return int(h * .85) + a - 4
    return h


def find_columns(im):
    """दो कॉलम के बीच की खड़ी रेखा ढूँढता है। उसकी लंबाई से ही फ़ोन के बटन/हेडर अपने आप कट जाते हैं।
    लौटाता है: [(x0, y0, x1, y1), ...] पढ़ने के क्रम में"""
    g = np.array(im.convert("L"))
    h, w = g.shape
    dark = g < 170
    lo, hi = int(w * .38), int(w * .62)
    # रेखा 1-3 पिक्सल इधर-उधर हो सकती है
    band = dark[:, lo:hi].copy()
    for s in (1, 2):
        band[:, s:] |= dark[:, lo:hi - s]
    best = max(range(band.shape[1]), key=lambda i: sum(b - a for a, b in runs(band[:, i], int(w * .12))))
    segs = runs(band[:, best], int(w * .12))
    if not segs or sum(b - a for a, b in segs) < h * .3:      # साफ़ बीच की रेखा नहीं -> खाली पट्टियाँ
        return gutter_columns(im, int(h * .15), h)
    x = lo + best - 1
    boxes = []
    for a, b in segs:
        boxes += [(0, a, x - 8, b), (x + 10, a, w, b)]
    return boxes


# ---------------- text cleanup ----------------
def fix_digits(s):
    """संख्या के बीच/पास आए ।, I, l, !, | को 1 मानो (जैसे I9I! -> 1911)"""
    def sub(m):
        t = m.group(0)
        return re.sub(r"[Il!|।]", "1", t) if re.search(r"\d", t) else t
    return re.sub(r"(?<![A-Za-zऀ-ॿ])[\dIl!|।]{2,}(?![A-Za-zऀ-ॿ])", sub, s)


def clean(s):
    s = re.sub(r"\s+", " ", s).strip(" |/_-")
    return fix_digits(s)


SPOKEN = ["ए", "बी", "सी", "डी"]


def hindi_tokens(text, min_len=1):
    """आवाज़ के लिए सिर्फ़ साफ़ हिंदी शब्द/अंक: अंग्रेज़ी कचरा और टूटे चिह्न छोड़ दो"""
    out = []
    for t in text.split():
        t = t.strip("()[]{}|_~^<>\"'“”‘’")
        if not t or re.search(r"[A-Za-z]", t):
            continue
        if DEV.search(t) or re.fullmatch(r"[\d.,%/-]+", t):
            out.append(t)
    return out if len(out) >= min_len else []


def build_speech(stem_words, opts):
    stem = " ".join(w["t"] for w in stem_words if w["c"] >= 45 and hindi_tokens(w["t"]))
    stem = " ".join(hindi_tokens(stem))
    if len(stem.split()) < 3:
        return ""
    parts = []
    for i, o in enumerate(opts):
        right = o.rsplit("/", 1)[-1] if "/" in o else o
        words = hindi_tokens(right) or hindi_tokens(o)
        while words and re.fullmatch(r"\d", words[0]) and len(words) > 1:     # शुरू का अकेला अंक = बिगड़ा "(a)"
            words = words[1:]
        text = " ".join(words) if words else o.split("/", 1)[0].strip()      # सिर्फ़ अंग्रेज़ी विकल्प: "/" के बाद का कचरा हटाओ
        parts.append(f"विकल्प {SPOKEN[i]}, {text}।")
    return f"{stem} " + " ".join(parts)


def hindi_part(opt):
    """'English text/ हिंदी' जैसे विकल्प में हिंदी वाला हिस्सा लो"""
    if "/" in opt:
        left, right = opt.split("/", 1)
        if DEV.search(right) and not DEV.search(left) and re.search(r"[A-Za-z]{3,}", left):
            return right.strip()
    return opt


# ---------------- figure ----------------
def find_figure(col, y0, y1, words, line_h):
    """प्रश्न वाले हिस्से में जहाँ टेक्स्ट के अलावा बड़ी स्याही हो -> आकृति का (x0,y0,x1,y1)"""
    if y1 - y0 < line_h * 2.5:
        return None
    ink = np.array(col.crop((0, y0, col.width, y1)).convert("L")) < 185
    for w in words:
        real = (DEV.search(w["t"]) and w["c"] > 35) or w["c"] > 60
        if real and w["h"] < line_h * 1.9 and len(w["t"]) > 1:
            ink[max(0, w["y"] - y0 - 4):max(0, w["y"] + w["h"] - y0 + 4), max(0, w["x"] - 4):w["x"] + w["w"] + 4] = False
    ink[:, :6] = ink[:, -6:] = False
    rows = ink.sum(axis=1) > 2
    # छोटे खाली अंतर जोड़ो
    bands, merged = runs(rows, 1), []
    for a, b in bands:
        if merged and a - merged[-1][1] < line_h * .6:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    big = [(a, b) for a, b in merged if b - a > line_h * 3]
    if not big:
        return None
    a, b = big[0][0], big[-1][1]
    xs = np.where(ink[a:b].any(axis=0))[0]
    if len(xs) == 0 or xs.max() - xs.min() < line_h * 2:
        return None
    return (max(0, int(xs.min()) - 14), max(0, y0 + a - 10), min(col.width, int(xs.max()) + 14),
            min(col.height, y0 + b + 10))


# ---------------- parsing ----------------
def split_blocks(col):
    """एक कॉलम -> (पहले प्रश्न से पहले की पंक्तियाँ, [(qno, lines, y0, y1)])"""
    lines = ocr(col)
    starts = []
    xs = sorted(ln[0]["x"] for ln in lines)
    left = xs[len(xs) // 20] if xs else 0           # कॉलम का असली बायाँ किनारा (मार्जिन के बाद)
    for i, ln in enumerate(lines):
        m = QSTART.match(ln[0]["t"])
        if m and ln[0]["x"] < left + col.width * .1:
            g = m.group(1)
            near_edge = ln[0]["x"] < left + col.width * .06      # अकेला "l." = 1, पर रोमन "I." (अंदर की ओर) नहीं
            if re.search(r"\d", g) or (set(g) <= set("Iil|!") and (len(g) >= 2 or near_edge)):
                starts.append((i, int(g.translate(str.maketrans("Iil|!", "11111")))))
    blocks = []
    for k, (i, n) in enumerate(starts):
        j = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        y0 = max(0, min(w["y"] for w in lines[i]) - 8)
        y1 = max(0, min(w["y"] for w in lines[j]) - 2) if j < len(lines) else col.height
        blocks.append((n, lines[i:j], y0, y1))
    return lines[:starts[0][0]] if starts else lines, blocks


def fix_numbers(nums):
    """OCR से बिगड़े प्रश्न-क्रमांक पड़ोसी क्रमांक से ठीक करो (70, 7, 72 -> 70, 71, 72)।
    लौटाता है [(क्रमांक, भरोसेमंद?)] - भरोसेमंद न हो तो उत्तर-कुंजी लागू नहीं होगी।"""
    nums = list(nums)
    for i in range(1, len(nums)):
        want = nums[i - 1] + 1
        got, exp = str(nums[i]), str(want)
        nxt_ok = i + 1 == len(nums) or nums[i + 1] == want + 1
        if nums[i] != want and nxt_ok and (exp.startswith(got) or exp.endswith(got)):
            nums[i] = want
        elif nums[i] < nums[i - 1] and int("1" + got) > nums[i - 1] and int("1" + got) - nums[i - 1] <= 6:
            nums[i] = int("1" + got)            # पहला अंक 1 छूट गया (5 -> 15)
    near = lambda i, j: 0 <= j < len(nums) and nums[j] - nums[i] == j - i
    return [(n, near(i, i - 1) or near(i, i + 1)) for i, n in enumerate(nums)]


def find_answer(col, tail):
    """उत्तर-बॉक्स की पंक्तियों में कहीं भी 'Ans. (d)' ढूँढो (बाएँ या दाएँ किनारे पर)"""
    letter = None
    for ln in tail:
        found = re.findall(r"Ans\W{0,4}\(\s*([a-dA-D])\s*\)", line_text(ln), re.I)
        if found:
            letter = found[-1].upper()
            continue
        w = next((w for w in ln if re.match(r"Ans\b", w["t"], re.I)), None)
        if w:
            letter = read_ans_letter(col, ln, w["x"]) or letter
    return letter


def read_ans_letter(col, ln, x=None):
    x0 = max(0, (min(w["x"] for w in ln) if x is None else x) - 6)
    y0 = max(0, min(w["y"] for w in ln) - 8)
    y1 = max(w["y"] + w["h"] for w in ln) + 8
    crop = col.crop((x0, y0, min(col.width, x0 + 330), y1))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        crop.save(f.name)
        t = sh(["tesseract", f.name, "stdout", "-l", "eng", "--psm", "7", "-c",
                "tessedit_char_whitelist=Ans.:()abcdABCD "]).strip()
    m = re.search(r"\(\s*([a-dA-D])\s*\)", t)
    return m.group(1).upper() if m else None


def parse_question(n, lines, col, y0, y1):
    heights = [w["h"] for l in lines for w in l if w["c"] > 60]
    line_h = statistics.median(heights) if heights else 40
    ans, end_y, ans_y = None, y1, None
    for i, ln in enumerate(lines):
        t = line_text(ln)
        if i and ANSLINE.match(t):
            ans = find_answer(col, lines[i:])
            end_y = max(y0 + 10, min(w["y"] for w in ln) - 8)
            ans_y = max(0, min(w["y"] for w in ln) - 6)
            lines = lines[:i]
            break
    if ans is None:                     # बॉक्स की शुरुआत का शब्द बिगड़ा हो तब भी "Ans. (x)" कहीं भी ढूँढो
        ans = find_answer(col, lines[1:])
        if ans is not None and ans_y is None:        # बॉक्स की शुरुआत का शब्द न मिले: आख़िरी विकल्प-पंक्ति के बाद से बॉक्स
            marked = [i for i, l in enumerate(lines) if i and MARK.search(line_text(l)) and not re.search(r"Ans", line_text(l))]
            if marked and marked[-1] + 1 < len(lines):
                j = marked[-1] + 1
                top = min(w["y"] for w in lines[j])
                end_y, ans_y, lines = max(y0 + 10, top - 8), max(0, top - 6), lines[:j]
    lines = [l for i, l in enumerate(lines) if i == 0 or not JUNKLINE.search(line_text(l))]
    if len(MARK.findall(" ".join(line_text(l) for l in lines))) > 8:
        ans = None                      # ब्लॉक में दो से ज़्यादा प्रश्न मिल गए हो सकते हैं
    words = [w for l in lines for w in l]
    opt_i = next((i for i, l in enumerate(lines) if i and re.match(r"^[(（]\s*[aA3अ4]\s*[)）]", line_text(l))), None)
    stem_lines = lines[:opt_i] if opt_i is not None else lines
    opts = []
    if opt_i is not None:
        text = " ".join(line_text(l) for l in lines[opt_i:])
        marks = list(MARK.finditer(text))
        if len(marks) == 4:
            for k in range(4):
                stop = marks[k + 1].start() if k + 1 < len(marks) else len(text)
                opts.append(hindi_part(clean(text[marks[k].end():stop])))

    # प्रश्न का टेक्स्ट: आकृति के कचरा-शब्द हटाओ
    stem_words, has_hindi = [], any(DEV.search(w["t"]) for l in stem_lines for w in l)
    for i, ln in enumerate(stem_lines):
        good = [w for k, w in enumerate(ln) if not (i == 0 and k == 0)
                and w["h"] < line_h * 1.9 and (w["c"] > 50 or (DEV.search(w["t"]) and w["c"] > 30))]
        if i == 0 and ln and not QSTART.fullmatch(ln[0]["t"]):
            good.insert(0, dict(ln[0], t=re.sub(r"^\d{1,3}[.…]+", "", ln[0]["t"])))
        if not good:
            continue
        # हिंदी+अंग्रेज़ी दोनों हों तो सिर्फ़ हिंदी पंक्तियाँ
        bilingual = has_hindi and sum(bool(DEV.search(w["t"])) for w in good) == 0 and len(good) >= 3
        if not bilingual:
            stem_words += good
    stem = clean(" ".join(w["t"] for w in stem_words))

    stem_end = min(w["y"] for w in lines[opt_i]) - 4 if opt_i is not None else end_y
    first_bottom = max(w["y"] + w["h"] for w in lines[0]) if lines else y0
    fig = find_figure(col, min(first_bottom + 4, stem_end), stem_end, words, line_h) if opt_i is not None else None

    # भरोसे की जाँच: ज़रा भी शक हो तो टाइप किए टेक्स्ट की जगह पेज की तस्वीर
    why = []
    opt_words = [w for l in lines[opt_i:] for w in l] if opt_i is not None else []
    in_fig = lambda w: fig and fig[1] - 8 <= w["y"] + w["h"] / 2 <= fig[3] + 8
    kept = {(w["x"], w["y"]) for w in stem_words}
    english = lambda l: has_hindi and not any(DEV.search(w["t"]) for w in l)
    lost = [w for i, l in enumerate(stem_lines) if not english(l) for k, w in enumerate(l)
            if not (i == 0 and k == 0) and (w["x"], w["y"]) not in kept and not in_fig(w)
            and re.search(r"\w", w["t"])]
    confs = [w["c"] for w in stem_words + opt_words]
    if not confs or statistics.mean(confs) < 80:
        why.append("low_ocr")
    if len(stem) < 12:
        why.append("short_question")
    if len(opts) != 4 or not all(opts):
        why.append("options")
    else:
        digits = [len(re.sub(r"\D", "", o)) for o in opts]
        if all(re.fullmatch(r"[\d ,.\-]+", o) for o in opts) and max(digits) >= 3 and len(set(digits)) > 1:
            why.append("check_numbers")
        if any(MARK.search(o) or re.search(r"\d{2}\.\s", o) for o in opts):
            why.append("mixed_options")
    if lost:
        why.append("missing_words")
    if DEV.search(stem):
        outside = re.sub(r"\([^)]*\)", " ", stem)
        mixed_opts = any(DEV.search(o) for o in opts) and any(
            re.search(r"[A-Za-z]{2,}", o) and not DEV.search(o) for o in opts)
        if re.search(r"(?<![A-Za-z])[a-z]{3,}(?![A-Za-z])", outside) or mixed_opts:
            why.append("latin_noise")
    if re.search(r"[$\\{}~^<>=_!\]\[|।]\s*\d|\d\s*[$\\{}~^<>=_!\]\[|]|\?{2,}", stem + " " + " ".join(opts)):
        why.append("symbols")
    if any(w["c"] < 55 and re.search(r"\w", w["t"]) and not in_fig(w) and not MARK.fullmatch(w["t"])
           for w in stem_words + opt_words):
        why.append("unclear_words")
    return dict(qno=n, question=stem, speech=build_speech(stem_words, opts) if len(opts) == 4 and all(opts) else "", opts=(opts + [""] * 4)[:4], answer=ans, fig=fig, why=why,
                box=(0, y0, col.width, end_y),
                abox=(0, ans_y, col.width, y1) if ans_y is not None and y1 - ans_y > 40 else None)


def trim(im):
    ink = np.array(im.convert("L")) < 200
    ys, xs = np.where(ink)
    if not len(ys):
        return im
    return im.crop((max(0, int(xs.min()) - 14), max(0, int(ys.min()) - 14),
                    min(im.width, int(xs.max()) + 14), min(im.height, int(ys.max()) + 14)))


def side_by_side(qimg, aimg):
    """प्रश्न और उसका उत्तर-बॉक्स: चौड़ी तस्वीर हो तो ऊपर-नीचे, लंबी हो तो अगल-बगल"""
    gap = 30
    stacked = (max(qimg.width, aimg.width), qimg.height + aimg.height + gap)
    if stacked[1] <= stacked[0] * 1.0:
        out = Image.new("RGB", stacked, "white")
        out.paste(qimg, (0, 0))
        out.paste(aimg, (0, qimg.height + gap))
    else:
        out = Image.new("RGB", (qimg.width + aimg.width + gap, max(qimg.height, aimg.height)), "white")
        out.paste(qimg, (0, 0))
        out.paste(aimg, (qimg.width + gap, 0))
    return out


def read_key(page):
    """उत्तर-कुंजी वाला पेज: '12. (b)' जैसे 10 से ज़्यादा जोड़े मिलें तो {12:'B'}"""
    text = "\n".join(line_text(l) for l in ocr(page, "eng", 6))
    key = {}
    for n, a in KEYPAIR.findall(text):
        key.setdefault(int(n), a.upper())
    return key if len(key) >= 10 else {}


def process_page(page, tag, outdir):
    """एक पेज -> (प्रश्नों की सूची, उत्तर-कुंजी)"""
    page = page.convert("RGB")
    page = page.resize((WIDTH, round(page.height * WIDTH / page.width)), Image.LANCZOS)
    key = read_key(page)
    if key:
        return [], key
    page = page.crop((0, 0, page.width, footer_top(page)))
    found = []
    for x0, y0, x1, y1 in find_columns(page):
        col = page.crop((x0, y0, x1, min(y1, page.height)))
        pre, blocks = split_blocks(col)
        # पिछले कॉलम के आख़िरी प्रश्न की व्याख्या/उत्तर इस कॉलम के ऊपर से शुरू हो सकता है
        k = next((i for i, l in enumerate(pre) if ANSLINE.match(line_text(l))), None)
        if k is not None and found and not found[-1]["answer_photo"] and not found[-1]["answer"]:
            end = blocks[0][2] if blocks else col.height
            top = max(0, min(w["y"] for w in pre[k]) - 6)
            prev = found[-1]
            prev["answer"] = find_answer(col, pre[k:]) or ""
            if end - top > 40:
                prev["answer_photo"] = prev["photo"].replace(".png", "_qa.png")
                side_by_side(prev.pop("qimg"), trim(col.crop((0, top, col.width, end)))).save(outdir / prev["answer_photo"])
        for (_, lines, a, b), (n, sure) in zip(blocks, fix_numbers(x[0] for x in blocks)):
            q = parse_question(n, lines, col, a, b)
            if not sure:
                q["why"].append("check_qno")
            stem_only_noise = "options" in q["why"] and len(q["question"]) < 12
            if stem_only_noise:
                continue
            name = f"{tag}_{len(found) + 1:02d}_q{n}"
            q["photo"] = f"img/{name}.png"
            qimg = trim(col.crop(q.pop("box")))
            qimg.save(outdir / q["photo"])
            q["qimg"] = qimg
            abox = q.pop("abox")
            q["answer_photo"] = ""
            q["answer"] = q["answer"] or ""
            if abox:                      # पेज पर प्रश्न के नीचे छपा "Ans. (d): ..." वाला उत्तर-बॉक्स
                q["answer_photo"] = f"img/{name}_qa.png"
                side_by_side(qimg, trim(col.crop(abox))).save(outdir / q["answer_photo"])
            fig = q.pop("fig")
            q["figure"] = ""
            if fig and not q["why"]:
                q["figure"] = f"img/{name}_fig.png"
                col.crop(fig).save(outdir / q["figure"])
            found.append(q)
    return found, {}


# ---------------- set ----------------
def page_images(src):
    """pages/<set>/ की सभी फ़ोटो और PDF पेज -> (नाम, PIL image)"""
    natural = lambda p: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]
    for f in sorted(src.iterdir(), key=natural):
        if f.suffix.lower() in IMAGE_EXT:
            frames = getattr(Image.open(f), "n_frames", 1)
            for i in range(frames):
                def load(f=f, i=i):
                    im = Image.open(f)
                    im.seek(i)
                    return im.convert("RGB")
                yield f.name if frames == 1 else f"{f.name}#f{i + 1}", load
        elif f.suffix.lower() == ".pdf":
            n = int(re.search(r"^Pages:\s+(\d+)", sh(["pdfinfo", str(f)]), re.M).group(1))
            for p in range(1, n + 1):
                def load(f=f, p=p):
                    with tempfile.TemporaryDirectory() as d:
                        sh(["pdftoppm", "-r", "300", "-f", str(p), "-l", str(p), "-png", "-singlefile", str(f), f"{d}/p"])
                        return Image.open(f"{d}/p.png").convert("RGB")
                yield f"{f.name}#p{p}", load


def read_csv(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{k: (r.get(k) or "").strip() for k in FIELDS} for r in csv.DictReader(f)]


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)


def extract_set(name):
    src, out = ROOT / "pages" / name, ROOT / "sets" / name
    if not src.is_dir():
        raise RuntimeError(f"pages/{name}/ फ़ोल्डर नहीं मिला।")
    (out / "img").mkdir(parents=True, exist_ok=True)
    rows = read_csv(out / "questions.csv")
    state_file = out / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {"done": [], "key": {}}
    next_id = max([int(r["id"]) for r in rows if r["id"].isdigit()], default=0) + 1
    for source, load in page_images(src):
        if source in state["done"]:
            continue
        tag = re.sub(r"[^A-Za-z0-9]+", "_", source).strip("_")[-40:] or "page"
        tag = f"{len(state['done']) + 1:03d}_{tag}"
        found, key = process_page(load(), tag, out)
        state["key"].update({str(k): v for k, v in key.items()})
        for q in found:
            rows.append(dict(id=str(next_id), qno=str(q["qno"]), type="photo" if q["why"] else "text",
                             question=q["question"], A=q["opts"][0], B=q["opts"][1], C=q["opts"][2], D=q["opts"][3],
                             answer=q["answer"], figure=q["figure"], photo=q["photo"], source=source,
                             answer_photo=q["answer_photo"], speech=q["speech"],
                             check=" ".join(q["why"])))
            next_id += 1
        state["done"].append(source)
        print(f"{source}: {'उत्तर-कुंजी, ' + str(len(key)) + ' उत्तर' if key else str(len(found)) + ' प्रश्न'}", flush=True)
    for r in rows:
        if not r["answer"] and "check_qno" not in r["check"]:
            r["answer"] = state["key"].get(r["qno"], "")
    write_csv(out / "questions.csv", rows)
    nums = sorted({int(r["qno"]) for r in rows if r["qno"].isdigit() and "check_qno" not in r["check"]})
    state["missing"] = [n for a, b in zip(nums, nums[1:]) if 1 < b - a <= 15 for n in range(a + 1, b)]
    save_json(state_file, state)
    return rows


if __name__ == "__main__":
    rows = extract_set(sys.argv[1])
    print(f"कुल {len(rows)} प्रश्न | तस्वीर वाले: {sum(r['type'] == 'photo' for r in rows)} | "
          f"बिना उत्तर: {sum(not r['answer'] for r in rows)}")
