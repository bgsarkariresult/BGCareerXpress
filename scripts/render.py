#!/usr/bin/env python3
"""questions.json -> पूरे वीडियो (हर ~60 मिनट का एक हिस्सा) -> out/<job>/partN.mp4

Usage: python scripts/render.py jobs/ntpc_set01.json [--limit 6] [--no-tts]
  --limit N  : सिर्फ़ पहले N प्रश्न (टेस्ट के लिए)
  --no-tts   : आवाज़ की जगह चुप्पी (बिना इंटरनेट टेस्ट के लिए)
  --minutes M: हर Part की लंबाई (10/20/30/40/50/60), GitHub Actions के "minutes" से आता है
"""
import argparse
import asyncio
import hashlib
import html
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, duration, load_config, load_job, load_json, save_json, sh  # noqa: E402
from notify import send  # noqa: E402

L = "ABCD"
SPEAK = [("²", " का वर्ग "), ("³", " का घन "), ("√", " वर्गमूल "), ("cm", " सेंटीमीटर "), ("km", " किलोमीटर "),
         ("%", " प्रतिशत "), ("×", " गुणा "), ("÷", " भाग "), ("−", " ऋण "), ("=", " बराबर "),
         ("RRB", " आर आर बी "), ("NTPC", " एन टी पी सी "), ("CBT", " सी बी टी ")]
ENC = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]


def speakable(t):
    for a, b in SPEAK:
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def reads_aloud(q, cfg):
    """image mode में भी प्रश्न और 4 विकल्प बोले जाएँ या नहीं।
    q["voice"]: "read" = ज़बरदस्ती पढ़ो | "short" = सिर्फ़ \"स्क्रीन देखिए\" | (कुछ नहीं) = auto:
    टेक्स्ट पूरा हो और OCR का भरोसा अच्छा हो तभी पढ़ो।"""
    v = q.get("voice", "auto")
    if v == "short" or not cfg.get("image_read_aloud", True):
        return False
    opts = q.get("opts") or []
    full = bool(str(q.get("q", "")).strip()) and len(opts) == 4 and all(str(o).strip() for o in opts)
    if v == "read":
        return full
    flags = set(q.get("flags", []))
    bad = {"low_conf", "no_options", "empty_option"} | {f for f in flags if f.startswith("options_found")}
    return full and q.get("conf", 0) >= cfg["conf_threshold"] and not (flags & bad)


# ---------------- audio ----------------
def make_audio(text, path, cfg, no_tts):
    """Text quiz में हर segment पर Kokoro hm_omega, असफल होने पर Madhur fallback."""
    path = Path(path)
    if cfg.get("_hybrid_voice") and not no_tts:
        # Parentheses में दी गई English translation स्क्रीन पर रहेगी, आवाज़ में नहीं पढ़ी जाएगी।
        text = re.sub(r"\([^)]*[A-Za-z][^)]*\)", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        tag = hashlib.md5(f"{text}|kokoro-hm_omega".encode()).hexdigest()[:8]
        kokoro_path = path.with_name(f"{path.stem}_kokoro_{tag}.wav")
        if kokoro_path.exists() and kokoro_path.stat().st_size > 2048:
            try:
                if duration(kokoro_path) > 0.2:
                    return kokoro_path
            except Exception:
                kokoro_path.unlink(missing_ok=True)
        try:
            import numpy as np
            import soundfile as sf
            from kokoro_onnx import Kokoro
            global _KOKORO_MODEL
            if "_KOKORO_MODEL" not in globals():
                model_dir = Path(__import__("os").environ.get("KOKORO_DIR", ROOT / "models"))
                _KOKORO_MODEL = Kokoro(str(model_dir / "kokoro-v1.0.onnx"), str(model_dir / "voices-v1.0.bin"))
            audio, rate = _KOKORO_MODEL.create(text, voice="hm_omega", speed=0.95, lang="hi")
            if len(audio) < rate * 0.3:
                raise RuntimeError("Kokoro ने बहुत छोटी/खाली आवाज़ बनाई")
            sf.write(kokoro_path, np.asarray(audio, dtype=np.float32), rate)
            if duration(kokoro_path) <= 0.2:
                raise RuntimeError("Kokoro audio validation failed")
            print(f"  🔊 Kokoro hm_omega: {kokoro_path.name}", flush=True)
            return kokoro_path
        except Exception as exc:
            print(f"  ⚠️ Kokoro hm_omega असफल; इस हिस्से में Madhur fallback: {type(exc).__name__}: {exc}", flush=True)
            fallback_cfg = dict(cfg)
            fallback_cfg["_hybrid_voice"] = False
            fallback_cfg["voice"] = "hi-IN-MadhurNeural"
            return make_audio(text, path.with_name(path.stem + "_madhur.mp3"), fallback_cfg, no_tts)
    tag = hashlib.md5(f"{text}|{cfg['voice']}|{cfg['voice_rate']}".encode()).hexdigest()[:8]
    path = path.with_name(f"{path.stem}_{tag}{path.suffix}")
    if path.exists() and path.stat().st_size > 1024:
        try:
            if duration(path) > 0.2:
                return path
        except Exception:
            path.unlink(missing_ok=True)
    if no_tts:
        secs = max(1.0, len(text) * 0.075)
        sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{secs:.2f}", "-c:a", "libmp3lame", str(path)])
        return path
    if not text.strip():
        raise RuntimeError("TTS को खाली टेक्स्ट मिला।")
    import edge_tts

    temp = path.with_suffix(".partial.mp3")
    errors = []
    async def go():
        for attempt in range(5):
            try:
                temp.unlink(missing_ok=True)
                await asyncio.wait_for(
                    edge_tts.Communicate(text, cfg["voice"], rate=cfg["voice_rate"]).save(str(temp)),
                    timeout=90
                )
                if not temp.exists() or temp.stat().st_size < 1024:
                    raise RuntimeError("Edge TTS ने खाली/अधूरी audio file दी")
                if duration(temp) <= 0.2:
                    raise RuntimeError("Generated audio duration बहुत कम है")
                temp.replace(path)
                return
            except Exception as exc:
                errors.append(f"try {attempt + 1}: {type(exc).__name__}: {exc}")
                temp.unlink(missing_ok=True)
                if attempt < 4:
                    await asyncio.sleep(3 * (attempt + 1))
        raise RuntimeError("Edge TTS 5 प्रयासों के बाद भी आवाज़ नहीं बना पाया: " + " | ".join(errors[-3:]))
    try:
        asyncio.run(go())
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    print(f"  🔊 TTS audio तैयार: {path.name} ({path.stat().st_size} bytes)", flush=True)
    return path


def make_sounds(d, countdown_seconds=5):
    d.mkdir(parents=True, exist_ok=True)
    tick, ding = d / f"tick{countdown_seconds}.wav", d / "ding.wav"
    if not tick.exists():
        sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=1000:d=0.12", "-af",
            f"afade=t=out:st=0.05:d=0.07,apad=pad_dur=1,aloop=loop={max(0, countdown_seconds - 1)}:size=44100",
            "-t", str(countdown_seconds), "-ar", "44100", "-ac", "2", str(tick)])
    if not ding.exists():
        sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=880:d=0.25", "-f", "lavfi", "-i", "sine=f=1320:d=0.5",
            "-filter_complex", "[1]adelay=250|250[b];[0][b]amix=inputs=2:normalize=0,apad=pad_dur=1.2",
            "-t", "1.2", "-ar", "44100", "-ac", "2", str(ding)])
    return tick, ding


# ---------------- slides ----------------
def css(cfg):
    return f"""*{{box-sizing:border-box;margin:0}}body{{font-family:{cfg['font']};width:1920px;height:1080px;overflow:hidden}}
.s{{width:1920px;height:1080px;position:relative;background:linear-gradient(135deg,#0f2a5c,#1b4b9b);color:#fff;padding:50px 90px}}
.top{{display:flex;justify-content:space-between;font-size:34px;opacity:.95}}.top b{{background:#ffb703;color:#222;padding:6px 24px;border-radius:30px}}
.bar{{height:12px;background:#ffffff33;border-radius:8px;margin:20px 0 34px}}.bar i{{display:block;height:100%;background:#ffb703;border-radius:8px}}
.q{{font-weight:700;line-height:1.45}}.opts{{display:grid;grid-template-columns:1fr 1fr;gap:26px;margin-top:34px}}.opts.one{{grid-template-columns:1fr;gap:16px}}
.o{{background:#ffffff1c;border:3px solid #ffffff44;border-radius:22px;padding:24px 32px;font-size:52px;display:flex;align-items:center;gap:26px}}
.o span{{background:#fff;color:#0f2a5c;width:78px;height:78px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none}}
.o.r{{background:#1fa95b;border-color:#8dffbb;box-shadow:0 0 40px #1fa95b}}.o.r span{{color:#1fa95b}}.o.w{{opacity:.35}}
.timer{{position:absolute;right:90px;bottom:60px;width:140px;height:140px;border-radius:50%;border:12px solid #ffb703;display:flex;align-items:center;justify-content:center;font-size:76px;font-weight:700;background:#0f2a5c}}
.exp{{margin-top:30px;background:#00000040;border-left:10px solid #ffb703;padding:20px 30px;font-size:42px;line-height:1.5;border-radius:12px}}
.wm{{position:absolute;left:90px;bottom:34px;font-size:30px;opacity:.75}}
.card{{background:#fff;border-radius:18px;padding:14px;margin:0 auto;display:flex;justify-content:center;align-items:center;width:max-content;max-width:1740px}}
.ban{{position:absolute;left:90px;right:90px;bottom:100px;background:#1fa95b;border-radius:20px;padding:20px;text-align:center;font-size:64px;font-weight:700;box-shadow:0 0 40px #1fa95b}}"""


def slide_html(q, state, timer, cfg, total):
    n = q["n"]
    top = (f'<div class="top"><div>{html.escape(cfg["_title"])}</div><b>प्रश्न {n} / {total}</b></div>'
           f'<div class="bar"><i style="width:{100 * n / total:.1f}%"></i></div>')
    tm = f'<div class="timer">{timer}</div>' if timer else ""
    wm = f'<div class="wm">{html.escape(cfg["channel"])}</div>'
    ans = q["ans"]
    if q["mode"] == "image":
        img = (ROOT / "data" / cfg["_name"] / q["img"]).resolve()
        from PIL import Image
        with Image.open(img) as im0:
            iw, ih = im0.size
        sc = min(1700 / iw, 660 / ih, 2.6)                      # तस्वीर बड़ी करके स्क्रीन भरो
        ch = int(ih * sc) + 28
        body = (f'<div class="card" style="height:{ch}px;margin-top:{max(0, (800 - ch) // 2)}px"><img src="file://{img}" '
                f'style="width:{int(iw * sc)}px;height:{int(ih * sc)}px"></div>')
        if state == "ans" and ans is not None:
            body += f'<div class="ban">✓ सही उत्तर: ({L[ans]})</div>'
        return f'<!doctype html><meta charset="utf-8"><style>{css(cfg)}</style><div class="s">{top}{body}{tm}{wm}</div>'
    size = 60 if len(q["q"]) < 90 else 52 if len(q["q"]) < 170 else 44
    long = max(len(o) for o in q["opts"]) > 38
    opts = ""
    for i, t in enumerate(q["opts"]):
        c = "o" + ((" r" if i == ans else " w") if state == "ans" else "")
        opts += f'<div class="{c}"><span>{L[i]}</span>{html.escape(t)}{" ✓" if state == "ans" and i == ans else ""}</div>'
    if state == "exp":
        explanation = html.escape(q.get("exp", "")).replace("\n", "<br>")
        exp_size = 48 if len(q.get("exp", "")) < 240 else 40 if len(q.get("exp", "")) < 500 else 32
        return (f'<!doctype html><meta charset="utf-8"><style>{css(cfg)}</style><div class="s">{top}'
                f'<div class="q" style="font-size:54px;margin-top:90px">व्याख्या</div>'
                f'<div class="exp" style="font-size:{exp_size}px;margin-top:35px">{explanation}</div>{wm}</div>')
    exp = ""
    if state == "ans" and q.get("exp") and not cfg.get("_hybrid_voice"):
        exp = f'<div class="exp"><b>सही उत्तर: ({L[ans]})</b><br>{html.escape(q["exp"])}</div>'
    stem = html.escape(q["q"]).replace("\n", "<br>")
    return (f'<!doctype html><meta charset="utf-8"><style>{css(cfg)}</style><div class="s">{top}'
            f'<div class="q" style="font-size:{size}px">{stem}</div><div class="opts{" one" if long else ""}">{opts}</div>{exp}{tm}{wm}</div>')


def title_html(cfg, a, b):
    return (f'<!doctype html><meta charset="utf-8"><style>{css(cfg)}</style><div class="s" style="display:flex;flex-direction:column;'
            f'justify-content:center;align-items:center;text-align:center"><div style="font-size:96px;font-weight:700">{html.escape(a)}</div>'
            f'<div style="font-size:54px;margin-top:30px;color:#ffb703">{html.escape(b)}</div></div>')


# ---------------- ffmpeg segments ----------------
def seg_still(png, audio, dur, out):
    sh(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(png), "-i", str(audio),
        "-filter_complex", "[1:a]apad,aresample=44100,aformat=channel_layouts=stereo[a]", "-map", "0:v", "-map", "[a]",
        "-t", f"{dur:.2f}", *ENC, str(out)])


def seg_countdown(pngs, tick, out):
    ins = []
    for p in pngs:
        ins += ["-loop", "1", "-framerate", "30", "-t", "1", "-i", str(p)]
    n = len(pngs)
    fc = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    sh(["ffmpeg", "-y", *ins, "-i", str(tick), "-filter_complex", fc, "-map", "[v]", "-map", f"{n}:a",
        "-t", str(n), *ENC, str(out)])


# ---------------- intro ----------------
def build_intro(cfg, job, work, no_tts, pw_page, sounds_dir):
    out = work / "intro.mp4"
    if out.exists():
        return out
    ch, topic = cfg["channel"], job.get("topic", "")
    lines = [f"हैलो भाई! आपका स्वागत है अपने परिवार {ch} में।",
             f"इस वीडियो में हम {topic} से जुड़े प्रश्नों के बारे में जानेंगे।", "तो चलिए, शुरू करते हैं!"]
    caps = [f"हैलो भाई! आपका स्वागत है<br>अपने परिवार <em>{html.escape(ch)}</em> में",
            f"इस वीडियो में हम <em>{html.escape(topic)}</em> से जुड़े<br>प्रश्नों के बारे में जानेंगे", "तो चलिए, <em>शुरू करते हैं!</em>"]
    auds = [make_audio(speakable(t), work / f"intro{i}.mp3", cfg, no_tts) for i, t in enumerate(lines)]
    durs = [duration(a) for a in auds]
    starts, t = [], 2.2
    for d in durs:
        starts.append(t)
        t += d + 0.7
    total = t + 0.6
    keyf, css_caps = "", ""
    for i, (s, d) in enumerate(zip(starts, durs)):
        css_caps += f".c{i}{{animation:cap {d + .6:.2f}s {s - .2:.2f}s both}}"
    first = ch.split()[0]
    page = f"""<!doctype html><meta charset="utf-8"><style>*{{box-sizing:border-box;margin:0}}
body{{width:1920px;height:1080px;overflow:hidden;font-family:{cfg['font']};background:radial-gradient(circle at 50% 40%,#1b4b9b,#0a1c40 70%);color:#fff;position:relative}}
.lines{{position:absolute;inset:0;background:repeating-linear-gradient(115deg,transparent 0 120px,#ffffff08 120px 124px)}}
.logo{{position:absolute;left:50%;top:150px;width:300px;height:300px;margin-left:-150px;border-radius:50%;background:#ffb703;color:#0a1c40;font-size:130px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 0 80px #ffb70088;animation:pop 1s cubic-bezier(.2,1.6,.4,1) both,float 3s ease-in-out 1s infinite alternate}}
.ring{{position:absolute;left:50%;top:120px;width:360px;height:360px;margin-left:-180px;border-radius:50%;border:8px dashed #ffffff88;animation:spin 6s linear infinite}}
.name{{position:absolute;left:0;right:0;top:520px;text-align:center;font-size:110px;font-weight:700;animation:up .8s .8s both}}
.sub{{position:absolute;left:0;right:0;top:665px;text-align:center;font-size:48px;opacity:.85;animation:up .8s 1.3s both}}
.cap{{position:absolute;left:120px;right:120px;bottom:110px;text-align:center;font-size:62px;line-height:1.4;font-weight:700;background:#00000066;border-radius:24px;padding:26px 40px;opacity:0}}
.cap em{{color:#ffb703;font-style:normal}}{css_caps}
.bar{{position:absolute;left:0;bottom:0;height:10px;background:#ffb703;animation:prog {total:.2f}s linear both}}
@keyframes pop{{from{{transform:scale(0) rotate(-180deg)}}to{{transform:none}}}}@keyframes float{{to{{transform:translateY(-14px)}}}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}@keyframes up{{from{{opacity:0;transform:translateY(50px)}}to{{opacity:1;transform:none}}}}
@keyframes cap{{0%{{opacity:0;transform:translateY(30px)}}12%{{opacity:1;transform:none}}88%{{opacity:1}}100%{{opacity:0}}}}
@keyframes prog{{from{{width:0}}to{{width:100%}}}}</style><div class="lines"></div><div class="ring"></div>
<div class="logo">{html.escape(''.join(w[0] for w in ch.split()[:2]).upper())}</div><div class="name">{html.escape(ch)}</div><div class="sub">आपके अपने परिवार का चैनल</div>
{''.join(f'<div class="cap c{i}">{c}</div>' for i, c in enumerate(caps))}<div class="bar"></div>"""
    f = work / "intro.html"
    f.write_text(page, encoding="utf-8")
    pw_page.goto(f"file://{f}")
    pw_page.wait_for_timeout(300)
    fr = work / "intro_frames"
    shutil.rmtree(fr, ignore_errors=True)
    fr.mkdir()
    n = int(total * 30)
    for i in range(n):
        pw_page.evaluate("t=>document.getAnimations().forEach(a=>{a.pause();a.currentTime=t})", i / 30 * 1000)
        pw_page.screenshot(path=str(fr / f"f{i:05d}.png"))
    # आवाज़ + चाइम
    chime = work / "chime.wav"
    sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=523:d=0.2", "-f", "lavfi", "-i", "sine=f=659:d=0.2", "-f", "lavfi", "-i",
        "sine=f=784:d=0.5", "-filter_complex", "[1]adelay=200|200[b];[2]adelay=400|400[c];[0][b][c]amix=inputs=3:normalize=0",
        "-ar", "44100", "-ac", "2", str(chime)])
    ins, fc = ["-i", str(chime)], ["[0]adelay=0|0[m0]"]
    for i, (a, s) in enumerate(zip(auds, starts)):
        ins += ["-i", str(a)]
        fc.append(f"[{i + 1}]aresample=44100,aformat=channel_layouts=stereo,adelay={int(s * 1000)}|{int(s * 1000)}[m{i + 1}]")
    mix = "".join(f"[m{i}]" for i in range(len(auds) + 1)) + f"amix=inputs={len(auds) + 1}:normalize=0,apad[aout]"
    sh(["ffmpeg", "-y", *ins, "-filter_complex", ";".join(fc) + ";" + mix, "-map", "[aout]", "-t", f"{total:.2f}", str(work / "intro_audio.wav")])
    sh(["ffmpeg", "-y", "-framerate", "30", "-i", str(fr / "f%05d.png"), "-i", str(work / "intro_audio.wav"), "-t", f"{total:.2f}", *ENC, str(out)])
    shutil.rmtree(fr, ignore_errors=True)
    return out


# ---------------- main ----------------
def mmss(sec):
    sec = int(sec)
    return f"{sec // 3600:d}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-tts", action="store_true")
    ap.add_argument("--minutes", type=int, help="हर वीडियो (Part) की लंबाई मिनट में; config के video_minutes को बदल देता है")
    args = ap.parse_args()
    cfg, job = load_config(), load_job(args.job)
    if args.minutes:
        cfg["video_minutes"] = args.minutes
    print(f"हर वीडियो की लंबाई सेटिंग: {cfg['video_minutes']}", flush=True)
    name = job["name"]
    cfg["_name"], cfg["_title"] = name, job.get("title_prefix", name)
    cfg["_hybrid_voice"] = bool(job.get("hybrid_voice", False))
    if job.get("video_description"):
        cfg["video_description"] = job["video_description"]
    qs = load_json(ROOT / "data" / name / "questions.json")
    qs = [q for q in qs if not q.get("skip")]
    qs.sort(key=lambda q: q["n"])
    if not qs:
        raise RuntimeError("वीडियो बनाने के लिए कोई प्रश्न उपलब्ध नहीं है।")
    total = max(q["n"] for q in qs)
    if str(cfg.get("video_minutes", 60)).lower() == "auto":
        qcount = len(qs)
        cfg["video_minutes"] = 10 if qcount <= 30 else 20 if qcount <= 80 else 30
        print(f"Auto Part Duration चुना गया: {cfg['video_minutes']} मिनट ({qcount} प्रश्न)", flush=True)
    cfg["video_minutes"] = int(cfg.get("video_minutes", 30))
    if cfg["video_minutes"] not in (10, 20, 30, 40, 50, 60):
        raise RuntimeError("video_minutes केवल Auto या 10/20/30/40/50/60 हो सकता है।")
    if args.limit:
        qs = qs[:args.limit]
    work, out = ROOT / "work" / name / "render", ROOT / "out" / name
    work.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    tick, ding = make_sounds(work, int(cfg.get("countdown_seconds", 5)))

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})

        def shot(html_text, path):
            f = Path(str(path) + ".html")
            f.write_text(html_text, encoding="utf-8")
            page.goto(f"file://{f}")
            page.screenshot(path=str(path))
            return path

        intro = build_intro(cfg, job, work, args.no_tts, page, work)
        outro_a = make_audio(speakable(cfg["outro_text"]), work / "outro.mp3", cfg, args.no_tts)
        outro_png = shot(title_html(cfg, "धन्यवाद!", f"{cfg['channel']} को सब्सक्राइब करें"), work / "outro.png")
        outro = work / "outro.mp4"
        seg_still(outro_png, outro_a, duration(outro_a) + 1.0, outro)
        intro_d, outro_d = duration(intro), duration(outro)

        parts, cur, cur_t = [], [], intro_d + outro_d
        for q in qs:
            n = q["n"]
            segs, t = [], 0.0
            if q["mode"] == "image":
                if reads_aloud(q, cfg):          # किताब की तस्वीर दिखेगी, पर प्रश्न-विकल्प आवाज़ में भी पढ़े जाएँगे
                    opts = " ".join(f"विकल्प {L[i]}, {speakable(o)}।" for i, o in enumerate(q["opts"]))
                    text = f"प्रश्न संख्या {n}। {speakable(q['q'])} {opts}"
                else:
                    text = f"प्रश्न संख्या {n}। स्क्रीन पर दिए गए प्रश्न को ध्यान से देखिए।"
                min_t = cfg["image_question_seconds"]
            else:
                opts = " ".join(f"विकल्प {L[i]}, {speakable(o)}।" for i, o in enumerate(q["opts"]))
                text = f"प्रश्न संख्या {n}। {speakable(q['q'])} {opts}"
                min_t = cfg["min_question_seconds"]
            qa = make_audio(text, work / f"q{n}.mp3", cfg, args.no_tts)
            qd = max(duration(qa) + 1.5, min_t)
            f = work / f"q{n}_q.mp4"
            seg_still(shot(slide_html(q, "q", None, cfg, total), work / f"q{n}_q.png"), qa, qd, f)
            segs.append(f)
            t += qd
            cs = cfg["countdown_seconds"]
            cd = [shot(slide_html(q, "q", s, cfg, total), work / f"q{n}_t{s}.png") for s in range(cs, 0, -1)]
            f = work / f"q{n}_cd.mp4"
            seg_countdown(cd, tick, f)
            segs.append(f)
            t += cs
            if q["ans"] is None:
                at = "इस प्रश्न का उत्तर उपलब्ध नहीं है।"
            else:
                at = f"सही उत्तर है विकल्प {L[q['ans']]}"
                if (q["mode"] == "text" or reads_aloud(q, cfg)) and q["opts"][q["ans"]]:
                    at += f", {speakable(q['opts'][q['ans']])}"
                if q.get("exp") and not cfg.get("_hybrid_voice"):
                    at += f"। {speakable(q['exp'])}"
            aa = make_audio(at, work / f"q{n}_a.mp3", cfg, args.no_tts)
            ad = max(duration(aa) + 1.5, 4.0)
            af = work / f"q{n}_a.mp4"
            sh(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i",
                str(shot(slide_html(q, "ans", None, cfg, total), work / f"q{n}_a.png")), "-i", str(ding), "-i", str(aa),
                "-filter_complex", "[2:a]aresample=44100,aformat=channel_layouts=stereo[v];[1:a][v]amix=inputs=2:normalize=0,apad[a]",
                "-map", "0:v", "-map", "[a]", "-t", f"{ad:.2f}", *ENC, str(af)])
            segs.append(af)
            t += ad
            if q.get("exp") and cfg.get("_hybrid_voice"):
                et = speakable(q["exp"])
                ea = make_audio(et, work / f"q{n}_exp.mp3", cfg, args.no_tts)
                ed = max(duration(ea) + 1.5, 4.0)
                ep = shot(slide_html(q, "exp", None, cfg, total), work / f"q{n}_exp.png")
                ef = work / f"q{n}_exp.mp4"
                seg_still(ep, ea, ed, ef)
                segs.append(ef)
                t += ed
            if cur and cur_t + t > cfg["video_minutes"] * 60:
                parts.append(cur)
                cur, cur_t = [], intro_d + outro_d
            cur.append((n, segs, t))
            cur_t += t
            print(f"प्रश्न {n} तैयार ({t:.0f}s)", flush=True)
        if cur:
            parts.append(cur)
        browser.close()

    meta = []
    for k, part in enumerate(parts, 1):
        lst = work / f"part{k}.txt"
        stamps, at = [("Intro", 0.0)], intro_d
        files = [intro]
        for n, segs, t in part:
            if len(stamps) == 1 or (n - part[0][0]) % 5 == 0:
                stamps.append((f"प्रश्न {n}", at))
            files += segs
            at += t
        files.append(outro)
        lst.write_text("".join(f"file '{f}'\n" for f in files))
        mp4 = out / f"part{k}.mp4"
        sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(mp4)])
        a, b = part[0][0], part[-1][0]
        default_title = f"{cfg['_title']} | प्रश्न {a}-{b}" + (f" | Part {k}" if len(parts) > 1 else "")
        title_tpl = str(cfg.get("video_title", "")).strip()
        title = title_tpl.replace("{title}", str(cfg["_title"])).replace("{part}", str(k)).replace("{first}", str(a)).replace("{last}", str(b)).replace("{topic}", str(job.get("topic", ""))) if title_tpl else default_title
        default_desc = (f"{cfg['channel']} - {job.get('topic', '')} के प्रश्न, 4 विकल्प, टाइमर और सही उत्तर के साथ।\n\n"
                        "⏱ Timestamps:\n" + "\n".join(f"{mmss(s)} {lab}" for lab, s in stamps) +
                        f"\n\n📌 चैनल {cfg['channel']} को सब्सक्राइब करें और रोज़ अभ्यास करें।\n"
                        + " ".join("#" + t.replace(" ", "") for t in job.get("tags", [])))
        desc_tpl = str(cfg.get("video_description", "")).strip()
        desc = desc_tpl.replace("{title}", str(cfg["_title"])).replace("{part}", str(k)).replace("{first}", str(a)).replace("{last}", str(b)).replace("{topic}", str(job.get("topic", ""))).replace("{channel}", str(cfg["channel"])) if desc_tpl else default_desc
        thumb = None
        try:
            from playwright.sync_api import sync_playwright as sp
            with sp() as p2:
                b2 = p2.chromium.launch()
                pg2 = b2.new_page(viewport={"width": 1280, "height": 720})
                th = (f'<!doctype html><meta charset="utf-8"><body style="margin:0;width:1280px;height:720px;font-family:{cfg["font"]};'
                      f'background:linear-gradient(135deg,#0f2a5c,#1b4b9b);color:#fff;display:flex;flex-direction:column;justify-content:center;'
                      f'align-items:center;text-align:center"><div style="font-size:60px;color:#ffb703;font-weight:700">{html.escape(cfg["channel"])}</div>'
                      f'<div style="font-size:84px;font-weight:700;margin:20px 60px">{html.escape(job.get("topic", ""))}</div>'
                      f'<div style="font-size:60px;background:#ffb703;color:#222;border-radius:40px;padding:6px 40px">प्रश्न {a}-{b}</div></body>')
                tf = out / f"thumb{k}.html"
                tf.write_text(th, encoding="utf-8")
                pg2.goto(f"file://{tf}")
                thumb = out / f"thumb{k}.png"
                pg2.screenshot(path=str(thumb))
                b2.close()
                tf.unlink()
        except Exception:
            thumb = None
        meta.append(dict(part=k, file=str(mp4), title=title[:100], description=desc, tags=job.get("tags", []),
                         thumbnail=str(thumb) if thumb else None, duration=round(duration(mp4)), first=a, last=b))
        print(f"✅ {mp4.name}: {mmss(meta[-1]['duration'])}", flush=True)
    save_json(out / "meta.json", meta)


if __name__ == "__main__":
    main()
