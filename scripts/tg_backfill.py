#!/usr/bin/env python3
"""पुराने (पहले बन चुके और अब पब्लिक) वीडियो के सवाल भी Telegram में क्वीज़ पोल बनाकर भेजता है।

  tg_backfill_videos.json = (done/ की फ़ाइल -> वीडियो का लिंक), जो पुरानी upload runs के लॉग से निकाला गया है।
  python scripts/tg_backfill.py          -> सिर्फ़ जाँच (क्या-क्या भेजा जाएगा), कुछ भेजता नहीं
  python scripts/tg_backfill.py --send [--limit N]  -> भेजता है (N वीडियो तक) (हर भेजा हुआ tg_backfill.json में लिखा जाता है, दोबारा नहीं जाएगा)

env: TG_QUIZ_BOT_TOKEN, TG_QUIZ_CHAT_ID
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from parse_quiz import parse  # noqa: E402
import tg_quiz  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tg_backfill.json"


def main():
    send = "--send" in sys.argv
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 0   # एक बार में इतने वीडियो
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"sent": []}
    skip = {i["url"] for i in tg_quiz.load()} | set(state["sent"])
    videos = json.loads((ROOT / "tg_backfill_videos.json").read_text(encoding="utf-8"))
    plan = []
    for v in videos:
        f = ROOT / "done" / v["file"]
        _, qs, _ = parse(f.read_text(encoding="utf-8"))
        qs = [q for q in qs if q.get("ans") is not None]
        if not qs:
            print(f"❓ सवाल नहीं मिले: {v['file']}")
        elif v["url"] in skip:
            print(f"⏭  पहले से सूची/भेजा हुआ: {v['title']}")
        elif not tg_quiz.is_public(v["url"]):
            print(f"⏭  अभी पब्लिक नहीं: {v['title']}")
        else:
            plan.append({"url": v["url"], "title": v["title"], "questions": qs, "file": v["file"]})
    print(f"\nभेजने लायक वीडियो: {len(plan)}")
    for p in plan:
        print(f"  • {p['title']}  ({len(p['questions'])} सवाल)  {p['url']}  <- {p['file']}")
    if not send:
        print("\n(जाँच-मात्र, कुछ भेजा नहीं)")
        return 0
    if not os.environ.get("TG_QUIZ_BOT_TOKEN") or not os.environ.get("TG_QUIZ_CHAT_ID"):
        print("TG_QUIZ_BOT_TOKEN / TG_QUIZ_CHAT_ID secret नहीं है — कुछ नहीं भेजा।")
        return 1
    for p in (plan[:limit] if limit else plan):
        tg_quiz.send_video(p)
        state["sent"].append(p["url"])
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
