#!/usr/bin/env python3
"""साफ़ टेक्स्ट वाली PDF (प्रश्न, 4 विकल्प, "✔ उत्तर:", "तथ्य:") -> series/<नाम>/part-NN.txt, बिना AI।

  build PDF FOLDER        पूरी किताब को पार्ट में बाँटो (एक बार; pip install pymupdf)
  pick FOLDER             अगला पार्ट चुनो (workflow के लिए); सुबह के 2 वीडियो तैयार हों तो कुछ नहीं
  done FILE               अपलोड हो चुका पार्ट done/ में
"""
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json  # noqa: E402
from parse_quiz import parse, job_key  # noqa: E402
import yt_schedule  # noqa: E402
import notify  # noqa: E402

STOCK = 2          # इतने पार्ट पहले से schedule रहें
MATRA = re.compile(r" (?=[\u0901-\u0903\u093a-\u094d])")   # "वाहन ों" -> "वाहनों"
OPT = re.compile(r"\(([abcd])\)\s*")


def clean(t):
    t = MATRA.sub("", " ".join(t.split()))
    return re.sub(r"(?<=[\u0900-\u097f])- (?=[\u0900-\u097f])", "-", t).strip()      # लाइन पर टूटा "राह- वीर"


def extract(text):
    """PDF का टेक्स्ट -> [{q, opts, ans, exp}]"""
    text = re.sub(r"RRB NTPC Current Affairs \d{4}\s*•\s*Page\s*\d+", " ", text)
    text = re.sub(r"(?m)^\s*खंड\s*\d+.*$", " ", text)
    out, pos, n = [], 0, 1
    while True:
        m = re.compile(rf"(?m)^\s*{n}\.\s").search(text, pos)
        if not m:
            break
        nxt = re.compile(rf"(?m)^\s*{n + 1}\.\s").search(text, m.end())
        block = text[m.end():nxt.start() if nxt else len(text)]
        b = re.match(r"(?s)(.*?)✔\s*उत्तर\s*:\s*\(([abcd])\)(.*?)(?:तथ्य\s*:(.*))?$", block)
        if b:
            parts = OPT.split(b.group(1))
            if len(parts) == 9 and parts[1::2] == list("abcd"):
                out.append({"n": n, "q": clean(parts[0]), "opts": [clean(x) for x in parts[2::2]],
                            "ans": "abcd".index(b.group(2)), "exp": clean(b.group(4) or "")})
        pos, n = m.end(), n + 1
    return out


def to_txt(title, qs):
    lines = [title, ""]
    for i, q in enumerate(qs, 1):
        lines.append(f"{i}. {q['q']}")
        lines += [f"({c}) {o}" for c, o in zip("abcd", q["opts"])]
        lines.append(f"सही उत्तर: ({'abcd'[q['ans']]}) {q['opts'][q['ans']]}")
        if q["exp"]:
            lines.append(f"व्याख्या: {q['exp']}")
        lines.append("")
    return "\n".join(lines)


def build(pdf, folder):
    import pymupdf
    folder = ROOT / folder
    s = load_json(folder / "series.json")
    with pymupdf.open(pdf) as doc:
        qs = extract("\n".join(p.get_text() for p in doc))
    size = int(s.get("per_part", 50))
    for k in range(0, len(qs), size):
        part = k // size + 1
        (folder / f"part-{part:02d}.txt").write_text(to_txt(f"{s['title']} | Part {part}", qs[k:k + size]),
                                                     encoding="utf-8")
    print(f"{len(qs)} प्रश्न, {(len(qs) + size - 1) // size} पार्ट")


def queued(now=None):
    """आगे के कितने दिन के पार्ट schedule हो चुके हैं।"""
    stamp = (now or datetime.now(yt_schedule.IST)).astimezone(yt_schedule.timezone.utc).strftime(yt_schedule.STAMP)
    return sum(1 for f in (ROOT / "yt_slots").glob("series_*") if f.name.split("_", 1)[1] > stamp)


def output(**kw):
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
        for k, v in kw.items():
            f.write(f"{k}={v}\n")
    print(kw)


def pick(folder):
    voice = load_json(ROOT / "config.json").get("auto_voice", "kokoro+madhur")
    parts = sorted((ROOT / folder).glob("part-*.txt"))
    if not parts or queued() >= STOCK:
        output(file="", voice=voice)
        return
    text = parts[0].read_text(encoding="utf-8")
    _, qs, _ = parse(text)
    batches = [{"id": i // 5, "only": f"{i + 1}-{min(i + 5, len(qs))}"} for i in range(0, len(qs), 5)]
    output(file=parts[0].relative_to(ROOT).as_posix(), key=job_key(text, voice), voice=voice,
           batches=json.dumps(batches))


def done(name):
    p = ROOT / name
    (p.parent / "done").mkdir(exist_ok=True)
    shutil.move(str(p), str(p.parent / "done" / p.name))
    left = len(list(p.parent.glob("part-*.txt")))
    if left <= 2:
        notify.send(f"⚠️ 6 बजे वाली सीरीज़ में सिर्फ़ {left} पार्ट बचे हैं। अगली PDF डालें।")


if __name__ == "__main__":
    {"build": build, "pick": pick, "done": done}[sys.argv[1]](*sys.argv[2:])
