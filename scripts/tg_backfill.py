#!/usr/bin/env python3
"""पुराने (पहले बन चुके और अब पब्लिक) वीडियो के सवाल भी Telegram में क्वीज़ पोल बनाकर भेजता है।

  done/*.txt = हर वीडियो के सवाल; YouTube चैनल की सूची से वीडियो का लिंक मिलाया जाता है।
  python scripts/tg_backfill.py          -> सिर्फ़ जाँच (क्या-क्या भेजा जाएगा), कुछ भेजता नहीं
  python scripts/tg_backfill.py --send   -> भेजता है (हर भेजा हुआ tg_backfill.json में लिखा जाता है, दोबारा नहीं जाएगा)

env: YT_* (upload.py वाले), TG_QUIZ_BOT_TOKEN, TG_QUIZ_CHAT_ID
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import load_config  # noqa: E402
from parse_quiz import parse  # noqa: E402
import tg_quiz  # noqa: E402
import youtube_meta  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tg_backfill.json"


def channel_videos():
    from googleapiclient.discovery import build
    from upload import credentials
    yt = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    uploads = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"][
        "relatedPlaylists"]["uploads"]
    ids, page = [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        page = r.get("nextPageToken")
        if not page:
            break
    out = []
    for k in range(0, len(ids), 50):
        r = yt.videos().list(part="snippet,status", id=",".join(ids[k:k + 50])).execute()
        out += [{"id": v["id"], "title": v["snippet"]["title"], "privacy": v["status"]["privacyStatus"]}
                for v in r["items"]]
    return out


def norm(t):
    return " ".join(t.split())


def main():
    send = "--send" in sys.argv
    cfg = load_config()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"sent": []}
    skip = {i["url"] for i in tg_quiz.load()} | set(state["sent"])
    videos = channel_videos()
    by_title = {}
    for v in videos:
        by_title.setdefault(norm(v["title"]), []).append(v)
    print(f"चैनल पर {len(videos)} वीडियो मिले, पब्लिक: {sum(v['privacy'] == 'public' for v in videos)}")
    plan = []
    for f in sorted((ROOT / "done").glob("*.txt")):
        title, qs, _ = parse(f.read_text(encoding="utf-8"))
        qs = [q for q in qs if q.get("ans") is not None]
        if not qs:
            continue
        name = youtube_meta.build(cfg, title, len(qs), any(q.get("exp") for q in qs))["title"]
        hit = by_title.get(norm(name), [])
        if not hit:
            print(f"❓ नहीं मिला: {f.name} -> {name}")
            continue
        v = hit[0]
        url = f"https://youtu.be/{v['id']}"
        if v["privacy"] != "public":
            print(f"⏭  अभी पब्लिक नहीं ({v['privacy']}): {name}")
        elif url in skip:
            print(f"⏭  पहले से सूची/भेजा हुआ: {name}")
        else:
            plan.append({"url": url, "title": v["title"], "questions": qs, "file": f.name})
    print(f"\nभेजने लायक वीडियो: {len(plan)}")
    for p in plan:
        print(f"  • {p['title']}  ({len(p['questions'])} सवाल)  {p['url']}  <- {p['file']}")
    if not send:
        print("\n(जाँच-मात्र, कुछ भेजा नहीं)")
        return 0
    if not os.environ.get("TG_QUIZ_BOT_TOKEN") or not os.environ.get("TG_QUIZ_CHAT_ID"):
        print("TG_QUIZ_BOT_TOKEN / TG_QUIZ_CHAT_ID secret नहीं है — कुछ नहीं भेजा।")
        return 1
    for p in plan:
        tg_quiz.send_video(p)
        state["sent"].append(p["url"])
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
