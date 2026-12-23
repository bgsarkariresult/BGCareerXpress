#!/usr/bin/env python3
"""एक बार की जाँच: एक ही PDF-पन्ने पर अलग-अलग मुफ़्त OCR की तुलना (Tesseract, PaddleOCR, Surya)। असली pipeline नहीं छूता।
  python scripts/ocr_compare.py <pdf> 11,12 <out_dir>
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pdf_to_queue as q  # noqa: E402


def render(pdf, page, out, dpi):
    subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-png", "-singlefile", str(pdf),
                    str(out)], check=True)
    return Path(f"{out}.png")


def tess(img, lang="hin", psm="4"):
    return subprocess.run(["tesseract", str(img), "-", "-l", lang, "--psm", psm], capture_output=True, text=True).stdout


def pdftext(pdf, page):
    return subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), "-layout", str(pdf), "-"],
                          capture_output=True, text=True).stdout


def columns(png):
    from PIL import Image
    import io
    data = png.read_bytes()
    out = []
    for i, h in enumerate(q.split_columns(data)):
        p = png.with_name(f"{png.stem}_c{i}.png")
        Image.open(io.BytesIO(h)).save(p)
        out.append(p)
    return out


_paddle = None


def paddle(img):
    global _paddle
    from paddleocr import PaddleOCR
    if _paddle is None:
        _paddle = PaddleOCR(lang="hi", use_doc_orientation_classify=False, use_doc_unwarping=False,
                            use_textline_orientation=False, enable_mkldnn=False)
    res = _paddle.predict(str(img))
    lines = []
    for r in res:
        d = r if isinstance(r, dict) else r.json.get("res", r.json)
        lines += list(d.get("rec_texts", []))
    return "\n".join(lines)


def surya(img, work):
    outd = Path(work) / ("surya_" + img.stem)
    r = subprocess.run(["surya_ocr", str(img), "--output_dir", str(outd)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout)[-400:])
    import json
    data = next(iter(json.loads(next(outd.rglob("results.json")).read_text(encoding="utf-8")).values()))
    return "\n".join(l["text"] for page in data for l in page["text_lines"])


def main():
    pdf, pages, out = sys.argv[1], [int(x) for x in sys.argv[2].split(",")], Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    for pg in pages:
        png = render(pdf, pg, out / f"p{pg}", 200)
        cols = columns(png)
        png3 = render(pdf, pg, out / f"p{pg}x3", 300)
        cols3 = columns(png3)
        for name, fn in (("pdf_text_layer", lambda: pdftext(pdf, pg)),
                         ("tess_hin_eng_cols_200", lambda: "\n=====\n".join(tess(c, "hin+eng") for c in cols)),
                         ("tess_hin_eng_cols_300", lambda: "\n=====\n".join(tess(c, "hin+eng") for c in cols3)),
                         ("paddle_cols", lambda: "\n=====\n".join(paddle(c) for c in cols)),
                         ("surya_cols", lambda: "\n=====\n".join(surya(c, out) for c in cols))):
            t0 = time.time()
            try:
                text = fn()
            except Exception as e:  # noqa: BLE001
                text = f"[ERROR] {type(e).__name__}: {str(e)[:300]}"
            (out / f"p{pg}_{name}.txt").write_text(text, encoding="utf-8")
            print(f"== page {pg} | {name} | {time.time() - t0:.0f}s | {len(text)} अक्षर", flush=True)
            print(text[:1100], flush=True)


if __name__ == "__main__":
    main()
