"""APS-DV फ़ॉन्ट PDF से निकालकर हर कोड (32-255) का चित्र और पन्ने का कच्चा टेक्स्ट बनाता है (जाँच के लिए)।"""
import sys, os, json
import fitz
from fontTools.ttLib import TTFont
import freetype
from PIL import Image, ImageDraw, ImageFont

pdf, out = sys.argv[1], sys.argv[2]
pages = [int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "11,12").split(",")]
os.makedirs(out, exist_ok=True)
doc = fitz.open(pdf)

seen = {}
for pno in list(range(0, min(len(doc), 60))) + [p - 1 for p in pages]:
    for f in doc.get_page_fonts(pno):
        xref, ext, typ, name = f[0], f[1], f[2], f[3]
        if "APS" in name.upper() and xref not in seen:
            seen[xref] = name
print("APS फ़ॉन्ट:", seen)
try:
    lab = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)
except Exception:
    lab = ImageFont.load_default()

for xref, name in seen.items():
    nm, ext, typ, data = doc.extract_font(xref)
    safe = name.replace("+", "_").replace(",", "_").replace("/", "_")
    path = os.path.join(out, f"{safe}.{ext}")
    open(path, "wb").write(data)
    print(name, ext, typ, len(data))
    try:
        tt = TTFont(path)
    except Exception as e:
        print("  fontTools खुला नहीं:", e); continue
    cm = {}
    for t in tt["cmap"].tables:
        print("  cmap", t.platformID, t.platEncID, "प्रविष्टियाँ", len(t.cmap))
        cm[(t.platformID, t.platEncID)] = t.cmap
    order = tt.getGlyphOrder()
    print("  glyphs:", len(order))
    def gname(code):
        for key, off in (((3, 0), 0xF000), ((3, 0), 0), ((1, 0), 0), ((3, 1), 0)):
            c = cm.get(key)
            if c and (code + off) in c:
                return c[code + off]
        return None
    face = freetype.Face(path)
    face.set_pixel_sizes(0, 64)
    rows = []
    CELL = 110
    img = Image.new("RGB", (16 * CELL, 14 * CELL), "white")
    d = ImageDraw.Draw(img)
    table = {}
    for code in range(32, 256):
        g = gname(code)
        r, cidx = divmod(code - 32, 16)
        x0, y0 = cidx * CELL, r * CELL
        d.rectangle([x0, y0, x0 + CELL - 1, y0 + CELL - 1], outline="#bbb")
        d.text((x0 + 4, y0 + 2), f"{code} {chr(code)}", fill="red", font=lab)
        table[code] = g
        if g is None:
            continue
        gid = order.index(g)
        try:
            face.load_glyph(gid, freetype.FT_LOAD_RENDER)
        except Exception:
            continue
        bm = face.glyph.bitmap
        if bm.width == 0 or bm.rows == 0:
            continue
        gl = Image.frombytes("L", (bm.width, bm.rows), bytes(bm.buffer)) if bm.pitch == bm.width else \
            Image.frombytes("L", (bm.pitch, bm.rows), bytes(bm.buffer)).crop((0, 0, bm.width, bm.rows))
        gl = gl.point(lambda v: 255 - v)
        px = x0 + 10 + face.glyph.bitmap_left + 12
        py = y0 + 85 - face.glyph.bitmap_top
        img.paste(gl, (max(x0 + 2, px), max(y0 + 18, py)))
    img.save(os.path.join(out, f"{safe}_glyphs.png"))
    json.dump({str(k): v for k, v in table.items()}, open(os.path.join(out, f"{safe}_codes.json"), "w"), ensure_ascii=False)
    print("  बिना नक्शे के कोड:", sum(1 for v in table.values() if v is None))

# पन्नों का कच्चा टेक्स्ट (फ़ॉन्ट के साथ) और तस्वीर
for p in pages:
    page = doc[p - 1]
    lines = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                lines.append(f'{s["font"]}\t{[round(v) for v in s["bbox"]]}\t{s["text"]}')
    open(os.path.join(out, f"page{p}_spans.txt"), "w", encoding="utf-8").write("\n".join(lines))
    page.get_pixmap(dpi=110).save(os.path.join(out, f"page{p}.png"))
print("हो गया")
