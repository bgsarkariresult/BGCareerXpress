#!/usr/bin/env python3
"""<work>/meta.json की Short YouTube पर अपलोड: private + publishAt (YT_SCHEDULE_TIMES के अगले खाली समय पर पब्लिक)।
Usage: python scripts/upload_short.py <work>   (YT_SCHEDULE_TIMES="12:00,16:00,20:00")
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import load_config, load_json, save_json  # noqa: E402
import notify  # noqa: E402
import yt_schedule  # noqa: E402
from upload import credentials  # noqa: E402


def run(work):
    cfg, work = load_config(), Path(work)
    done_f = work / "uploaded.json"
    if done_f.exists():
        print("⏭  यह शॉर्ट पहले ही अपलोड हो चुकी है:", load_json(done_f)["url"])
        return
    m = load_json(work / "meta.json")
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    slot = yt_schedule.next_slot("short")
    body = {"snippet": {"title": m["title"], "description": m["description"], "tags": m.get("tags", [])[:25],
                        "categoryId": "27", "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": {"privacyStatus": "private" if slot else cfg.get("auto_privacy", "unlisted"),
                       "selfDeclaredMadeForKids": False}}
    if slot:
        body["status"]["publishAt"] = yt_schedule.rfc3339(slot)
        print("⏰ Schedule:", yt_schedule.label(slot), flush=True)
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(m["file"], chunksize=8 * 1024 * 1024, resumable=True,
                                                        mimetype="video/mp4"))
    resp, tries = None, 0
    while resp is None:
        try:
            _, resp = req.next_chunk()
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and tries < 8:
                tries += 1
                time.sleep(2 ** tries)
            else:
                raise
    url = f"https://youtube.com/shorts/{resp['id']}"
    save_json(done_f, {"video_id": resp["id"], "url": url, "privacy": "scheduled" if slot else "unlisted"})
    if slot:
        yt_schedule.mark_used("short", slot)
    print("✅ शॉर्ट अपलोड हो गई:", url, flush=True)
    when = yt_schedule.label(slot) if slot else "unlisted"
    notify.send(f"✅ {cfg['channel']}: शॉर्ट अपलोड ({when})\n{m['title']}\n{url}")


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except SystemExit as e:
        if e.code not in (None, 0):
            notify.send(f"❌ शॉर्ट अपलोड नहीं हुई\n{e.code}\n\n{notify.run_link()}")
        raise
    except Exception as e:
        notify.send(f"❌ शॉर्ट अपलोड में गड़बड़\n{type(e).__name__}: {str(e)[:400]}\n\n{notify.run_link()}")
        raise
