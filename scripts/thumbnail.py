"""YouTube थंबनेल (1280x720) के 4 डिज़ाइन। एक PDF (किताब) के सभी भागों पर एक ही डिज़ाइन और फ़ोटो रहती है।

फ़ोटो वाले 3 डिज़ाइन assets/trains/ से फ़ोटो लेते हैं; फ़ोटो न हो तो answer-sheet वाला डिज़ाइन लगता है।
config.json: thumb_exam, thumb_year, thumb_line, thumb_design (1-4 तय करना हो तो; 0 = किताब के नाम से अपने-आप)
"""
import base64
import hashlib
import html
import math
import re
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SUBJECTS = {"science": "विज्ञान", "history": "इतिहास", "geography": "भूगोल", "polity": "राजव्यवस्था",
            "economics": "अर्थशास्त्र", "maths": "गणित", "math": "गणित", "reasoning": "रीज़निंग",
            "current affairs": "करंट अफेयर्स", "chemistry": "रसायन विज्ञान",
            "physics": "भौतिकी", "biology": "जीव विज्ञान", "computer": "कंप्यूटर", "gk": "GK", "gs": "GS"}
RED = "linear-gradient(#e3120b,#990000)"


def split_title(title):
    """'Railway Science Hindi - भाग 2' -> ('विज्ञान', 2)"""
    m = re.match(r"(.*?)\s*[-–|]\s*(?:भाग|part)\s*(\d+)\s*$", title, re.I)
    name, part = (m.group(1), int(m.group(2))) if m else (title, 1)
    short = " ".join(re.sub(r"(?i)\b(railway|hindi|in|done)\b|\d+\.", " ", name).split()) or name
    for key, hindi in SUBJECTS.items():          # लंबे file नाम के अंदर विषय हो तो वही लिखो
        if re.search(rf"\b{key}\b", short.lower()):
            return hindi, part
    return short, part


def photos():
    return sorted(p for p in (ASSETS / "trains").glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))


def is_wide(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.width >= im.height * 1.3


def book_name(title):
    """'Railway Science Hindi - भाग 2' -> 'railway science hindi' (भाग हटाकर, यानी किताब का नाम)"""
    return " ".join(re.sub(r"\s*[-–|]\s*(?:भाग|part)\s*\d+\s*$", "", title, flags=re.I).lower().split())


def pick(name, wide, forced=0):
    """wide = हर फ़ोटो चौड़ी है या नहीं। लौटाता है (डिज़ाइन 1-4, फ़ोटो का क्रमांक या None)।

    चुनाव सिर्फ़ किताब के नाम से होता है, इसलिए उसके हर भाग पर वही डिज़ाइन रहता है।
    डिज़ाइन 1 और 3 पूरी चौड़ाई में फ़ोटो लगाते हैं, इसलिए उन्हें सिर्फ़ चौड़ी फ़ोटो मिलती है।
    """
    seed = hashlib.md5(name.encode("utf-8")).digest()
    design = forced if forced in (1, 2, 3, 4) else seed[0] % 4 + 1
    pool = list(range(len(wide))) if design == 2 else [i for i, w in enumerate(wide) if w]
    if design == 4 or not pool:
        return 4, None
    return design, pool[seed[1] % len(pool)]


@lru_cache(maxsize=1)
def _fonts():
    out = ""
    for w in (500, 700, 800):
        for sub, rng in (("devanagari", "U+0900-097F,U+200C-200D,U+20B9,U+25CC"), ("latin", "U+0000-00FF,U+2000-206F")):
            data = base64.b64encode((ASSETS / "fonts" / f"baloo-2-{sub}-{w}-normal.woff2").read_bytes()).decode()
            out += (f"@font-face{{font-family:BT;font-weight:{w};src:url(data:font/woff2;base64,{data});"
                    f"unicode-range:{rng}}}")
    return out


def a(x, y, style, text):
    return f'<div style="position:absolute;white-space:nowrap;line-height:1.25;left:{x}px;top:{y}px;{style}">{text}</div>'


def box(x, y, w, h, style, text=""):
    """text बॉक्स से चौड़ा हो तो अक्षर अपने-आप छोटे होते हैं (data-fit)।"""
    return a(x, y, f"width:{w}px;height:{h}px;display:flex;align-items:center;justify-content:center;{style}",
             f'<span data-fit="{w - 30}">{text}</span>' if text else "")


def left(x, y, w, style, text):
    return a(x, y, style, f'<span data-fit="{w}" style="display:inline-block">{text}</span>')


def photo(path, x, y, w, h):
    mime = "png" if path.suffix.lower() == ".png" else "jpeg"
    data = base64.b64encode(path.read_bytes()).decode()
    return a(x, y, f"width:{w}px;height:{h}px;filter:saturate(1.25) contrast(1.08);"
                   f"background:url(data:image/{mime};base64,{data}) center/cover", "")


def logo(channel):
    words = channel.split()
    return box(1130, 22, 128, 128, "border-radius:50%;background:#fff;color:#0b1a45;border:7px solid #ffb703;line-height:1;",
               f'<div style="font-size:52px;text-align:center">{html.escape(words[0])}</div>'
               f'<div style="font-size:14px">{html.escape(" ".join(words[1:]).upper())}</div>')


def cinematic(d, img):
    sh = "text-shadow:0 8px 0 #000,0 0 30px #000;"
    return (photo(img, 0, 0, 1280, 720)
            + a(0, 0, "width:1280px;height:720px;background:linear-gradient(90deg,#000000f0 0,#000c 35%,#0000 68%),"
                      "linear-gradient(0deg,#000d 0,#0000 30%)", "")
            + box(40, 34, 520, 92, "background:#c40d0d;color:#fff;font-size:62px;border-radius:14px", d["exam"])
            + left(44, 150, 760, "font-size:220px;line-height:1.15;color:#ffd000;" + sh, d["subject"])
            + left(48, 425, 760, "font-size:82px;color:#fff;" + sh, f'PRACTICE SET-{d["part"]:02d}')
            + box(48, 560, 300, 96, "background:#fff;color:#c40d0d;font-size:56px;border-radius:50px", f'{d["total"]} प्रश्न')
            + a(830, 648, "font-size:40px;color:#fff;" + sh, d["channel"].upper()) + d["logo"]), "#000"


def bold(d, img):
    return (photo(img, 620, 0, 660, 720)
            + a(0, 0, "width:780px;height:720px;background:linear-gradient(160deg,#ffd000,#ff9d00);"
                      "clip-path:polygon(0 0,100% 0,80% 100%,0 100%)", "")
            + box(36, 32, 540, 96, "background:#0b1a45;color:#fff;font-size:58px;border-radius:14px", d["exam"])
            + left(40, 125, 610, "font-size:190px;color:#0b1a45", d["subject"])
            + box(36, 385, 610, 112, "background:#c40d0d;color:#fff;font-size:66px;transform:rotate(-2deg);border:6px solid #fff",
                  "महत्वपूर्ण प्रश्न")
            + box(36, 535, 270, 110, "background:#fff;color:#c40d0d;font-size:66px;border-radius:18px", f'{d["total"]} प्रश्न')
            + box(330, 535, 270, 110, "background:#111;color:#fff;font-size:52px;border-radius:18px", f'भाग - {d["part"]:02d}')
            + a(40, 655, "font-size:34px;color:#0b1a45", d["channel"].upper()) + d["logo"]), "#0b1a45"


def bands(d, img):
    return (photo(img, 0, 150, 1280, 390)
            + box(0, 0, 1280, 150, "background:#08142f;border-bottom:9px solid #ffd000", "")
            + left(40, 15, 1060, "font-size:88px;color:#fff", f'{d["exam"]} <span style="color:#ffd000">{d["year"]}</span>')
            + box(0, 540, 1280, 180, "background:#c40d0d;border-top:9px solid #ffd000", "")
            + left(40, 565, 880, "font-size:92px;color:#fff",
                   f'{d["subject"]} <span style="color:#ffd000">&nbsp;TOP {d["total"]}&nbsp;</span> प्रश्न')
            + box(960, 585, 280, 100, "background:#fff;color:#111;font-size:54px;border-radius:50px", f'SET-{d["part"]:02d}')
            + d["logo"]), "#08142f"


def _omr(x, y, w, h, rot, opacity, title=""):
    rows = "".join(
        f'<div style="display:flex;gap:9px;margin-bottom:9px;align-items:center"><b style="width:26px">{n}.</b>'
        + "".join(f'<i style="width:24px;height:24px;border-radius:50%;border:2px solid #24407a;'
                  f'font:700 14px/20px sans-serif;text-align:center;background:{"#12264f" if k == n * 3 % 4 else "#fff"};'
                  f'color:{"#fff" if k == n * 3 % 4 else "#24407a"}">{c}</i>' for k, c in enumerate("ABCD"))
        + "</div>" for n in range(1, 9))
    head = f'<div style="font-size:26px">{title}</div>' if title else ""
    return a(x, y, f"width:{w}px;height:{h}px;overflow:hidden;background:#fff;border:2px solid #b8c4dd;"
                   f"box-shadow:0 10px 24px #0004;transform:rotate({rot}deg);opacity:{opacity};padding:14px 18px;"
                   f"font-size:20px", head + rows)


def answer_sheet(d, _img):
    rays = "".join(f'<path d="M560 300L{560 + 1100 * math.cos(i * .262):.0f} {300 + 1100 * math.sin(i * .262):.0f}"/>'
                   for i in range(24))
    bg = ('<svg width="1280" height="720" style="position:absolute;left:0;top:0">'
          f'<g stroke="#3b82f6" stroke-width="16" opacity=".09">{rays}</g>'
          '<path d="M0 720V640L260 720Z" fill="#e10600"/><path d="M1280 0H1180L1280 130Z" fill="#0b2f7a"/></svg>')
    building = ('<svg width="420" height="330" viewBox="0 0 420 330" style="position:absolute;left:860px;top:150px;opacity:.55">'
                '<g fill="#d9a77a"><path d="M110 100Q210 0 310 100Z"/><rect x="206" y="20" width="8" height="40"/>'
                '<rect x="40" y="100" width="340" height="30"/><rect x="20" y="270" width="380" height="24"/>'
                '<rect x="0" y="294" width="420" height="36"/>'
                + "".join(f'<rect x="{x}" y="130" width="18" height="140"/>' for x in range(46, 380, 39)) + "</g></svg>")
    train = ('<svg width="330" height="300" viewBox="0 0 330 300" style="position:absolute;left:0;top:100px">'
             '<path d="M40 300L235 215M140 300L262 215" stroke="#6b7280" stroke-width="9"/>'
             '<path d="M0 30L150 80Q250 115 292 180Q310 214 270 226L215 238Q120 232 0 225Z" fill="#e8eef8" stroke="#12264f" stroke-width="3"/>'
             '<path d="M0 150L215 190L285 202" stroke="#0b4fd6" stroke-width="20" fill="none"/>'
             '<path d="M0 174L215 208L280 214" stroke="#e10600" stroke-width="7" fill="none"/>'
             '<path d="M172 100Q235 125 262 164L188 154Q178 130 172 100Z" fill="#12264f"/>'
             '<g fill="#12264f"><path d="M8 72l32 9v38l-32-7z"/><path d="M52 85l30 9v34l-30-7z"/>'
             '<path d="M94 98l28 8v31l-28-6z"/><path d="M133 110l24 7v28l-24-5z"/></g>'
             '<ellipse cx="262" cy="204" rx="12" ry="7" fill="#ffe45c"/></svg>')
    red = f"background:{RED};color:#fff;border-radius:12px;border:4px solid #fff;box-shadow:0 8px 14px #0005;"
    exam = d["exam"].split(" ", 1)
    top = (box(30, 24, 250, 96, red + "font-size:62px", exam[0])
           + (box(298, 24, 300, 96, "font-size:80px", exam[1]) if len(exam) > 1 else "")
           + box(616, 24, 390, 96, red + "font-size:66px", d["year"]))

    def skew(x, y, w, h, bg_, size, text):
        return box(x, y, w, h, f"background:{bg_};font-size:{size}px;color:#fff;transform:skewX(-9deg);"
                               f"border:5px solid #fff;box-shadow:0 8px 16px #0006", text)

    lecture = box(270, 596, 460, 82, "background:#0b0f1a;color:#fff;font-size:52px;border-radius:50px;border:4px solid #fff",
                  f'▶&nbsp; LECTURE-<span style="color:#ffd000">{d["part"]:02d}</span>')
    line = d["line"].rsplit(" ", 1)
    line = f'{line[0]} <span style="color:#ffd000">{line[1]}</span>' if len(line) > 1 else line[0]
    return (bg + _omr(690, 130, 270, 230, 9, .55) + building + train + top
            + box(280, 112, 560, 268, "font-size:290px;line-height:1;color:#0b4fd6;-webkit-text-stroke:18px #fff;"
                                      "paint-order:stroke fill;filter:drop-shadow(8px 10px 0 #0b1a45)", d["subject"])
            + skew(110, 372, 760, 108, "linear-gradient(#14347f,#071540)", 76, line)
            + skew(145, 492, 660, 88, RED, 58, f'<span style="color:#ffd000">{d["total"]}</span>&nbsp;IMPORTANT प्रश्न')
            + lecture + _omr(4, 540, 205, 240, -5, 1, d["exam"]) + _omr(880, 170, 330, 440, 4, 1, "Answer Sheet")
            + d["logo"]
            + box(770, 636, 510, 84, "background:#0b0f1a;color:#fff;font-size:38px;border-top:6px solid #ffd000",
                  "BY " + d["channel"].upper())), "#e4efff"


DESIGNS = {1: cinematic, 2: bold, 3: bands, 4: answer_sheet}
FIT = """() => document.querySelectorAll('[data-fit]').forEach(e => {
  e.style.whiteSpace = 'nowrap';
  const max = +e.dataset.fit, box = e.parentElement;
  let f = parseFloat(getComputedStyle(box).fontSize);
  while (e.getBoundingClientRect().width > max && f > 24) { f -= 2; box.style.fontSize = f + 'px'; }
})"""


def fixed_html(spec, part):
    """अपनी बनी हुई तस्वीर; सिर्फ़ खाली सफ़ेद बॉक्स में भाग का नंबर। spec = {"image", "box": [x, y, w, h]}"""
    x, y, w, h = spec["box"]
    bg = photo(ASSETS.parent / spec["image"], 0, 0, 1280, 720).replace("filter:saturate(1.25) contrast(1.08);", "")
    num = box(x, y, w, h, f"font-size:{int(h * 1.05)}px;line-height:1;color:#a30f0f", str(part))
    return (f'<style>{_fonts()}</style><div id="thumb" style="width:1280px;height:720px;position:relative;'
            f'overflow:hidden;font-family:BT,sans-serif;font-weight:800">{bg}{num}</div>')


def thumb_html(cfg, title, total):
    subject, part = split_title(title)
    for key, spec in cfg.get("fixed_thumbs", {}).items():       # किताब के नाम में key हो तो वही तस्वीर
        if key.lower() in book_name(title):
            return fixed_html(spec, part)
    files = photos()
    design, i = pick(book_name(title), [is_wide(f) for f in files], int(cfg.get("thumb_design", 0)))
    data = {"subject": html.escape(subject), "part": part, "total": total, "channel": cfg["channel"],
            "exam": html.escape(cfg.get("thumb_exam", "RRB NTPC")), "year": html.escape(cfg.get("thumb_year", "2026-27")),
            "line": html.escape(cfg.get("thumb_line", "EXPECTED PAPER")), "logo": logo(cfg["channel"])}
    body, bg = DESIGNS[design](data, files[i] if i is not None else None)
    return (f'<style>{_fonts()}</style><div id="thumb" style="width:1280px;height:720px;position:relative;'
            f'overflow:hidden;background:{bg};color:#12264f;font-family:BT,\'Noto Sans Devanagari\',sans-serif;'
            f'font-weight:800">{body}</div>')
