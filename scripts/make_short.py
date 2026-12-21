#!/usr/bin/env python3
"""Short (9:16, 1 सवाल): पहले बन चुके और पब्लिक हो चुके वीडियो में से एक सवाल -> सवाल, 5 सेकंड टाइमर, उत्तर, छोटी व्याख्या।
कोई नया AI नहीं लगता: सवाल/उत्तर/व्याख्या पहले से तैयार हैं, आवाज़ मुफ़्त वाली (Madhur)।

  python scripts/make_short.py --work work/short [--voice madhur] [--no-tts]
  निकलने वाली फ़ाइलें: <work>/short.mp4, meta.json (title, description, tags, file), picked.json (कौन-सा सवाल)
  कोई सवाल न मिले तो  none=true  लिखकर सामान्य रूप से बंद।
"""
import argparse
import json
import os
import re
import shutil
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, duration, load_config, save_json, sh  # noqa: E402
from parse_quiz import parse  # noqa: E402
import make_video as mv  # noqa: E402
import shorts_stock  # noqa: E402
import tg_quiz  # noqa: E402

W, H = 1080, 1920
SPEED_UP = 1.4            # लंबे वीडियो की आवाज़ से इतनी गुना तेज़ (पहले 1.25 था)
SHORT_RATE = "+40%"       # Madhur (बैकअप आवाज़) के लिए वही तेज़ी
HOOKS = [
    "रेलवे परीक्षा में पूछा जा चुका सवाल, पाँच सेकंड में बताइए!",
    "क्या आप इसका सही जवाब जानते हैं?",
    "ज़्यादातर लोग यहाँ चूक जाते हैं, आप सही बताइए!",
    "परीक्षा से पहले यह सवाल ज़रूर देख लीजिए।",
    "सिर्फ़ पाँच सेकंड, कमेंट में अपना जवाब लिखिए!",
    "यह सवाल आपकी रैंक बदल सकता है।",
    "जल्दी बताइए, जवाब नीचे मिलेगा!",
    "आज का सवाल, तैयार हैं?",
    "बिना देखे जवाब दीजिए, चुनौती!",
    "यह सवाल बार-बार पूछा जाता है, ध्यान से देखिए।",
]
MAX_Q, MAX_OPT = 230, 70


# ---------------- कौन-सा सवाल ----------------
def pool():
    """[{url, title, qs}] — Telegram सूची के नए वीडियो + पुराने (tg_backfill_videos.json)"""
    items, seen = [], set()
    now = datetime.now(timezone.utc)
    for it in tg_quiz.load():
        try:
            due = datetime.fromisoformat(it["publish_at"].replace("Z", "+00:00"))
            if due.tzinfo is None:
                due = due.replace(tzinfo=timezone.utc)
        except Exception:  # noqa: BLE001
            due = now
        if due <= now and it["url"] not in seen:
            seen.add(it["url"])
            items.append({"url": it["url"], "title": it["title"], "qs": it["questions"]})
    f = ROOT / "tg_backfill_videos.json"
    if f.exists():
        for v in json.loads(f.read_text(encoding="utf-8")):
            if v["url"] in seen:
                continue
            seen.add(v["url"])
            _, qs, _ = parse((ROOT / "done" / v["file"]).read_text(encoding="utf-8"))
            items.append({"url": v["url"], "title": v["title"], "qs": qs})
    return items


def usable(q):
    return (q.get("ans") is not None and len(q.get("opts", [])) == 4 and len(q["q"]) <= MAX_Q
            and max(len(o) for o in q["opts"]) <= MAX_OPT)


def short_exp(exp):
    """व्याख्या के शुरुआती वाक्य (करीब 200 अक्षर तक); बहुत लंबा एक ही वाक्य हो तो व्याख्या नहीं।"""
    exp = " ".join((exp or "").split())
    if not exp:
        return ""
    sents = re.split(r"(?<=[।?!|])\s+|(?<=[a-zA-Zऀ-ॿ)]\.)\s+", exp)
    out = ""
    for s in sents:
        if out and len(out) + 1 + len(s) > 200:
            break
        out = f"{out} {s}".strip()
    return out if len(out) <= 320 else ""


def pick():
    """सबसे कम शॉर्ट्स वाला वीडियो पहले; उसमें व्याख्या वाला, अभी तक न बना सवाल।"""
    done = shorts_stock.used()
    items = pool()
    count = {it["url"]: sum(1 for k in done if k and k.startswith(it["url"] + "|")) for it in items}
    for it in sorted(items, key=lambda i: count[i["url"]]):        # sorted स्थिर है: बराबर हों तो सूची का क्रम
        cands = [(i, q) for i, q in enumerate(it["qs"]) if usable(q) and f"{it['url']}|{i}" not in done]
        cands.sort(key=lambda c: 0 if short_exp(c[1].get("exp")) else 1)
        for i, q in cands[:1]:
            if os.environ.get("SKIP_PUBLIC_CHECK") or tg_quiz.is_public(it["url"]):
                return {"key": f"{it['url']}|{i}", "url": it["url"], "video_title": it["title"], "q": q}
            print("⏭  अभी पब्लिक नहीं:", it["title"], flush=True)
            break
    return None


# ---------------- स्लाइड ----------------
def short_css(cfg):
    return f"""*{{box-sizing:border-box;margin:0;padding:0}}
:root{{--f:68px}}
body{{width:{W}px;height:{H}px;overflow:hidden;font-family:{cfg['font']};color:#fff;
 background:radial-gradient(circle at 20% 8%,#24539f 0,#102a5c 45%,#0a1a3c 100%)}}
.top{{position:absolute;left:50px;right:50px;top:60px;display:flex;justify-content:space-between;align-items:center;font-size:36px}}
.top b{{background:#ffb703;color:#1b1b1b;padding:8px 30px;border-radius:40px;font-size:38px}}
.fit{{position:absolute;left:50px;right:50px;top:180px;bottom:440px;display:flex;flex-direction:column;justify-content:center;overflow:hidden}}
.fit.tall{{bottom:230px}}
.head{{align-self:flex-start;background:#ffffff1f;border:2px solid #ffffff40;border-radius:14px;padding:6px 22px;font-size:calc(var(--f)*.58);margin-bottom:26px;color:#ffd166}}
.q{{font-weight:700;font-size:calc(var(--f)*1.12);line-height:1.42}}
.opts{{display:grid;grid-template-columns:1fr;gap:18px;margin-top:34px}}
.o{{background:#ffffff17;border:3px solid #ffffff3d;border-radius:22px;padding:16px 26px;font-size:var(--f);line-height:1.3;display:flex;align-items:center;gap:22px}}
.o span{{background:#fff;color:#102a5c;min-width:calc(var(--f)*1.4);height:calc(var(--f)*1.4);border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none}}
.o.h{{visibility:hidden}}
.o.a{{border-color:#ffb703;box-shadow:0 0 36px #ffb703aa;background:#ffffff2e}}
.o.r{{background:#1c9d55;border-color:#9dffc4;box-shadow:0 0 44px #1fa95baa}}.o.r span{{color:#1c9d55}}.o.w{{opacity:.33}}
.ansl{{align-self:flex-start;background:#1c9d55;border-radius:18px;padding:14px 28px;font-size:calc(var(--f)*.95);font-weight:700;box-shadow:0 0 34px #1fa95b88;margin-bottom:28px}}
.exph{{font-size:calc(var(--f)*.8);color:#ffb703;font-weight:700;margin-bottom:14px}}
.exp{{background:#00000038;border-left:12px solid #ffb703;border-radius:16px;padding:24px 30px;font-size:var(--f);line-height:1.55}}
.wm{{position:absolute;left:0;right:0;bottom:50px;text-align:center;font-size:36px;opacity:.85}}
.ask{{position:absolute;left:0;right:0;bottom:350px;text-align:center;font-size:46px;font-weight:700;color:#ffd166}}
.hook{{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:0 70px}}
.hook small{{font-size:42px;color:#ffb703;font-weight:700;margin-bottom:40px}}
.hook div{{font-size:88px;font-weight:700;line-height:1.35}}
.wm.cta{{color:#ffb703;font-weight:700;opacity:1;font-size:40px}}"""


def q_slide(q, cfg, state, shown=4, active=None, ask=False):
    opts = ""
    for i, t in enumerate(q["opts"]):
        c = "o" + ((" r" if i == q["ans"] else " w") if state == "ans" else "")
        if state != "ans":
            if i >= shown:
                c += " h"
            elif i == active:
                c += " a"
        tick = " ✓" if state == "ans" and i == q["ans"] else ""
        opts += f'<div class="{c}"><span>{mv.L[i]}</span><div>{mv.esc(t)}{tick}</div></div>'
    head = f'<div class="head">{mv.esc(q["head"])}</div>' if q.get("head") else ""
    asking = '<div class="ask">उत्तर कमेंट में लिखिए: A / B / C / D</div>' if ask else ""
    return (f'<div class="top"><div>{mv.esc(cfg["channel"])}</div><b>आज का सवाल</b></div>'
            f'<div class="fit">{head}<div class="q">{mv.esc(q["q"])}</div><div class="opts">{opts}</div></div>'
            f'{asking}<div class="wm">{mv.esc(cfg["channel"])}</div>')


def hook_slide(cfg, text):
    return f'<div class="hook"><small>{mv.esc(cfg["channel"])}</small><div>{mv.esc(text)}</div></div>'


def exp_slide(q, cfg, text):
    a = q["ans"]
    return (f'<div class="top"><div>{mv.esc(cfg["channel"])}</div><b>आज का सवाल</b></div>'
            f'<div class="fit tall" style="--f:58px"><div class="ansl">✓ सही उत्तर: ({mv.L[a]}) {mv.esc(q["opts"][a])}</div>'
            f'<div class="exph">व्याख्या</div><div class="exp">{mv.esc(text)}</div></div>'
            f'<div class="wm cta">पूरा वीडियो चैनल पर देखें</div>')


class VShooter(mv.Shooter):
    def shot(self, body, png, size=None):
        self.page.set_viewport_size({"width": W, "height": H})
        f = self.tmp / "slide.html"
        f.write_text(f'<!doctype html><html><meta charset="utf-8"><style>{short_css(self.cfg)}</style><body>{body}</body></html>',
                     encoding="utf-8")
        self.page.goto(f.as_uri())
        self.page.evaluate("document.fonts.ready")
        self.page.evaluate(mv.FIT_JS)
        self.page.screenshot(path=str(png))
        return png


def countdown(base, prefix, secs, fps, tick, out):
    x, y = (W - mv.TW) // 2, H - mv.TW - 110
    fc = (f"[1:v]fps=30[t];[0:v][t]overlay={x}:{y}:format=auto[v];"
          f"[2:a]aresample=44100,aformat=channel_layouts=stereo[a]")
    sh(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(base),
        "-framerate", str(fps), "-i", f"{prefix}_%03d.png", "-i", str(tick),
        "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", str(secs), *mv.ENC, str(out)])
    return out


def build(q, cfg, voice, shooter, tmp, out, hook=""):
    cs = int(cfg.get("countdown_seconds", 5))
    tick, ding = mv.sounds(tmp, cs)
    p = tmp / "s"
    segs = []
    if hook:                                                     # 1) शुरू की छोटी लाइन
        ha = voice.say(hook, f"{p}_h.wav")
        segs.append(mv.still(shooter.shot(hook_slide(cfg, hook), f"{p}_h.png"), ha, duration(ha) + 0.5,
                             f"{p}_0.mp4", lead=0.2))
    q_text = mv.speakable(q["q"])                                # 2) सवाल, फिर विकल्प एक-एक करके
    if not q_text.endswith(("।", "?", "!", ".")):
        q_text += "।"
    qa = voice.say(q_text, f"{p}_q.wav")
    segs.append(mv.still(shooter.shot(q_slide(q, cfg, "q", shown=0), f"{p}_q0.png"), qa, duration(qa) + 0.6,
                         f"{p}_1.mp4", lead=0.2))
    for i, o in enumerate(q["opts"]):
        oa = voice.say(f"{mv.SPOKEN[i]}, {mv.speakable(o)}।", f"{p}_o{i}.wav")
        segs.append(mv.still(shooter.shot(q_slide(q, cfg, "q", shown=i + 1, active=i), f"{p}_o{i}.png"), oa,
                             max(duration(oa) + 0.4, 1.2), f"{p}_1{i}.mp4", lead=0.1))
    base = shooter.shot(q_slide(q, cfg, "q", shown=4, ask=True), f"{p}_t.png")    # 3) टाइमर + कमेंट की अपील
    shooter.timer_frames(cs, f"{p}_tm", mv.TFPS)
    segs.append(countdown(base, f"{p}_tm", cs, mv.TFPS, tick, f"{p}_2.mp4"))
    a = q["ans"]                                                 # 4) उत्तर
    aa = voice.say(f"सही उत्तर है, विकल्प {mv.SPOKEN[a]}, {mv.speakable(q['opts'][a])}।", f"{p}_a.wav")
    segs.append(mv.still(shooter.shot(q_slide(q, cfg, "ans"), f"{p}_a.png"), aa, max(duration(aa) + 1.2, 3.0),
                         f"{p}_3.mp4", lead=0.8, extra=ding))
    text = short_exp(q.get("exp"))                               # 5) व्याख्या
    if text:
        ea = voice.say(f"व्याख्या। {mv.speakable(text)}", f"{p}_e.wav")
        segs.append(mv.still(shooter.shot(exp_slide(q, cfg, text), f"{p}_e.png"), ea, duration(ea) + 1.0,
                             f"{p}_4.mp4", lead=0.4))
    mv.concat(segs, out, tmp)


def meta_for(picked, cfg):
    q = picked["q"]
    first = " ".join(q["q"].split())
    title = (first[:70].rstrip() + ("…" if len(first) > 70 else "")) + " #Shorts"
    opts = "\n".join(f"{mv.L[i]}) {o}" for i, o in enumerate(q["opts"]))
    desc = (f"{first}\n{opts}\n\n💬 सही उत्तर कमेंट में लिखिए!\n\n▶️ पूरा वीडियो (सारे सवाल, व्याख्या के साथ): {picked['url']}\n\n"
            f"#Shorts #BGCareerXpress #RRB #Railway #GK #Quiz")
    return {"title": mv.yt_safe(title)[:100], "description": mv.yt_safe(desc), "tags": (cfg.get("tags") or [])[:20] + ["Shorts"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--voice", default="kokoro+madhur", choices=list(mv.VOICES))
    ap.add_argument("--no-tts", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    cfg["edge_rate"] = SHORT_RATE
    cfg["kokoro_speed"] = round(float(cfg.get("kokoro_speed", 0.95)) * SPEED_UP, 2)      # वही Kokoro आवाज़ जो लंबे वीडियो में है
    mv.PRON.update(cfg.get("pronounce", {}))
    work = Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out = work / "short.mp4"
    done_up = work / "uploaded.json"
    if out.exists() and (work / "meta.json").exists():
        print("⏭  शॉर्ट पहले से तैयार है")
        return 0
    picked = pick()
    if not picked:
        print("कोई नया सवाल/पब्लिक वीडियो नहीं मिला: आज शॉर्ट नहीं बनेगी।")
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
            f.write("none=true\n")
        return 0
    picked["hook"] = HOOKS[len(shorts_stock.load()) % len(HOOKS)]      # हर नई शॉर्ट में अगली लाइन
    print("🪝", picked["hook"], flush=True)
    print("🎯", picked["key"], "|", picked["q"]["q"][:80], flush=True)
    tmp = work / "tmp"
    tmp.mkdir(exist_ok=True)
    cfg["_title"] = picked["video_title"]
    voice = mv.Voice(args.voice, cfg, args.no_tts)
    shooter = VShooter(cfg, tmp)
    try:
        build(picked["q"], cfg, voice, shooter, tmp, out, picked["hook"])
    finally:
        shooter.close()
        voice.close()
    m = meta_for(picked, cfg)
    m.update({"file": str(out), "duration": round(duration(out), 1)})
    save_json(work / "meta.json", m)
    save_json(work / "picked.json", {"key": picked["key"], "url": picked["url"], "title": m["title"], "hook": picked["hook"]})
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"✅ शॉर्ट तैयार ({m['duration']} सेकंड): {m['title']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        raise
