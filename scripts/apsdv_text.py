"""पुराने APS-DV फ़ॉन्ट वाली PDF के पन्ने का टेक्स्ट (text layer -> Unicode हिंदी), OCR से पहले की कोशिश।

page_text(pdf, page) -> str | None   (None = इस पन्ने पर यह तरीका नहीं चलेगा, OCR/AI से काम लें)
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_docs = {}


def _doc(pdf):
    import fitz
    key = str(pdf)
    if key not in _docs:
        _docs[key] = fitz.open(key)
    return _docs[key]


def _convert(texts):
    p = subprocess.run(["node", "-e",
                        "const {convertApsDv}=require(process.argv[1]);"
                        "const a=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                        "process.stdout.write(JSON.stringify(a.map(t=>convertApsDv(t,{forceApsDv:true}))))",
                        str(HERE / "apsdv.js")],
                       input=json.dumps(texts), capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[:300])
    return json.loads(p.stdout)


def _weird(text):
    bad = 0
    for ch in text:
        o = ord(ch)
        if not ((0x900 <= o <= 0x97F) or ch.isspace() or o < 0x7F or ch in "‘’“”–—•₹"):
            bad += 1
    return bad


def page_text(pdf, page):
    try:
        doc = _doc(pdf)
        pg = doc[page - 1]
        W, H = pg.rect.width, pg.rect.height
        segs = []                                   # (font, text, x0, y0, x1, y1)
        for b in pg.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for s in ln["spans"]:
                    x0, y0, x1, y1 = s["bbox"]
                    if y1 < H * 0.07 or y0 > H * 0.94 or not s["text"].strip():
                        continue                    # ऊपर-नीचे की पट्टी (OCR की तरह)
                    segs.append((s["font"], s["text"], x0, y0, x1, y1))
        if not any("APS" in f.upper() for f, *_ in segs):
            return None
        aps_idx = [i for i, s in enumerate(segs) if "APS" in s[0].upper()]
        conv = _convert([segs[i][1] for i in aps_idx])
        texts = [s[1] for s in segs]
        for i, c in zip(aps_idx, conv):
            texts[i] = c
        # दृश्य पंक्तियाँ: कॉलम (बाएँ/दाएँ) के भीतर ऊपर से नीचे, फिर बाएँ से दाएँ
        items = []
        for s, t in zip(segs, texts):
            col = 0 if s[2] < W / 2 else 1
            items.append((col, (s[3] + s[5]) / 2, s[2], s[4], t))
        out = []
        for col in (0, 1):
            col_items = sorted((i for i in items if i[0] == col), key=lambda i: (i[1], i[2]))
            lines, cur, cy = [], [], None
            for it in col_items:
                if cy is None or abs(it[1] - cy) <= 3.5:
                    cur.append(it)
                    cy = it[1] if cy is None else cy
                else:
                    lines.append(cur)
                    cur, cy = [it], it[1]
            if cur:
                lines.append(cur)
            for ln in lines:
                ln.sort(key=lambda i: i[2])
                s, end = "", None
                for it in ln:
                    if end is not None and it[2] - end > 1.5 and not s.endswith(" ") and not it[4].startswith(" "):
                        s += " "
                    s += it[4]
                    end = it[3]
                out.append(s.rstrip())
        text = "\n".join(out) + "\n"
        dev = len(re.findall(r"[\u0900-\u097F]", text))
        if dev < 40 or _weird(text) > 0.02 * max(dev, 1):
            return None                             # बहुत गड़बड़ -> पुराना तरीका
        return text
    except Exception as e:                          # कुछ भी बिगड़े तो OCR पर लौटें
        print(f"APS-DV text layer: page {page}: {e}", flush=True)
        return None


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    from ocr_mcq import split_blocks, read_block
    pdf = sys.argv[1]
    pages = []
    for part in sys.argv[2].split(","):
        a, _, b = part.partition("-")
        pages += range(int(a), int(b or a) + 1)
    texts = {}
    for p in pages:
        t = page_text(pdf, p)
        texts[p] = t
        print(f"\n===== पन्ना {p}: {'text-layer' if t else 'OCR चाहिए'} =====")
        if t and p in (11, 12):
            print(t)
    ok = [(p, texts[p]) for p in pages if texts[p]]
    blocks = [read_block(*b) for b in split_blocks(ok)]
    good = [q for q in blocks if not q["doubt"]]
    print(f"\nपन्ने text-layer से: {len(ok)}/{len(pages)} | प्रश्न: {len(blocks)}, साफ़: {len(good)}, शक वाले: {len(blocks) - len(good)}")
    from collections import Counter
    print(Counter(q["doubt"] for q in blocks if q["doubt"]).most_common(8))
    for q in good[:3]:
        print(json.dumps(q, ensure_ascii=False)[:600])
