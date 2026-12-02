#!/usr/bin/env python3
"""sets/<set>/questions.csv -> out/<set>/<set>.mp4  (आवाज़: Kokoro hm_omega)

Usage: python scripts/photo_video.py <set>
Kokoro की मॉडल फ़ाइलें KOKORO_DIR (डिफ़ॉल्ट: models/) में चाहिए।
आवाज़ न बने तो काम रुक जाता है; बिना आवाज़ का वीडियो नहीं बनता।
आवाज़ में प्रश्न संख्या नहीं बोली जाती।
"""
import html
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, duration, load_config, sh  # noqa: E402
from photo_extract import read_csv  # noqa: E402

L = "ABCD"
SPOKEN = ["ए", "बी", "सी", "डी"]
REPLACE = [("²", " का वर्ग "), ("³", " का घन "), ("√", " वर्गमूल "), ("%", " प्रतिशत "), ("×", " गुणा "),
           ("÷", " भाग "), ("=", " बराबर "), ("Ω", " ओम ")]
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]


def problems(rows):
    """वीडियो से पहले CSV की कमियाँ"""
    bad = []
    for r in rows:
        where = f"id {r['id']} (प्रश्न {r['qno']})"
        if r["answer"].upper() not in list(L):
            bad.append(f"{where}: answer में A, B, C या D लिखें")
        if r["type"] not in ("text", "photo"):
            bad.append(f"{where}: type में text या photo लिखें")
        elif r["type"] == "text" and not (r["question"] and all(r[k] for k in L)):
            bad.append(f"{where}: question और चारों विकल्प भरें (या type=photo करें)")
    return bad


def speakable(t):
    for a, b in REPLACE:
        t = t.replace(a, b)
    return " ".join(t.split())


def question_speech(r):
    if r["type"] == "photo":
        if r.get("speech"):            # तस्वीर वाले प्रश्न में भी साफ़ पढ़ा गया हिंदी पाठ (CSV के speech कॉलम में सुधार सकते हैं)
            return speakable(r["speech"])
        return "स्क्रीन पर दिए गए प्रश्न को ध्यान से देखिए।"
    opts = " ".join(f"विकल्प {SPOKEN[i]}, {speakable(r[k])}।" for i, k in enumerate(L))
    return f"{speakable(r['question'])} {opts}"


def answer_speech(r):
    i = L.index(r["answer"].upper())
    extra = f", {speakable(r[L[i]])}" if r["type"] == "text" else ""
    return f"सही उत्तर है विकल्प {SPOKEN[i]}{extra}।"


def slide(r, index, total, setdir, channel, font, state, timer):
    ans = r["answer"].upper()
    uri = lambda rel: (setdir / rel).resolve().as_uri()
    if state == "ans" and r.get("answer_photo"):      # प्रश्न + उसके नीचे पेज का उत्तर-बॉक्स
        body = f'<div class="mid"><img class="fill" src="{uri(r["answer_photo"])}"></div>'
    elif r["type"] == "photo":
        body = f'<div class="mid"><img class="fill" src="{uri(r["photo"])}"></div>'
    else:
        size = 58 if len(r["question"]) < 120 else 46 if len(r["question"]) < 240 else 36
        fig = f'<div class="mid"><img src="{uri(r["figure"])}"></div>' if r["figure"] else ""
        long = max(len(r[k]) for k in L) > 40
        osize = 36 if long or fig else 46
        opts = ""
        for k in L:
            c = "o" + ((" r" if k == ans else " w") if state == "ans" else "")
            opts += f'<div class="{c}" style="font-size:{osize}px"><span>{k}</span>{html.escape(r[k])}</div>'
        body = (f'<div class="q" style="font-size:{size}px">{html.escape(r["question"])}</div>{fig}'
                f'<div class="opts">{opts}</div>')
    if state == "ans":
        text = f" {html.escape(r[ans])}" if r["type"] == "text" else ""
        foot = f'<div class="ban">✓ सही उत्तर: ({ans}){text}</div>'
    else:
        foot = f'<div class="wm">{html.escape(channel)}</div>'
    tm = f'<div class="tm">{timer}</div>' if timer else ""
    return f"""<!doctype html><meta charset="utf-8"><style>*{{box-sizing:border-box;margin:0}}
body{{width:1920px;height:1080px;overflow:hidden;background:linear-gradient(135deg,#0f2a5c,#1b4b9b);color:#fff;font-family:{font};padding:34px 80px;display:flex;flex-direction:column;gap:20px}}
.top{{display:flex;justify-content:space-between;font-size:32px}}.top b{{background:#ffb703;color:#222;padding:2px 24px;border-radius:30px}}
.q{{font-weight:700;line-height:1.45}}.mid{{flex:1;min-height:0;display:flex;justify-content:center;align-items:center;background:#fff;border-radius:18px;padding:14px}}
.mid img{{max-width:100%;max-height:100%;object-fit:contain}}.mid img.fill{{width:100%;height:100%}}
.opts{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}.o{{background:#ffffff1c;border:3px solid #ffffff44;border-radius:20px;padding:14px 26px;display:flex;gap:22px;align-items:center;line-height:1.35}}
.o span{{background:#fff;color:#0f2a5c;width:60px;height:60px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none;font-size:36px}}
.o.r{{background:#1fa95b;border-color:#8dffbb}}.o.r span{{color:#1fa95b}}.o.w{{opacity:.4}}
.foot{{height:116px;margin-top:auto;display:flex;align-items:center;justify-content:space-between;gap:30px;flex:none}}
.ban{{background:#1fa95b;border-radius:18px;padding:10px 40px;font-size:44px;font-weight:700;max-height:116px;overflow:hidden}}
.wm{{font-size:30px;opacity:.75}}.tm{{margin-left:auto;width:110px;height:110px;border-radius:50%;border:10px solid #ffb703;display:flex;align-items:center;justify-content:center;font-size:54px;font-weight:700;flex:none}}</style>
<div class="top"><div>{html.escape(channel)}</div><b>{index} / {total}</b></div>{body}<div class="foot">{foot}{tm}</div>"""


def load_voice(cfg):
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    d = Path(os.environ.get("KOKORO_DIR", ROOT / "models"))
    model = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))

    def say(text, path, pad):
        audio, rate = model.create(text, voice=cfg.get("photo_voice", "hm_omega"),
                                   speed=float(cfg.get("photo_voice_speed", 0.95)), lang="hi")
        if len(audio) < rate * .3:
            raise RuntimeError(f"आवाज़ नहीं बनी: {text[:60]}")
        sf.write(path, np.concatenate([audio, np.zeros(int(rate * pad))]), rate)
        return duration(path)
    return say


def render(name):
    from playwright.sync_api import sync_playwright
    cfg = load_config()
    setdir = ROOT / "sets" / name
    rows = read_csv(setdir / "questions.csv")
    if not rows:
        raise RuntimeError("CSV में कोई प्रश्न नहीं है।")
    bad = problems(rows)
    if bad:
        raise RuntimeError("CSV अधूरी है:\n" + "\n".join(bad))
    work, out = ROOT / "work" / "photo" / name, ROOT / "out" / name
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    out.mkdir(parents=True, exist_ok=True)
    say = load_voice(cfg)
    count = int(cfg.get("countdown_seconds", 5))
    sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=1000:d=0.12", "-af", "apad", "-t", "1", str(work / "tick.wav")])
    segments = []

    def segment(png, wav, secs):
        seg = work / f"s{len(segments):05d}.mp4"
        sh(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(png), "-i", str(wav),
            "-af", "apad", "-t", f"{secs:.2f}", *ENC, str(seg)])
        segments.append(seg)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})

        def shot(r, i, state, timer):
            f = work / f"{i}_{state}_{timer or 0}.html"
            f.write_text(slide(r, i, len(rows), setdir, cfg["channel"], cfg["font"], state, timer), encoding="utf-8")
            page.goto(f.as_uri(), wait_until="load")
            page.evaluate("document.fonts.ready")
            png = f.with_suffix(".png")
            page.screenshot(path=str(png))
            return png

        for i, r in enumerate(rows, 1):
            wav = work / f"{i}_q.wav"
            secs = say(question_speech(r), wav, .8)
            if r["type"] == "photo":             # तस्वीर पढ़ने का समय
                secs = max(secs, float(cfg.get("image_question_seconds", 14)))
            segment(shot(r, i, "q", None), wav, secs)
            for c in range(count, 0, -1):
                segment(shot(r, i, "q", c), work / "tick.wav", 1)
            wav = work / f"{i}_a.wav"
            secs = say(answer_speech(r), wav, 1.5)
            segment(shot(r, i, "ans", None), wav, secs)
            print(f"{i}/{len(rows)} तैयार", flush=True)
        browser.close()

    lst = work / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segments))
    video = out / f"{name}.mp4"
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(video)])
    return video


if __name__ == "__main__":
    v = render(sys.argv[1])
    print(f"✅ {v} ({duration(v):.0f} सेकंड)")
