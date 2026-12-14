#!/usr/bin/env python3
"""queue/ की कतार सँभालता है (Auto Quiz workflow के लिए)।

  pick            अगली सही .txt फ़ाइल चुनता है (गलत format वाली failed/ में)
  done FILE       वीडियो बन गया -> done/
  build-failed FILE   3 बार वीडियो न बने -> failed/
"""
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_config  # noqa: E402
from parse_quiz import parse, job_key  # noqa: E402
import notify  # noqa: E402

QUEUE, DONE, FAILED = ROOT / "queue", ROOT / "done", ROOT / "failed"
TRIES = QUEUE / ".attempts.json"
MAX_TRIES = 3


def natural(p):
    """2.txt, 10.txt से पहले आए"""
    return [(0, int(x), "") if x.isdecimal() else (1, 0, x.lower()) for x in re.split(r"(\d+)", p.name)]


def waiting():
    return sorted((p for p in QUEUE.glob("*") if p.is_file() and p.suffix.lower() == ".txt"), key=natural)


def tries():
    return json.loads(TRIES.read_text(encoding="utf-8")) if TRIES.exists() else {}


def forget(name):
    t = tries()
    if t.pop(name, None) is not None:
        TRIES.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")


def move(path, folder):
    folder.mkdir(exist_ok=True)
    stamp = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y%m%d-%H%M")
    shutil.move(str(path), str(folder / f"{stamp}_{path.name}"))
    forget(path.name)


def output(**kw):
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
        for k, v in kw.items():
            f.write(f"{k}={v}\n")
    print(kw)


def pick():
    voice = os.environ.get("VOICE") or load_config().get("auto_voice", "kokoro+madhur")
    for p in waiting():
        try:
            text = p.read_text(encoding="utf-8-sig")
            _, qs, warns = parse(text)
        except Exception as e:  # noqa: BLE001  एक खराब फ़ाइल कतार न रोके
            qs, warns = [], [f"{type(e).__name__}: {e}"]
        if not qs:
            move(p, FAILED)
            notify.send(f"❌ {p.name}: एक भी प्रश्न नहीं पढ़ा गया, failed/ में भेजी\n" + "\n".join(warns[:5]))
            continue
        output(file=p.relative_to(ROOT).as_posix(), key=job_key(text, voice), voice=voice)
        return
    output(file="")
    if os.environ.get("REMIND") == "1":
        notify.send("📭 BG Career Xpress: कतार खाली है। queue/ folder में प्रश्नों की .txt फ़ाइलें डालें।")


def done(name):
    p = ROOT / name
    if p.exists():
        move(p, DONE)
    left = len(waiting())
    if left < load_config().get("auto_warn_below", 4):
        notify.send(f"⚠️ कतार में सिर्फ़ {left} वीडियो के प्रश्न बचे हैं। queue/ में और फ़ाइलें डालें।")


def build_failed(name):
    p = ROOT / name
    t = tries()
    n = t.get(p.name, 0) + 1
    if n >= MAX_TRIES:
        move(p, FAILED)
        notify.send(f"❌ {p.name}: {MAX_TRIES} बार कोशिश के बाद भी वीडियो नहीं बना, failed/ में भेजी")
    else:
        t[p.name] = n
        TRIES.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    {"pick": pick, "done": done, "build-failed": build_failed}[cmd](*args)
