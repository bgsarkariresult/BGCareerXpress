#!/usr/bin/env python3
"""क्विज़ टेक्स्ट -> एक पूरा वीडियो (आवाज़ + 5 सेकंड टाइमर + उत्तर + व्याख्या)।

हर प्रश्न:
  स्लाइड 1  : प्रश्न + 4 विकल्प (आवाज़ में पढ़े जाते हैं) -> टाइमर -> सही विकल्प हरा, उत्तर बोला जाता है
  स्लाइड 2  : सिर्फ़ तब, जब 'व्याख्या:' लिखी हो

बीच में रुकने पर दोबारा चलाने से वहीं से शुरू होता है:
  हर प्रश्न का तैयार टुकड़ा  <work>/clips/qN.mp4  में रहता है; जो बन चुका है वह दोबारा नहीं बनता।

Usage:
  QUIZ_TEXT="..." python scripts/make_video.py --work work/abc --voice kokoro [--title "..."] [--no-tts]
"""
import argparse
import base64
import asyncio
import html
import math
import multiprocessing
import os
import re
import shutil
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, duration, load_config, save_json, sh  # noqa: E402
from parse_quiz import parse  # noqa: E402
import notify  # noqa: E402

L = "ABCD"
SPOKEN = ["ए", "बी", "सी", "डी"]
REPLACE = [("²", " का वर्ग "), ("³", " का घन "), ("√", " वर्गमूल "), ("%", " प्रतिशत "), ("×", " गुणा "),
           ("÷", " भाग "), ("=", " बराबर "), ("Ω", " ओम "), ("°C", " डिग्री सेल्सियस "), ("°", " डिग्री "),
           ("km/h", " किलोमीटर प्रति घंटा "), ("किमी/घंटा", " किलोमीटर प्रति घंटा "), ("/", " "),
           ("_", " "), ("—", ", "), ("–", ", ")]
TW, TFPS = 180, 15          # टाइमर फ़्रेम का आकार और fps
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]
# अंग्रेज़ी के बड़े अक्षर (RBI, DNA) अक्षर-अक्षर बोले जाते हैं; ये शब्द की तरह बोले जाते हैं
LETTER_NAMES = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                        ["ए", "बी", "सी", "डी", "ई", "एफ", "जी", "एच", "आई", "जे", "के", "एल", "एम", "एन", "ओ",
                         "पी", "क्यू", "आर", "एस", "टी", "यू", "वी", "डब्ल्यू", "एक्स", "वाई", "ज़ेड"]))
ACRONYM_WORDS = {"ISRO": "इसरो", "NASA": "नासा", "NATO": "नाटो", "UNESCO": "यूनेस्को", "UNICEF": "यूनिसेफ",
                 "SEBI": "सेबी", "NABARD": "नाबार्ड", "AIIMS": "एम्स", "BRICS": "ब्रिक्स", "SAARC": "सार्क",
                 "ASEAN": "आसियान", "OPEC": "ओपेक", "FIFA": "फीफा", "NITI": "नीति", "SIDBI": "सिडबी",
                 "NAFED": "नेफेड", "AIDS": "एड्स", "COVID": "कोविड", "LASER": "लेज़र", "RADAR": "रडार",
                 "SONAR": "सोनार", "UNO": "यू एन ओ", "IUPAC": "आई यू पी ए सी", "ASCII": "आस्की", "GATT": "गैट",
                 "SWIFT": "स्विफ्ट", "INTERPOL": "इंटरपोल", "NEFT": "नेफ्ट", "UPI": "यू पी आई"}
PRON = {}          # config.json -> "pronounce": {"लिखा हुआ": "ऐसे बोलो"}  (run() में भरता है)
VOICES = {"kokoro+madhur": "Kokoro, रुकने पर Madhur", "kokoro": "Kokoro hm_omega", "madhur": "hi-IN-MadhurNeural"}


# ---------------- बोलने लायक टेक्स्ट ----------------
def speakable(t):
    dev = re.compile(r"[ऀ-ॿ]")
    if "/" in t:                                     # "English / हिंदी" -> सिर्फ़ हिंदी हिस्सा बोलना
        parts = t.split("/")
        if any(dev.search(p) for p in parts) and any(re.search(r"[A-Za-z]", p) and not dev.search(p) for p in parts):
            t = " ".join(p for p in parts if dev.search(p) or not re.search(r"[A-Za-z]", p))
    if dev.search(t):                                # हिंदी हो तो ब्रैकेट वाला अंग्रेज़ी हिस्सा नहीं बोलना
        t = re.sub(r"\(\s*[^()ऀ-ॿ]*[A-Za-z][^()ऀ-ॿ]*\)", " ", t)
    t = re.sub(r"_{2,}", " रिक्त स्थान ", t)
    for a, b in sorted(PRON.items(), key=lambda kv: -len(kv[0])):      # आपकी अपनी सूची पहले
        t = t.replace(a, f" {b} ")
    for a, b in REPLACE:
        t = t.replace(a, b)
    t = pronounce(t)
    t = re.sub(r"\s+([,।?!.])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip(" ,")


def pronounce(t):
    """RBI -> आर बी आई, ISRO -> इसरो, H2O -> एच 2 ओ, विटामिन C -> विटामिन सी"""
    def acr(m):
        w = m.group(0)
        if w in ACRONYM_WORDS:
            return f" {ACRONYM_WORDS[w]} "
        return " " + " ".join(LETTER_NAMES[c] for c in w) + " "
    t = re.sub(r"(?<![A-Za-z])[A-Z]{1,8}(?![A-Za-z])", acr, t)
    t = re.sub(r"(?<=[ऀ-ॿ])(?=\d)|(?<=\d)(?=[ऀ-ॿ])", " ", t)      # "एच2ओ" -> "एच 2 ओ"
    return t


def split_text(t, first=320, rest=470):
    """लंबी व्याख्या को वाक्यों पर बाँटना: पहली स्लाइड में कम (ऊपर सही उत्तर भी है), बाकी में ज़्यादा।"""
    words_split = lambda x, n: [" ".join(x.split()[i:i + n]) for i in range(0, len(x.split()), n)]
    sents = []
    for s_ in re.split(r"(?<=[।?!|])\s+|(?<=[a-zA-Zऀ-ॿ)]\.)\s+", t.strip()):
        if len(s_) > rest:                                   # एक ही वाक्य बहुत लंबा -> शब्दों पर
            sents += words_split(s_, 55)
        elif s_:
            sents.append(s_)
    parts, cur = [], ""
    for s_ in sents:
        limit = first if not parts else rest
        if cur and len(cur) + 1 + len(s_) > limit:
            parts.append(cur)
            cur = s_
        else:
            cur = f"{cur} {s_}".strip()
    if cur:
        parts.append(cur)
    if len(parts) > 1 and len(parts[-1]) < 80:               # आख़िरी टुकड़ा बहुत छोटा हो तो पिछले में जोड़ो
        last = parts.pop()
        parts[-1] += " " + last
    return parts or [t]


# ---------------- आवाज़ ----------------
def _kokoro_worker(conn, cfg):
    """Kokoro अलग process में: अटके या memory भरे तो इसे बंद करके काम जारी रह सके।"""
    voice = Voice("kokoro", cfg)
    while True:
        text, path = conn.recv()
        try:
            voice._kokoro(text, path)
            conn.send("")
        except Exception as e:  # noqa: BLE001
            conn.send(f"{type(e).__name__}: {e}")


def low_memory(min_mb=1200):
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024 < min_mb
    except OSError:
        pass
    return False


class Voice:
    def __init__(self, kind, cfg, no_tts=False):
        self.fallback = kind == "kokoro+madhur"
        self.kind = "kokoro" if self.fallback else kind
        self.cfg, self.no_tts, self._k, self._proc, self._conn = cfg, no_tts, None, None, None
        self._kfails = 0

    def say(self, text, path):
        """text -> path (.wav)। असफल होने पर 3 बार कोशिश, फिर error (बिना आवाज़ का वीडियो नहीं बनेगा)।"""
        path = Path(path)
        text = text.strip()
        if not text:
            raise RuntimeError("आवाज़ के लिए खाली टेक्स्ट")
        if self.no_tts:
            sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t",
                f"{max(1.0, len(text) * 0.07):.2f}", str(path)])
            return path
        if self.fallback and self.kind == "kokoro":
            while self._kfails < 2:            # पूरे हिस्से में दूसरी बार रुकने पर Madhur
                try:
                    self._kokoro_guarded(text, path)
                    if duration(path) < 0.3:
                        raise RuntimeError("आवाज़ बहुत छोटी/खाली बनी")
                    return path
                except Exception as e:  # noqa: BLE001
                    self._kfails += 1
                    last = str(e) or "Kokoro process अचानक बंद हो गया"
                    print(f"  Kokoro में दिक्कत ({self._kfails}/2): {last}", flush=True)
                    self.close()
                    path.unlink(missing_ok=True)
            self.kind = "madhur"
            print("🔁 Kokoro रुक गया, यहाँ से Madhur की आवाज़", flush=True)
            notify.send(f"🔁 Kokoro रुक गया, यहाँ से Madhur की आवाज़ में काम जारी\n{last[:200]}")
        last = None
        for attempt in range(3):
            try:
                if self.kind == "kokoro":
                    self._kokoro(text, path)
                else:
                    self._edge(text, path)
                if duration(path) < 0.3:
                    raise RuntimeError("आवाज़ बहुत छोटी/खाली बनी")
                return path
            except Exception as e:  # noqa: BLE001
                last = e
                print(f"  आवाज़ में दिक्कत (कोशिश {attempt + 1}/3): {e}", flush=True)
                path.unlink(missing_ok=True)
                time.sleep(4 * (attempt + 1))
        raise RuntimeError(f"आवाज़ नहीं बनी: {last}")

    def _kokoro_guarded(self, text, path):
        if self._proc is None:
            ctx = multiprocessing.get_context("spawn")
            self._conn, child = ctx.Pipe()
            self._proc = ctx.Process(target=_kokoro_worker, args=(child, self.cfg), daemon=True)
            self._proc.start()
            child.close()
        self._conn.send((text, str(path)))
        end = time.time() + float(os.environ.get("KOKORO_TIMEOUT", 300))
        while not self._conn.poll(1):
            if not self._proc.is_alive():
                raise RuntimeError("Kokoro process बंद हो गया")
            if low_memory():
                raise RuntimeError("memory लगभग भर गई")
            if time.time() > end:
                raise RuntimeError("Kokoro तय समय में आवाज़ नहीं बना पाया")
        err = self._conn.recv()
        if err:
            raise RuntimeError(err)

    def close(self):
        if self._proc is not None:
            self._proc.kill()
            self._proc.join(10)
            self._conn.close()
            self._proc = self._conn = None

    def _kokoro(self, text, path):
        import numpy as np
        import soundfile as sf
        if self._k is None:
            from kokoro_onnx import Kokoro
            d = Path(os.environ.get("KOKORO_DIR", ROOT / "models"))
            self._k = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))
        audio, rate = self._k.create(text, voice=self.cfg.get("kokoro_voice", "hm_omega"),
                                     speed=float(self.cfg.get("kokoro_speed", 0.95)), lang="hi")
        sf.write(str(path), np.asarray(audio), rate)

    def _edge(self, text, path):
        import edge_tts
        mp3 = path.with_suffix(".mp3")
        async def speak():
            await asyncio.wait_for(edge_tts.Communicate(
                text, self.cfg.get("edge_voice", "hi-IN-MadhurNeural"), rate=self.cfg.get("edge_rate", "+0%")).save(str(mp3)), 120)

        # Playwright का अपना event loop इसी thread में चलता है, इसलिए आवाज़ अलग thread में
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(asyncio.run, speak()).result()
        sh(["ffmpeg", "-y", "-i", str(mp3), str(path)])
        mp3.unlink(missing_ok=True)


# ---------------- स्लाइड ----------------
FIT_JS = """() => {
  const box = document.querySelector('.fit'); if (!box) return;
  let f = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--f'));
  while (box.scrollHeight > box.clientHeight + 1 && f > 20) {
    f -= 1; document.documentElement.style.setProperty('--f', f + 'px');
  }
}"""


def css(cfg):
    return f"""*{{box-sizing:border-box;margin:0;padding:0}}
:root{{--f:52px}}
body{{width:1920px;height:1080px;overflow:hidden;font-family:{cfg['font']};color:#fff;
 background:radial-gradient(circle at 15% 10%,#24539f 0,#102a5c 45%,#0a1a3c 100%)}}
.s{{position:absolute;inset:0;padding:40px 80px 0}}
.top{{display:flex;justify-content:space-between;align-items:center;font-size:32px;height:64px}}
.top .t{{opacity:.9;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:1300px}}
.top b{{background:#ffb703;color:#1b1b1b;padding:6px 26px;border-radius:40px;font-size:34px}}
.bar{{height:10px;background:#ffffff26;border-radius:8px;margin:16px 0 26px}}.bar i{{display:block;height:100%;background:#ffb703;border-radius:8px}}
.fit{{position:absolute;left:80px;right:80px;top:150px;bottom:120px;display:flex;flex-direction:column;justify-content:center;overflow:hidden}}
.head{{align-self:flex-start;background:#ffffff1f;border:2px solid #ffffff40;border-radius:14px;padding:6px 22px;font-size:calc(var(--f)*.62);margin-bottom:18px;color:#ffd166}}
.q{{font-weight:700;font-size:calc(var(--f)*1.12);line-height:1.42}}
.opts{{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:34px}}
.opts.one{{grid-template-columns:1fr;gap:16px}}
.o{{background:#ffffff17;border:3px solid #ffffff3d;border-radius:22px;padding:18px 28px;font-size:var(--f);line-height:1.3;display:flex;align-items:center;gap:24px}}
.o span{{background:#fff;color:#102a5c;min-width:calc(var(--f)*1.4);height:calc(var(--f)*1.4);border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none}}
.o.r{{background:#1c9d55;border-color:#9dffc4;box-shadow:0 0 44px #1fa95baa}}.o.r span{{color:#1c9d55}}.o.w{{opacity:.33}}
.timer{{position:absolute;right:80px;bottom:30px;width:150px;height:150px;border-radius:50%;border:12px solid #ffb703;display:flex;align-items:center;justify-content:center;font-size:80px;font-weight:700;background:#0a1a3c;box-shadow:0 0 30px #ffb70066}}
.wm{{position:absolute;left:80px;bottom:36px;font-size:30px;opacity:.7}}
.ansl{{align-self:flex-start;background:#1c9d55;border-radius:18px;padding:14px 30px;font-size:calc(var(--f)*.95);font-weight:700;box-shadow:0 0 34px #1fa95b88;margin-bottom:30px}}
.exph{{font-size:calc(var(--f)*.8);color:#ffb703;font-weight:700;margin-bottom:14px}}
.exp{{background:#00000038;border-left:12px solid #ffb703;border-radius:16px;padding:26px 36px;font-size:var(--f);line-height:1.55}}
.center{{display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;height:100%}}"""


def esc(t):
    return html.escape(t)


def top(cfg, n, total):
    return (f'<div class="top"><div class="t">{esc(cfg["_title"])}</div><b>प्रश्न {n} / {total}</b></div>'
            f'<div class="bar"><i style="width:{100 * n / total:.1f}%"></i></div>')


def q_slide(q, cfg, total, state, timer=None):
    long = max(len(o) for o in q["opts"]) > 34
    opts = ""
    for i, t in enumerate(q["opts"]):
        c = "o" + ((" r" if i == q["ans"] else " w") if state == "ans" else "")
        tick = " ✓" if state == "ans" and i == q["ans"] else ""
        opts += f'<div class="{c}"><span>{L[i]}</span><div>{esc(t)}{tick}</div></div>'
    head = f'<div class="head">{esc(q["head"])}</div>' if q.get("head") else ""
    tm = f'<div class="timer">{timer}</div>' if timer else ""
    return (f'<div class="s">{top(cfg, q["_i"], total)}</div><div class="fit">{head}'
            f'<div class="q">{esc(q["q"])}</div><div class="opts{" one" if long else ""}">{opts}</div></div>'
            f'{tm}<div class="wm">{esc(cfg["channel"])}</div>')


def exp_slide(q, cfg, total, text, k=0, parts=1):
    a = q["ans"]
    ans = f'<div class="ansl">✓ सही उत्तर: ({L[a]}) {esc(q["opts"][a])}</div>' if k == 0 else ""
    head = "व्याख्या" + (f" ({k + 1}/{parts})" if parts > 1 else "")
    return (f'<div class="s">{top(cfg, q["_i"], total)}</div><div class="fit" style="--f:50px">'
            f'{ans}<div class="exph">{head}</div><div class="exp">{esc(text)}</div></div>'
            f'<div class="wm">{esc(cfg["channel"])}</div>')


def title_slide(cfg, big, small, chip=""):
    chip = f'<div style="margin-top:40px;font-size:50px;background:#ffb703;color:#1b1b1b;border-radius:50px;padding:10px 46px;font-weight:700">{esc(chip)}</div>' if chip else ""
    return (f'<div class="s center"><div style="font-size:46px;color:#ffb703;font-weight:700;margin-bottom:30px">{esc(cfg["channel"])}</div>'
            f'<div style="font-size:92px;font-weight:700;line-height:1.3;max-width:1700px">{esc(big)}</div>'
            f'<div style="font-size:50px;margin-top:30px;opacity:.9">{esc(small)}</div>{chip}</div>')


def thumb_slide(cfg, title, total, has_exp):
    """YouTube थंबनेल (1280x720): चमकीला परीक्षा-पोस्टर। assets/host.png (पारदर्शी) हो तो वह फ़ोटो भी लगती है।"""
    m = re.match(r"(.*?)\s*[-–|]\s*भाग\s*(\d+)\s*$", title)
    name, part = (m.group(1), m.group(2)) if m else (title, "1")
    big = re.sub(r"(?i)\b(railway|hindi|in)\b", "", name).strip() or name
    size = min(165 if len(big) <= 12 else 100, int(790 / (0.72 * max(map(len, big.split())))))
    exam = cfg.get("thumb_exam", "RAILWAY EXAM")
    host = ROOT / "assets" / "host.png"
    if host.exists():
        data = base64.b64encode(host.read_bytes()).decode()
        side = f'<img src="data:image/png;base64,{data}" style="position:absolute;right:20px;bottom:90px;width:420px;height:530px;object-fit:contain;object-position:bottom">'
    else:
        rows = "".join(f'<div style="display:flex;gap:16px;margin-bottom:18px"><b style="width:44px">{n}.</b>'
                       + "".join(f'<i style="width:44px;height:44px;border-radius:50%;border:3px solid #0a2a6b;font:700 24px/38px sans-serif;text-align:center;'
                                 f'background:{"#0a2a6b" if i == n % 4 else "#fff"};color:{"#fff" if i == n % 4 else "#0a2a6b"}">{x}</i>' for i, x in enumerate("ABCD"))
                       + "</div>" for n in range(1, 7))
        side = (f'<div style="position:absolute;right:56px;top:170px;background:#fff;border:6px solid #0a2a6b;border-radius:18px;padding:28px 28px 10px;'
                f'transform:rotate(4deg);box-shadow:0 14px 30px #0005;color:#0a2a6b;font-size:32px">{rows}</div>')
    train = ('<svg width="250" height="100" viewBox="0 0 250 100" style="position:absolute;left:480px;top:600px">'
             '<path d="M0 18H150Q215 24 244 72Q248 82 232 82H0Z" fill="#fff" stroke="#0a2a6b" stroke-width="5"/>'
             '<path d="M0 62H236" stroke="#e10600" stroke-width="10"/><path d="M160 29Q190 34 208 52H160Z" fill="#0a2a6b"/>'
             '<g fill="#0a2a6b"><rect x="12" y="32" width="34" height="20"/><rect x="58" y="32" width="34" height="20"/><rect x="104" y="32" width="34" height="20"/></g>'
             '<path d="M0 94H250" stroke="#333" stroke-width="6"/></svg>')
    strip = lambda text, top, bg, fs, w: (f'<div style="position:absolute;left:36px;top:{top}px;width:{w}px;height:{fs + 34}px;background:{bg};color:#fff;'
                                          f'font-size:{fs}px;font-weight:900;display:flex;align-items:center;justify-content:center;transform:skewX(-8deg);'
                                          f'border:4px solid #fff;box-shadow:0 8px 18px #0006;white-space:nowrap">{text}</div>')
    return (f'<div style="width:1280px;height:720px;position:relative;overflow:hidden;color:#0a2a6b;'
            f'background:radial-gradient(circle at 40% 40%,#fff 0,#eaf3ff 45%,#9cc4ff 100%)">'
            f'<div style="position:absolute;left:30px;top:22px;display:flex;gap:18px;font-size:66px;font-weight:900;white-space:nowrap">'
            f'<div style="background:#0a2a6b;color:#fff;border-radius:14px;padding:0 28px">{esc(exam)}</div>'
            f'<div style="background:#e10600;color:#fff;border-radius:14px;padding:0 28px">{total} प्रश्न</div></div>'
            f'<div style="position:absolute;right:30px;top:28px;background:#fff;border:5px solid #e10600;border-radius:50px;padding:6px 26px;font-size:34px;font-weight:900">{esc(cfg["channel"])}</div>'
            f'{train}'
            f'<div style="position:absolute;left:30px;width:800px;top:130px;height:250px;display:flex;align-items:center;justify-content:center;text-align:center;'
            f'font-size:{size}px;font-weight:900;line-height:1.15;text-transform:uppercase;overflow:hidden;'
            f'text-shadow:5px 5px 0 #ffd000,9px 9px 0 #0004">{esc(big)}</div>'
            f'{side}'
            + strip('<span style="color:#ffd000">IMPORTANT</span>&nbsp;QUESTIONS', 392, "#0a2a6b", 62, 770)
            + strip("✔ व्याख्या सहित" if has_exp else "✔ सही उत्तर के साथ", 500, "#e10600", 46, 640)
            + strip(f'▶ भाग - <span style="color:#ffd000">{int(part):02d}</span>', 598, "#111", 50, 430)
            + f'<div style="position:absolute;right:0;bottom:0;background:#0a2a6b;color:#fff;font-size:40px;font-weight:900;padding:14px 40px;'
              f'border-top:6px solid #ffd000;border-left:6px solid #ffd000">BY {esc(cfg["channel"].upper())}</div></div>')


class Shooter:
    def __init__(self, cfg, tmp):
        from playwright.sync_api import sync_playwright
        self.cfg, self.tmp = cfg, tmp
        self._p = sync_playwright().start()
        self._b = self._p.chromium.launch()
        self.page = self._b.new_page(viewport={"width": 1920, "height": 1080})

    def shot(self, body, png, size=(1920, 1080)):
        self.page.set_viewport_size({"width": size[0], "height": size[1]})
        f = self.tmp / "slide.html"
        f.write_text(f'<!doctype html><html><meta charset="utf-8"><style>{css(self.cfg)}</style><body>{body}</body></html>', encoding="utf-8")
        self.page.goto(f.as_uri())
        self.page.evaluate("document.fonts.ready")
        self.page.evaluate(FIT_JS)
        self.page.screenshot(path=str(png))
        return png

    def timer_frames(self, secs, prefix, fps):
        """पारदर्शी छोटे फ़्रेम: घेरा धीरे-धीरे खाली होता है, आख़िरी 2 सेकंड लाल।"""
        self.page.set_viewport_size({"width": TW, "height": TW})
        self.page.set_content(
            f'<!doctype html><html><meta charset="utf-8"><style>html,body{{margin:0;background:transparent}}'
            f'#r{{position:absolute;left:{(TW - 150) // 2}px;top:{(TW - 150) // 2}px;width:150px;height:150px;border-radius:50%;'
            f'display:flex;align-items:center;justify-content:center;font-family:{self.cfg["font"]}}}'
            f'#n{{width:118px;height:118px;border-radius:50%;background:#0a1a3c;color:#fff;font-size:72px;font-weight:700;'
            f'display:flex;align-items:center;justify-content:center}}</style><body><div id="r"><div id="n"></div></div></body></html>')
        self.page.evaluate("document.fonts.ready")
        out, n = [], secs * fps
        for f in range(n):
            left = secs - f / fps
            col = "#e63946" if left <= 2 else "#ffb703"
            self.page.evaluate("""([p, c, num]) => {
                const r = document.getElementById('r');
                r.style.background = `conic-gradient(${c} ${p}%, #ffffff2e 0)`;
                r.style.boxShadow = `0 0 26px ${c}99`;
                document.getElementById('n').textContent = num;
            }""", [round(100 * left / secs, 2), col, math.ceil(left - 1e-9)])
            png = f"{prefix}_{f:03d}.png"
            self.page.screenshot(path=png, omit_background=True)
            out.append(png)
        self.page.set_viewport_size({"width": 1920, "height": 1080})
        return out

    def close(self):
        self._b.close()
        self._p.stop()


# ---------------- ffmpeg ----------------
def sounds(d, secs):
    tick, ding = d / f"tick{secs}.wav", d / "ding.wav"
    if not tick.exists():
        sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=1000:d=0.12", "-af",
            f"afade=t=out:st=0.05:d=0.07,apad=pad_dur=1,aloop=loop={max(0, secs - 1)}:size=44100",
            "-t", str(secs), "-ar", "44100", "-ac", "2", str(tick)])
    if not ding.exists():
        sh(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=880:d=0.25", "-f", "lavfi", "-i", "sine=f=1320:d=0.5",
            "-filter_complex", "[1]adelay=250|250[b];[0][b]amix=inputs=2:normalize=0,apad=pad_dur=1.2",
            "-t", "1.2", "-ar", "44100", "-ac", "2", str(ding)])
    return tick, ding


def still(png, audio, secs, out, lead=0.3, extra=None):
    """तस्वीर + आवाज़ (lead सेकंड बाद शुरू) [+ extra आवाज़ जैसे ding शुरू में]"""
    ms = int(lead * 1000)
    if extra:
        fc = (f"[1:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[v];"
              f"[2:a]aresample=44100,aformat=channel_layouts=stereo[x];[x][v]amix=inputs=2:normalize=0,apad[a]")
        ins = ["-i", str(audio), "-i", str(extra)]
    else:
        fc = f"[1:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},apad[a]"
        ins = ["-i", str(audio)]
    sh(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(png), *ins, "-filter_complex", fc,
        "-map", "0:v", "-map", "[a]", "-t", f"{secs:.2f}", *ENC, str(out)])
    return out


def countdown(base, prefix, secs, fps, tick, out):
    """प्रश्न वाली स्लाइड पर दाएँ नीचे घटता हुआ घेरा"""
    x, y = 1920 - 80 - 150 - (TW - 150) // 2, 1080 - 30 - 150 - (TW - 150) // 2
    fc = (f"[1:v]fps=30[t];[0:v][t]overlay={x}:{y}:format=auto[v];"
          f"[2:a]aresample=44100,aformat=channel_layouts=stereo[a]")
    sh(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(base),
        "-framerate", str(fps), "-i", f"{prefix}_%03d.png", "-i", str(tick),
        "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", str(secs), *ENC, str(out)])
    return out


def concat(files, out, tmp):
    lst = tmp / f"{out.stem}_list.txt"
    lst.write_text("".join(f"file '{Path(f).resolve()}'\n" for f in files), encoding="utf-8")
    part = out.with_suffix(".part.mp4")
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(part)])
    part.replace(out)            # अधूरी फ़ाइल कभी "तैयार" न मानी जाए
    return out


# ---------------- एक प्रश्न ----------------
def build_question(q, cfg, voice, shooter, total, tmp, out):
    n, cs = q["_i"], int(cfg.get("countdown_seconds", 5))
    tick, ding = sounds(tmp, cs)
    p = tmp / f"q{n}"
    segs = []
    # 1) प्रश्न + विकल्प
    q_text = speakable(q['q'])
    if not q_text.endswith(("।", "?", "!", ".")):
        q_text += "।"
    opts = " ".join(f"{SPOKEN[i]}, {speakable(o)}।" for i, o in enumerate(q["opts"]))
    qa = voice.say(f"{q_text} विकल्प ये हैं। {opts}", f"{p}_q.wav")
    base = shooter.shot(q_slide(q, cfg, total, "q"), f"{p}_q.png")
    segs.append(still(base, qa, max(duration(qa) + 1.0, 5.0), f"{p}_1.mp4"))
    # 2) टाइमर (घटता हुआ घेरा)
    shooter.timer_frames(cs, f"{p}_t", TFPS)
    segs.append(countdown(base, f"{p}_t", cs, TFPS, tick, f"{p}_2.mp4"))
    # 3) सही उत्तर
    a = q["ans"]
    aa = voice.say(f"सही उत्तर है, विकल्प {SPOKEN[a]}, {speakable(q['opts'][a])}।", f"{p}_a.wav")
    segs.append(still(shooter.shot(q_slide(q, cfg, total, "ans"), f"{p}_a.png"), aa,
                      max(duration(aa) + 1.8, 3.5), f"{p}_3.mp4", lead=0.9, extra=ding))
    # 4) व्याख्या (हो तो)
    if q.get("exp"):
        parts = split_text(q["exp"])
        for k, part_txt in enumerate(parts):
            intro = "व्याख्या ये रही। " if k == 0 else ""
            ea = voice.say(f"{intro}{speakable(part_txt)}", f"{p}_e{k}.wav")
            segs.append(still(shooter.shot(exp_slide(q, cfg, total, part_txt, k, len(parts)), f"{p}_e{k}.png"), ea,
                              duration(ea) + (1.5 if k == len(parts) - 1 else 0.8), f"{p}_4_{k}.mp4", lead=0.5))
    concat(segs, out, tmp)
    for f in tmp.glob(f"q{n}_*"):
        f.unlink(missing_ok=True)


def mmss(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


# ---------------- YouTube title / description ----------------
def yt_safe(t):
    """YouTube title/description में < और > नहीं चलते; दिखने में वैसे ही निशान लगाते हैं।"""
    return t.replace("<", "＜").replace(">", "＞")


def clip_bytes(t, limit):
    """UTF-8 bytes के हिसाब से काटना (अक्षर बीच से नहीं टूटता)।"""
    return t.encode("utf-8")[:limit].decode("utf-8", "ignore")


def build_description(intro, stamp_lines, footer, limit=4900):
    """YouTube की सीमा 5000 bytes है। जगह कम हो तो आख़िरी timestamps पूरी लाइन समेत छूटते हैं,
    नीचे का सब्सक्राइब संदेश और hashtags बने रहते हैं।"""
    intro, footer = yt_safe(intro), yt_safe(footer)
    used = len((intro + footer).encode("utf-8"))
    kept = []
    for line in map(yt_safe, stamp_lines):
        used += len((line + "\n").encode("utf-8"))
        if used > limit:
            break
        kept.append(line)
    return clip_bytes(intro + "\n".join(kept) + footer, limit)


def batch_mode():
    return any(a == "--only" or a.startswith("--only=") for a in sys.argv)


def main():
    try:
        run()
    except SystemExit as e:
        if e.code not in (None, 0):
            if batch_mode():
                notify.send(f"⚠️ एक हिस्सा अधूरा रहा, बचे प्रश्न आख़िरी चरण में बनेंगे\n{e.code}")
                raise
            notify.send(f"❌ BG Career Xpress: वीडियो नहीं बना\n{e.code}\n\n{notify.run_link()}")
        raise
    except Exception as e:
        traceback.print_exc()
        if batch_mode():
            raise
        notify.send(f"❌ BG Career Xpress: वीडियो बनाते समय गड़बड़\n{type(e).__name__}: {str(e)[:500]}\n\n"
                    f"Actions में 'Re-run all jobs' दबाएँ, जहाँ रुका था वहीं से शुरू होगा।\n{notify.run_link()}")
        raise


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--voice", choices=list(VOICES), default="kokoro")
    ap.add_argument("--title", default="")
    ap.add_argument("--text-file")
    ap.add_argument("--no-tts", action="store_true")
    ap.add_argument("--only", default="", help="सिर्फ़ ये प्रश्न बनाओ, जैसे 11-20 (पूरा वीडियो नहीं जोड़ेगा)")
    args = ap.parse_args()

    cfg = load_config()
    raw = Path(args.text_file).read_text(encoding="utf-8") if args.text_file else os.environ.get("QUIZ_TEXT", "")
    title, qs, warns = parse(raw)
    title = args.title.strip() or title or cfg.get("default_title", "महत्वपूर्ण प्रश्न")
    cfg["_title"] = title
    PRON.update(cfg.get("pronounce", {}))
    work = Path(args.work).resolve()
    clips, tmp = work / "clips", work / "tmp"
    clips.mkdir(parents=True, exist_ok=True)
    tmp.mkdir(parents=True, exist_ok=True)
    for i, q in enumerate(qs, 1):
        q["_i"] = i
    save_json(work / "parsed.json", {"title": title, "warnings": warns, "questions": qs})
    for w in warns:
        print("⚠️", w, flush=True)
    if not qs:
        raise SystemExit("❌ एक भी सही प्रश्न नहीं मिला। ऊपर की चेतावनी देखें।")
    total = len(qs)
    todo, extras = qs, True
    if args.only:
        first, last = map(int, args.only.split("-"))
        todo, extras = [q for q in qs if first <= q["_i"] <= last], first == 1
    print(f"📋 {title} — {total} प्रश्न, आवाज़: {VOICES[args.voice]}", flush=True)
    ready = sum((clips / f"q{q['_i']}.mp4").exists() for q in todo)
    has_exp_n = sum(1 for q in qs if q.get("exp"))
    start = (f"🎬 BG Career Xpress: काम शुरू\n📋 {title}\n❓ {total} प्रश्न मिले (व्याख्या वाले: {has_exp_n})\n🔊 आवाज़: {VOICES[args.voice]}")
    if ready:
        start += f"\n♻️ {ready} प्रश्न पिछली बार के बने हुए हैं, वहीं से आगे"
    if warns:
        start += "\n\n⚠️ छोड़े गए:\n" + "\n".join("• " + w for w in warns[:15])
    part = f" (प्रश्न {args.only})" if args.only else ""
    if not args.only:
        notify.send(start + (f"\n\n{notify.run_link()}" if notify.run_link() else ""))
    goal = len(todo)
    prog = notify.send(f"⏳ वीडियो बन रहा है{part}\n{notify.bar(ready, goal)}")

    voice = Voice(args.voice, cfg, args.no_tts)
    shooter = Shooter(cfg, tmp)
    failed = []
    try:
        intro = clips / "intro.mp4"
        if extras and not intro.exists():
            ia = voice.say(f"नमस्कार! {cfg['channel']} में आपका स्वागत है। आज हम {speakable(title)} के {total} महत्वपूर्ण प्रश्न देखेंगे। "
                           "हर प्रश्न के बाद पाँच सेकंड का समय मिलेगा, उत्तर सोचिए और कमेंट में लिखिए। तो चलिए, शुरू करते हैं!", tmp / "intro.wav")
            still(shooter.shot(title_slide(cfg, title, "आज के महत्वपूर्ण प्रश्न", f"{total} प्रश्न"), tmp / "intro.png"),
                  ia, duration(ia) + 1.2, tmp / "intro_s.mp4", lead=0.5)
            (tmp / "intro_s.mp4").replace(intro)
        outro = clips / "outro.mp4"
        if extras and not outro.exists():
            oa = voice.say(cfg["outro_text"], tmp / "outro.wav")
            still(shooter.shot(title_slide(cfg, "धन्यवाद!", f"{cfg['channel']} को सब्सक्राइब करें"), tmp / "outro.png"),
                  oa, duration(oa) + 1.5, tmp / "outro_s.mp4", lead=0.4)
            (tmp / "outro_s.mp4").replace(outro)

        for q in todo:
            out = clips / f"q{q['_i']}.mp4"
            if out.exists():
                print(f"⏭  प्रश्न {q['_i']} पहले से तैयार है", flush=True)
                continue
            try:
                build_question(q, cfg, voice, shooter, total, tmp, out)
                print(f"✅ प्रश्न {q['_i']}/{total} तैयार", flush=True)
                ready += 1
                notify.edit(prog, f"⏳ वीडियो बन रहा है{part}\n{notify.bar(ready, goal)}\n✅ अभी बना: प्रश्न {q['_i']}"
                            + (f"\n❌ नहीं बने: {failed}" if failed else ""))
            except Exception as e:  # noqa: BLE001  एक प्रश्न अटके तो बाकी बनते रहें
                traceback.print_exc()
                failed.append(q["_i"])
                print(f"❌ प्रश्न {q['_i']} नहीं बना: {e}", flush=True)
                notify.edit(prog, f"⏳ वीडियो बन रहा है{part}\n{notify.bar(ready, goal)}\n❌ नहीं बने: {failed}")
    finally:
        shooter.close()
        voice.close()

    if failed:
        save_json(work / "status.json", {"ok": False, "failed": failed, "total": total})
        raise SystemExit(f"❌ {len(failed)} प्रश्न नहीं बने: {failed}. बाकी सब सेव हैं — workflow दोबारा चलाएँ, वहीं से शुरू होगा।")

    if args.only:
        shutil.rmtree(tmp, ignore_errors=True)
        notify.edit(prog, f"✅ हिस्सा तैयार{part}\n{notify.bar(goal, goal)}")
        return

    # पूरा वीडियो
    files = [clips / "intro.mp4"] + [clips / f"q{q['_i']}.mp4" for q in qs] + [clips / "outro.mp4"]
    final = work / "video.mp4"
    concat(files, final, tmp)
    at, stamps = duration(files[0]), [("शुरुआत", 0.0)]
    for q, f in zip(qs, files[1:-1]):
        stamps.append((f"प्रश्न {q['_i']}: {q['head'] or q['q']}"[:90], at))
        at += duration(f)

    has_exp = any(q.get("exp") for q in qs)
    suffix = " (व्याख्या सहित)" if has_exp and "व्याख्या" not in title else ""
    if title == cfg.get("default_title", "महत्वपूर्ण प्रश्न"):
        yt_title = f"{total} महत्वपूर्ण प्रश्न{suffix} | {cfg['channel']}"
    else:
        yt_title = f"{title} | {total} महत्वपूर्ण प्रश्न{suffix}"
    if len(yt_title) > 100:
        yt_title = title[:100]
    yt_title = yt_safe(yt_title)
    desc = build_description(f"{title} — {total} महत्वपूर्ण प्रश्न, 4 विकल्प, 5 सेकंड टाइमर और सही उत्तर" + (" व्याख्या के साथ" if has_exp else "") + "।\n\n"
            "⏱ Timestamps:\n",
            [f"{mmss(s)} {lab}" for lab, s in stamps],
            f"\n\n📌 {cfg['channel']} को सब्सक्राइब करें और रोज़ अभ्यास करें।\n" +
            " ".join(cfg.get("hashtags", [])))
    thumb = work / "thumb.png"
    try:
        sh2 = Shooter(cfg, tmp)
        sh2.shot(thumb_slide(cfg, title, total, has_exp), thumb, size=(1280, 720))
        sh2.close()
    except Exception as e:  # noqa: BLE001
        print("थंबनेल नहीं बना:", e)
        thumb = None
    save_json(work / "meta.json", {"file": str(final.resolve()), "title": yt_title, "description": desc,
                                   "tags": cfg.get("tags", []), "thumbnail": str(thumb.resolve()) if thumb else None,
                                   "duration": round(duration(final)), "count": total, "warnings": warns})
    save_json(work / "status.json", {"ok": True, "failed": [], "total": total})
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"🎬 वीडियो तैयार: {final} ({mmss(duration(final))})", flush=True)
    notify.edit(prog, f"✅ सभी {total} प्रश्न बन गए\n{notify.bar(total, total)}")
    mb = final.stat().st_size / 1024 / 1024
    notify.send(f"🎞 वीडियो तैयार: {mmss(duration(final))} मिनट, {mb:.0f} MB\n📌 {yt_title}")


if __name__ == "__main__":
    main()
