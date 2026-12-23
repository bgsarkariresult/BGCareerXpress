"""ApnaTest वाली किताब (प्रश्न एक हिस्से में, उत्तर/व्याख्या अध्याय के आगे के पन्नों में) का पढ़ने वाला।

प्रश्न: पन्ने की तस्वीर से, कॉलम अलग-अलग काटकर OCR (text layer में मात्राएँ टूटी हैं)।
उत्तर: उत्तर वाले पन्नों की text layer से ("64. (b)" जैसे शीर्षक; अक्षर ASCII हैं इसलिए सही पढ़े जाते हैं)।
"""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import sh  # noqa: E402
from ocr_mcq import read_block, split_blocks  # noqa: E402

SOL_HEAD = re.compile(r"^\s*(\d{1,4})\s*\.\s*\(\s*([a-dA-D])\s*\)")
OPT_LINE = re.compile(r"^\s*\(\s*[a-dA-D]\s*\)")
TAG_LINE = re.compile(r"NTPC\s*U\s*G[^\n]*|शिफ्ट\s*\d[^\n]*")
_cache = {}


def _open(pdf):
    import fitz
    if str(pdf) not in _cache:
        _cache[str(pdf)] = fitz.open(str(pdf))
    return _cache[str(pdf)]


def is_apnatest(pdf):
    try:
        t = _open(pdf)[0].get_text() + _open(pdf)[1].get_text()
        return "APNATEST" in t.upper()
    except Exception:  # noqa: BLE001
        return False


def _lines(page):
    """पन्ने की पंक्तियाँ (text layer), ऊपर-नीचे की पट्टी छोड़कर -> [(x0, y0, text)]"""
    H = page.rect.height
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            x0, y0, x1, y1 = ln["bbox"]
            if y1 < H * 0.06 or y0 > H * 0.94:
                continue
            out.append((x0, y0, "".join(s["text"] for s in ln["spans"])))
    return out


def chapter_of(page):
    H = page.rect.height
    head = " ".join(s["text"] for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])
                    for s in ln["spans"] if ln["bbox"][3] < H * 0.06)
    m = re.search(r"अध्याय\s*(\d{1,2})", head) or re.search(r"(?<![\d–-])(\d{2})\s*[·•]", head)
    return int(m.group(1)) if m else -1            # -1 = इस पन्ने पर नहीं मिला (पिछले का अध्याय लगेगा)


def build_index(pdf):
    """हर पन्ने का (अध्याय, प्रकार) और उत्तरों का नक्शा {(अध्याय, नंबर): (अक्षर, पन्ना)}"""
    key = ("idx", str(pdf))
    if key in _cache:
        return _cache[key]
    doc = _open(pdf)
    kinds, answers = {}, {}
    last_ch = 0
    for i in range(len(doc)):
        pg = doc[i]
        ch = chapter_of(pg)
        if ch < 0:
            ch = last_ch
        last_ch = ch
        heads = []
        opts = 0
        for _, _, t in _lines(pg):
            m = SOL_HEAD.match(t)
            if m:
                heads.append((int(m.group(1)), m.group(2).lower()))
            elif OPT_LINE.match(t):
                opts += 1
        if len(heads) >= 2:
            kinds[i + 1] = ("sol", ch)
            for n, letter in heads:
                answers.setdefault((ch, n), (letter, i + 1))
        elif opts >= 4:
            kinds[i + 1] = ("q", ch)
        else:
            kinds[i + 1] = ("other", ch)
    _cache[key] = (kinds, answers)
    return _cache[key]


QNUM = re.compile(r"^\s*(\d{1,4})\s*\.(?!\d)")


def layer_info(pdf, page):
    """text layer से: दोनों कॉलम के प्रश्न-नंबर (ऊपर से नीचे) और परीक्षा-टैग के बक्से"""
    pg = _open(pdf)[page - 1]
    W = pg.rect.width
    cols = {0: [], 1: []}
    tags = []
    for x0, y0, t in sorted(_lines(pg), key=lambda r: (r[0] >= W / 2, r[1])):
        m = QNUM.match(t)
        if m and not SOL_HEAD.match(t):
            cols[1 if x0 >= W / 2 else 0].append(int(m.group(1)))
    for b in pg.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(sp["text"] for sp in ln["spans"])
            if re.search(r"NTPC|शिफ्ट|\u0936\u093f\u092b|UG\s*\d", t) and len(t) < 70:
                tags.append(ln["bbox"])
    return cols, tags


DEVD = str.maketrans("०१२३४५६७८९", "0123456789")
QLINE = re.compile(r"(?m)^([^\w\n]{0,3})(\d{1,4})(\s*\.\s)")


def strip1(x):
    return str(x).replace("1", "")


def layer_tokens(pdf, page):
    """text layer के सारे अंक-शब्द, कॉलम-वार और ऊपर से नीचे, बाएँ से दाएँ"""
    pg = _open(pdf)[page - 1]
    W = pg.rect.width
    out = {0: [], 1: []}
    for x0, y0, t in sorted(_lines(pg), key=lambda r: (r[0] >= W / 2, round(r[1] / 3), r[0])):
        out[1 if x0 >= W / 2 else 0] += re.findall(r"(?<![\d.])\d{2,4}(?![\d])", t)
    return out


def fix_digits(text, nums, tokens):
    """OCR अंक सुधारें: देवनागरी अंक -> ASCII; प्रश्न-नंबर और साल (1931 -> 93 जैसे गिरे '1') text layer से मिलाकर"""
    text = text.translate(DEVD)
    j = 0

    def qfix(m):
        nonlocal j
        for k in range(j, len(nums)):
            if strip1(nums[k]) == strip1(m.group(2)):
                j = k + 1
                return f"{m.group(1)}{nums[k]}{m.group(3)}"
        return m.group(0)
    text = QLINE.sub(qfix, text)
    pos = 0

    def dfix(m):
        nonlocal pos
        t = m.group(0)
        for k in range(pos, min(pos + 12, len(tokens))):
            if strip1(tokens[k]) == strip1(t) and len(t) >= 2:
                pos = k + 1
                return tokens[k]
        return t
    return re.sub(r"(?<![\d.])\d{2,4}(?!\d)", dfix, text)


def ocr_columns(pdf, page, work):
    out = work / f"apna_{page}.txt"
    if out.exists():
        return out.read_text(encoding="utf-8")
    info = sh(["pdfinfo", "-f", str(page), "-l", str(page), str(pdf)])
    w, h = map(float, re.search(r"size:\s*([\d.]+) x ([\d.]+)", info).groups())
    px = 250 / 72
    base = work / f"apna_{page}"
    sh(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "250", "-png", "-singlefile",
        "-x", "0", "-y", str(int(h * px * 0.06)), "-W", str(int(w * px)), "-H", str(int(h * px * 0.88)),
        str(pdf), str(base)])
    full = int(w * px)
    half = full // 2
    _, tags = layer_info(pdf, page)
    y_off = h * 0.06 * px
    draw = []
    for x0, y0, x1, y1 in tags:                        # परीक्षा-टैग का बक्सा सफ़ेद (OCR उसे बिगाड़ता है)
        draw += ["-draw", f"rectangle {int((x0 - 6) * px)},{int(y0 * px - y_off - 8)} {int((x1 + 6) * px)},{int(y1 * px - y_off + 8)}"]
    if draw:
        sh(["convert", str(base) + ".png", "-fill", "white"] + draw + [str(base) + ".png"])
    texts = []
    tess = ["--tessdata-dir", os.environ["APNA_TESSDATA"]] if os.environ.get("APNA_TESSDATA") else []
    for k, x in enumerate((0, half)):
        crop = work / f"apna_{page}_{k}.png"
        sh(["convert", str(base) + ".png", "-crop", f"{half}x+{x}+0", "+repage", str(crop)])
        texts.append(sh(["tesseract", str(crop), "-", "-l", "hin+eng", "--psm", "4"] + tess))
    cols, _ = layer_info(pdf, page)
    toks = layer_tokens(pdf, page)
    texts = [fix_digits(TAG_LINE.sub("", t), cols.get(k, []), toks.get(k, [])) for k, t in enumerate(texts)]
    text = "\x0c".join(texts)
    out.write_text(text, encoding="utf-8")
    return text


def answer_for(pdf, page, num):
    """इस पन्ने के अध्याय में प्रश्न-नंबर का उत्तर (0-3) या None"""
    kinds, answers = build_index(pdf)
    a = answers.get((kinds.get(page, ("other", 0))[1], num)) if num else None
    return "abcd".index(a[0]) if a else None


def extract_page(pdf, page, work):
    """एक पन्ना -> (साफ़ प्रश्न, रुके प्रश्न)"""
    kinds, answers = build_index(pdf)
    kind, ch = kinds.get(page, ("other", 0))
    if kind != "q":
        return [], []
    text = ocr_columns(pdf, page, work)
    cols, _ = layer_info(pdf, page)
    qs = []
    for k, part in enumerate(text.split("\x0c")):
        blocks = [read_block(*b) for b in split_blocks([(page, part)])]
        nums = cols.get(k, [])
        if len(blocks) == len(nums):                    # गिनती मिले तो नंबर text layer के (OCR अंक बिगाड़ता है)
            for q, n in zip(blocks, nums):
                q["num"] = n
        else:
            for q in blocks:
                if q["num"] not in nums:
                    q["num"], q["doubt"] = None, q["doubt"] or "प्रश्न का नंबर पक्का नहीं"
        qs += blocks
    good, held = [], []
    for q in qs:
        a = answers.get((ch, q["num"])) if q["num"] else None
        if a:
            q["ans"] = "abcd".index(a[0])
            if q["doubt"] == "उत्तर साफ़ नहीं पढ़ा गया":
                q["doubt"] = ""
        if q["doubt"]:
            held.append(q)
        elif q["ans"] is None:
            held.append({**q, "doubt": "उत्तर वाले पन्नों में नहीं मिला"})
        else:
            good.append(q)
    return good, held


if __name__ == "__main__":
    import json
    from collections import Counter
    pdf, pages = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
    work = Path("work/apna")
    work.mkdir(parents=True, exist_ok=True)
    kinds, answers = build_index(pdf)
    print("पन्नों के प्रकार:", Counter(k for k, _ in kinds.values()), "| उत्तर मिले:", len(answers))
    per = Counter(ch for (ch, _n) in answers)
    print("अध्यायवार उत्तर:", sorted(per.items()))
    qp = sorted(p for p, (k, _) in kinds.items() if k == "q")
    print("प्रश्न-पन्ने:", len(qp), qp[:5], "...", qp[-3:])
    tot_good = tot_held = 0
    for p in pages:
        good, held = extract_page(pdf, p, work)
        tot_good += len(good)
        tot_held += len(held)
        print(f"\n===== पन्ना {p} ({kinds.get(p)}): साफ़ {len(good)}, रुके {len(held)} =====")
        for q in good[:2] + held[:2]:
            print(json.dumps(q, ensure_ascii=False)[:420])
        print("कारण:", Counter(q["doubt"] for q in held).most_common(4))
        if p == pages[1]:
            print("--- कच्चा OCR (शुरू) ---")
            print((work / f"apna_{p}.txt").read_text(encoding="utf-8")[:1500])
    print("\nकुल: साफ़", tot_good, "रुके", tot_held)
