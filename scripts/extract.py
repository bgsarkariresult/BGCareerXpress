#!/usr/bin/env python3
"""PDF से प्रश्न, 4 विकल्प और उत्तर निकालता है -> data/<job>/questions.json

Usage: python scripts/extract.py jobs/ntpc_set01.json [--pdf path.pdf]

हर प्रश्न का "mode":
  text  - OCR भरोसेमंद है, स्लाइड पर टेक्स्ट दिखेगा और आवाज़ पढ़ेगी
  image - OCR कमज़ोर (सूत्र, आकृति आदि), किताब की तस्वीर सीधे स्लाइड पर लगेगी
आप questions.json में कोई भी प्रश्न हाथ से सुधार सकते हैं और mode बदल सकते हैं।
"""
import argparse
import csv
import html
import io
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_config, load_job, parse_range, save_json, sh  # noqa: E402
from notify import send  # noqa: E402

LETTERS = "abcd"
MARKER = re.compile(r"\(\s*[^\s()]{1,2}\s*\)")           # (a) (b) और OCR की बिगड़ी हुई (७) जैसी
KEY_PAIR = re.compile(r"\(\s*([a-dA-D])\s*\)")
INLINE_ANS = re.compile(r"Ans\.?\s*[:\-]?\s*\(?\s*([a-dA-D])\s*\)?\s*[:\-]?\s*(.*)", re.S)


# ---------- OCR helpers ----------
def render_pages(pdf, pages, dpi, outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    out = {}
    for p in pages:
        base = outdir / f"p{p:04d}"
        sh(["pdftoppm", "-r", str(dpi), "-f", str(p), "-l", str(p), "-png", "-singlefile", str(pdf), str(base)])
        out[p] = Path(str(base) + ".png")
    return out


def ocr_lines(img, tmp, lang="hin+eng", psm=6):
    """Image -> list of lines: {x,y,h,text,confs}"""
    img.save(tmp)
    out = sh(["tesseract", str(tmp), "stdout", "-l", lang, "--psm", str(psm), "tsv"])
    rows = csv.reader(io.StringIO(out), delimiter="\t", quoting=csv.QUOTE_NONE)
    next(rows, None)
    groups = {}
    for r in rows:
        if len(r) < 12 or r[0] != "5" or not r[11].strip():
            continue
        key = (r[2], r[3], r[4])
        groups.setdefault(key, []).append(
            dict(x=int(r[6]), y=int(r[7]), w=int(r[8]), h=int(r[9]), conf=float(r[10]), text=r[11].strip()))
    lines = []
    for ws in groups.values():
        ws.sort(key=lambda w: w["x"])
        lines.append(dict(x=min(w["x"] for w in ws), y=min(w["y"] for w in ws),
                          bottom=max(w["y"] + w["h"] for w in ws),
                          text=" ".join(w["text"] for w in ws),
                          confs=[w["conf"] for w in ws if w["conf"] >= 0],
                          first=ws[0]["text"]))
    lines.sort(key=lambda l: (l["y"], l["x"]))
    return lines


def find_divider(im):
    g = np.array(im.convert("L"))
    h, w = g.shape
    y0, y1 = int(h * .12), int(h * .8)
    x0 = int(w * .44)
    cnt = (g[y0:y1, x0:int(w * .56)] < 110).sum(axis=0)
    return x0 + int(cnt.argmax()) if cnt.max() > (y1 - y0) * .5 else w // 2


def close(a, b):
    """दो नंबर बराबर या OCR में एक अंक का फ़र्क"""
    a, b = str(a), str(b)
    return a == b or (len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1)


def q_number(line):
    """MPESB reports use 'Q.No: 1'; older numeric question layouts are also supported."""
    text = line.get("text", "")
    m = re.search(r"Q\s*\.?\s*No\s*[:.]?\s*([0-9lIO|]{1,3})", text, re.I)
    if m:
        digits = m.group(1).translate(str.maketrans("lIO|", "1101"))
        return int(digits) if digits.isdigit() else None
    tok = line["first"]
    if tok in (".", "।"):
        return -1
    if not re.match(r"^[\dlIOA|]{1,3}[.।…,)]*$", tok) or not re.search(r"\d|[lIO|]", tok):
        return None
    digits = re.sub(r"[^\dlIOA|]", "", tok).translate(str.maketrans("lIOA|", "11041"))
    return int(digits) if digits else None


def matches_expected(n, expected):
    """OCR से बिगड़ा नंबर भी स्वीकार: अंक में 1 का फ़र्क, या आख़िरी अंक वही (जैसे 10 -> '0.')"""
    a, b = str(n), str(expected)
    return close(a, b) or (len(a) < len(b) and (b.startswith(a) or b.endswith(a))) or a[-1] == b[-1]


# ---------- parsing a question block ----------
def parse_block(texts):
    """MPESB report: option labels may appear after English text or before it."""
    body = list(texts)
    if body:
        body[0] = re.sub(r"^\s*Q\s*\.?\s*No\s*[:.]?\s*[0-9lIO|]{1,3}\s*", "", body[0], flags=re.I)
        body[0] = re.sub(r"^\s*\d{1,3}\s*[.।,)]?\s*", "", body[0])
    explanation, ans = "", None
    for i, t in enumerate(body):
        m = re.search(r"Correct\s*Ans\s*[:\-]?\s*\(?\s*([A-D])\s*\)?", t, re.I)
        if m:
            ans = LETTERS.index(m.group(1).lower())
            explanation = re.sub(r"\s+", " ", " ".join([t[m.end():]] + body[i + 1:])).strip(" :-")
            body = body[:i]
            break
        m = INLINE_ANS.search(t)
        if t.strip().lower().startswith("ans") and m:
            ans = LETTERS.index(m.group(1).lower())
            explanation = re.sub(r"\s+", " ", " ".join([m.group(2)] + body[i + 1:])).strip(" :-")
            body = body[:i]
            break

    # Detect A/B/C/D even when OCR attaches stray glyphs (e.g. "Cc") or option text.
    labels = []
    for i, t in enumerate(body):
        if not labels:
            # A question stem may itself begin with "A and B"; accept only a standalone A marker.
            if re.fullmatch(r"\\s*A\\s*[cC]{0,2}\\s*", t, re.I):
                labels.append((i, 0, ""))
            continue
        expected_letter = LETTERS[len(labels)].upper() if len(labels) < 4 else ""
        if not expected_letter:
            continue
        m = re.match(rf"^\\s*{expected_letter}(?:\\s*[cC]{{1,2}})?(?:\\s+(.+))?\\s*$", t.strip(), re.I)
        if m:
            labels.append((i, len(labels), (m.group(1) or "").strip()))

    if len(labels) == 4:
        def english_only(items):
            kept = [x.strip() for x in items if x.strip() and not re.search(r"[\u0900-\u097F]", x)]
            return "\n".join(kept)
        # Label is printed beside/below its English option; Hindi translation follows it.
        first_i = labels[0][0]
        before = english_only(body[:first_i])
        opts = [before.split("\n")[-1].strip() if before else ""]
        for j in range(1, 4):
            prev_i, _, _ = labels[j - 1]
            idx, _, trailing = labels[j]
            if trailing:
                opts.append(trailing)
            else:
                segment = english_only(body[prev_i + 1:idx])
                opts.append(segment.split("\n")[-1].strip() if segment else "")
        # If label is before option text, its same-line trailing text is preferred.
        for j, (_, _, trailing) in enumerate(labels):
            if trailing:
                opts[j] = trailing
        stem = re.sub(r"\s+", " ", " ".join(body[:first_i])).strip()
        flags = [] if all(opts) else ["options_not_four"]
        return dict(q=stem, opts=opts, ans=ans, exp=explanation, flags=flags)

    # Legacy format with explicit (A), (B), (C), (D) markers.
    opt_start = next((i for i, t in enumerate(body)
                      if re.match(r"^\s*\(\s*[aAअ4]\s*\)", t)), None)
    if opt_start is not None:
        opt_text = " ".join(body[opt_start:])
        marks = list(MARKER.finditer(opt_text))
        opts = []
        if len(marks) == 4:
            for i, m in enumerate(marks):
                stop = marks[i + 1].start() if i < 3 else len(opt_text)
                opts.append(re.sub(r"\s+", " ", opt_text[m.end():stop]).strip())
        stem = re.sub(r"\s+", " ", " ".join(body[:opt_start])).strip()
        return dict(q=stem, opts=opts, ans=ans, exp=explanation,
                    flags=[] if len(opts) == 4 and all(opts) else [f"options_found_{len(marks)}"])
    return dict(q=" ".join(body).strip(), opts=[], ans=ans, exp=explanation, flags=["no_options"])


# ---------- answer key ----------
CELL_WHITELIST = "tessedit_char_whitelist=0123456789.()abcd "


def _bands(mask, min_len):
    out, st = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and st is None:
            st = i
        if not v and st is not None:
            if i - st > min_len:
                out.append((st, i))
            st = None
    return out


def parse_key(pdf, key_pages, dpi, work):
    """उत्तर-कुंजी की तालिका को खाना-खाना (cell) काटकर पढ़ता है -> {प्रश्न-संख्या: 0..3}
    हर खाने में छपा नंबर और उसकी जगह मिलाई जाती है, मेल न खाए तो वह उत्तर नहीं लिया जाता।"""
    key = {}
    for p in key_pages:
        path = render_pages(pdf, [p], 450, work / "keypages")[p]
        im = Image.open(path).convert("L")
        lines = ocr_lines(im.convert("RGB"), work / "tmp_key.png")
        # तालिका = "ANSWER KEY" और "SOLUTION" शब्दों के बीच
        y_a = next((l["bottom"] for l in lines if "ANSWER" in l["text"].upper()), int(im.height * .1))
        y_b = next((l["y"] for l in lines if l["text"].strip().upper() == "SOLUTION"), int(im.height * .4))
        crop = im.crop((0, y_a, im.width, y_b))
        ink = np.array(crop) < 140
        rows = _bands(ink.sum(axis=1) > 0, 15)
        cols = np.where(ink.sum(axis=0) > 0)[0]
        if len(rows) < 5 or len(cols) == 0:
            continue
        x0, x1 = int(cols.min()), int(cols.max())
        ncols = 10
        for r, (a, b) in enumerate(rows):
            for c in range(ncols):
                cx0 = x0 + (x1 - x0 + 1) * c // ncols - 5
                cx1 = x0 + (x1 - x0 + 1) * (c + 1) // ncols + 5
                cell = ImageOps.expand(crop.crop((max(0, cx0), max(0, a - 6), cx1, b + 6)), border=30, fill=255)
                cell.save(work / "cell.png")
                t = sh(["tesseract", str(work / "cell.png"), "stdout", "-l", "eng", "--psm", "7",
                        "-c", CELL_WHITELIST]).strip()
                m = re.match(r"^(\d{1,3})\s*[.]?\s*\(\s*([a-d])\s*\)", t)
                expected = c * len(rows) + r + 1
                if m and int(m.group(1)) == expected:
                    key[expected] = LETTERS.index(m.group(2))
    return key


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--pdf")
    args = ap.parse_args()
    cfg, job = load_config(), load_job(args.job)
    name = job["name"]
    pdf = Path(args.pdf or ROOT / job["pdf"])
    dpi = cfg["ocr_dpi"]
    out = ROOT / "data" / name
    work = ROOT / "work" / name
    (out / "img").mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)

    pages = render_pages(pdf, parse_range(job["question_pages"]), dpi, work / "pages")
    expected = job.get("first_question", 1)
    questions = []

    def finish(block, colimg, y_top, y_bot, n, source_n):
        texts = [l["text"] for l in block]
        confs = [c for l in block for c in l["confs"]]
        d = parse_block(texts)
        conf = round(sum(confs) / len(confs), 1) if confs else 0.0
        rel = f"img/q{n:03d}.png"
        crop = colimg.crop((0, max(0, y_top - 3), colimg.width, min(colimg.height, y_bot)))
        ink = np.array(crop.convert("L")) < 200                     # खाली सफ़ेद किनारे हटाओ
        ys, xs = np.where(ink)
        if len(ys):
            pad = 16
            crop = crop.crop((max(0, xs.min() - pad), max(0, ys.min() - pad),
                              min(crop.width, xs.max() + pad), min(crop.height, ys.max() + pad)))
        crop.save(out / rel)
        d.update(n=n, source_n=source_n, conf=conf, img=rel)
        questions.append(d)

    next_global_n = 1
    for pno, ppath in pages.items():
        im = Image.open(ppath).convert("RGB")
        # MPESB reports are single-column. The 791-page file contains multiple
        # paper/shift sections, so Q.No restarts are valid and must not be skipped.
        col = im
        lines = ocr_lines(col, work / "tmp_col.png")
        starts = []
        for i, line in enumerate(lines):
            source_n = q_number(line)
            if source_n is None:
                continue
            if source_n == -1:
                source_n = None
            starts.append((i, next_global_n, source_n))
            next_global_n += 1
        for k, (i, n, source_n) in enumerate(starts):
            j = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
            block = lines[i:j]
            y_top = lines[i]["y"]
            y_bot = lines[j]["y"] - 4 if j < len(lines) else col.height
            finish(block, col, y_top, y_bot, n, source_n)
        print(f"पेज {pno}/{len(pages)}: इस पेज पर {len(starts)} प्रश्न, कुल {len(questions)}", flush=True)

    # उत्तर-कुंजी
    key = {}
    if job.get("answers"):
        key = {i + 1: LETTERS.index(c.lower()) for i, c in enumerate(job["answers"].split())}
    elif job.get("key_pages"):
        key = parse_key(pdf, parse_range(job["key_pages"]), dpi, work)
    print(f"उत्तर-कुंजी में {len(key)} उत्तर मिले")

    thr = cfg["conf_threshold"]
    for q in questions:
        if q["ans"] is None and q["n"] in key:
            q["ans"] = key[q["n"]]
        if q["ans"] is None:
            q["flags"].append("no_answer")
        if q["conf"] < thr:
            q["flags"].append("low_conf")
        bad = {"no_options", "empty_option"} | {f for f in q["flags"] if f.startswith("options_found")}
        # OCR का conf-अंक असली गलतियाँ नहीं पकड़ता (जैसे "16 cm²" -> "6 cm?"), इसलिए डिफ़ॉल्ट "image" है।
        # review.html में सुधार कर "text" चुनने पर ही सुंदर टेक्स्ट स्लाइड बनेगी। config में auto_text=true करने पर
        # अच्छे conf वाले प्रश्न सीधे text बन जाते हैं (जाँच के बिना, गलती का जोखिम)।
        ok = cfg.get("auto_text") and not (bad & set(q["flags"])) and "low_conf" not in q["flags"]
        q["mode"] = "text" if ok else "image"
        q["opts"] = q["opts"] if len(q["opts"]) == 4 else ["", "", "", ""]

    questions.sort(key=lambda q: q["n"])
    got = {q["n"] for q in questions}
    first, count = job.get("first_question", 1), job.get("count")
    missing = [n for n in range(first, first + count) if n not in got] if count else []
    save_json(out / "questions.json", questions)
    write_review(out, questions, name)

    n_img = sum(q["mode"] == "image" for q in questions)
    n_noans = sum(q["ans"] is None for q in questions)
    summary = dict(total=len(questions), image_mode=n_img, no_answer=n_noans, missing=missing)
    save_json(out / "summary.json", summary)
    print("सारांश:", summary)
    shutil.rmtree(work / "pages", ignore_errors=True)


def write_review(out, questions, name):
    """ब्राउज़र में खुलने वाला एडिटर: बाएँ किताब की तस्वीर, दाएँ सुधारने लायक टेक्स्ट। Download दबाकर
    questions.json लें और उसे data/<job>/ में रखकर commit करें।"""
    data = json.dumps(questions, ensure_ascii=False).replace("</", "<\\/")
    page = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__NAME__ - जाँच और सुधार</title>
<style>body{font-family:sans-serif;margin:0;background:#f4f6fb}header{position:sticky;top:0;background:#0f2a5c;color:#fff;padding:10px 16px;z-index:5;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
button{background:#ffb703;border:0;padding:10px 18px;border-radius:8px;font-weight:700;font-size:15px}
.q{background:#fff;margin:12px;padding:12px;border-radius:10px;display:grid;grid-template-columns:minmax(280px,1fr) minmax(280px,1fr);gap:14px;border-left:8px solid #1fa95b}
.q.flag{border-left-color:#e63946}.q img{max-width:100%;border:1px solid #ccc}
textarea,input,select{width:100%;box-sizing:border-box;font-size:15px;padding:6px;margin:2px 0}
.row{display:flex;gap:8px;align-items:center}.row span{font-weight:700;width:22px}
@media(max-width:700px){.q{grid-template-columns:1fr}}</style>
<header><b>__NAME__</b><span id="st"></span><button onclick="dl()">Download questions.json</button>
<small>mode=image: स्लाइड पर किताब की तस्वीर, आवाज़ नीचे लिखे टेक्स्ट से | mode=text: टेक्स्ट स्लाइड पर भी और आवाज़ में भी</small></header><div id="list"></div>
<script>
const D=__DATA__;const L=['A','B','C','D'];
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;')}
document.getElementById('list').innerHTML=D.map((q,i)=>`<div class="q ${q.flags.length?'flag':''}"><div><b>प्रश्न ${q.n}</b> <small>${esc(q.flags.join(', '))}</small><br><img src="${q.img}"></div><div>
<select onchange="D[${i}].mode=this.value;cnt()"><option ${q.mode=='image'?'selected':''}>image</option><option ${q.mode=='text'?'selected':''}>text</option></select>
<select onchange="D[${i}].voice=this.value"><option value="auto" ${(q.voice||'auto')=='auto'?'selected':''}>आवाज़: auto (भरोसा अच्छा हो तो पढ़ेगी)</option><option value="read" ${q.voice=='read'?'selected':''}>आवाज़: प्रश्न + विकल्प ज़रूर पढ़ो</option><option value="short" ${q.voice=='short'?'selected':''}>आवाज़: सिर्फ़ "स्क्रीन देखिए"</option></select>
<textarea rows="4" oninput="D[${i}].q=this.value">${esc(q.q)}</textarea>
${[0,1,2,3].map(k=>`<div class="row"><span>${L[k]}</span><input value="${esc(q.opts[k])}" oninput="D[${i}].opts[${k}]=this.value"></div>`).join('')}
सही उत्तर: <select onchange="D[${i}].ans=+this.value">${[0,1,2,3].map(k=>`<option value="${k}" ${q.ans===k?'selected':''}>${L[k]}</option>`).join('')}</select>
<textarea rows="2" placeholder="व्याख्या (वैकल्पिक)" oninput="D[${i}].exp=this.value">${esc(q.exp||'')}</textarea></div></div>`).join('');
function cnt(){document.getElementById('st').textContent=D.filter(q=>q.mode=='text').length+' text / '+D.length}cnt();
function dl(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(D,null,2)],{type:'application/json'}));a.download='questions.json';a.click()}
</script>"""
    (out / "review.html").write_text(page.replace("__NAME__", html.escape(name)).replace("__DATA__", data),
                                     encoding="utf-8")


if __name__ == "__main__":
    main()
