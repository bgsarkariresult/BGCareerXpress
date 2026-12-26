#!/usr/bin/env python3
"""Shorts का 2 दिन का स्टॉक (Buffer): रोज़ 2 शॉर्ट्स (4 शेड्यूल), रोज़ ज़्यादा से ज़्यादा 2 बनती हैं।

  check    स्टॉक भरा हो (या आज 2 बन चुकी) तो  full=true  लिखता है
  record   अपलोड हुई शॉर्ट को इतिहास में लिखो; स्टॉक कम हो तो  more=true  लिखता है
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import yt_schedule  # noqa: E402
from common import ROOT, load_json  # noqa: E402

PER_DAY = 2
STOCK_DAYS = 2      # Buffer में हर channel पर सीमित scheduled post ही रह सकती हैं
STOCK_SHORTS = PER_DAY * STOCK_DAYS
DAILY_MAX = 2
HISTORY = ROOT / "shorts_history.json"
yt_schedule.SLOT_DIR = ROOT / "yt_slots"


def load():
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except Exception:
        return []


def used():
    return {h.get("key") for h in load()}


def queued(now=None):
    now = now or datetime.now(yt_schedule.IST)
    stamp = now.astimezone(yt_schedule.timezone.utc).strftime(yt_schedule.STAMP)
    return sum(1 for f in yt_schedule.SLOT_DIR.glob("buffer_*") if f.name.split("_", 1)[1] > stamp)


def made_today(now=None):
    today = (now or datetime.now(yt_schedule.IST)).strftime("%Y-%m-%d")
    return sum(1 for h in load() if h.get("date") == today)


def need_more(now=None):
    return queued(now) < STOCK_SHORTS and made_today(now) < DAILY_MAX


def output(**kw):
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
        for k, v in kw.items():
            f.write(f"{k}={v}\n")
    print(kw)


def check():
    q, m = queued(), made_today()
    output(full="true" if (q >= STOCK_SHORTS or m >= DAILY_MAX) else "false", queued=q, made_today=m)


def record(work):
    up = load_json(Path(work) / "uploaded.json")
    pick = load_json(Path(work) / "picked.json")
    data = load() + [{"date": datetime.now(yt_schedule.IST).strftime("%Y-%m-%d"), "key": pick.get("key", ""),
                      "title": pick.get("title", ""), "id": up.get("video_id", "")}]
    HISTORY.write_text(json.dumps(data[-1000:], ensure_ascii=False, indent=1), encoding="utf-8")
    output(more="true" if need_more() else "false")


if __name__ == "__main__":
    {"check": check, "record": record}[sys.argv[1]](*sys.argv[2:])
