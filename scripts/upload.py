#!/usr/bin/env python3
"""out/<job>/meta.json के सारे हिस्से YouTube पर अपलोड करता है।
Usage: python scripts/upload.py jobs/ntpc_set01.json
Secrets (env): YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_config, load_job, load_json, save_json  # noqa: E402
from notify import send  # noqa: E402


def service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
                        scopes=["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"])
    return build("youtube", "v3", credentials=creds)


def upload_one(yt, m, cfg):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    body = {"snippet": {"title": m["title"], "description": m["description"], "tags": m["tags"][:25],
                        "categoryId": "27", "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},   # 27 = Education
            "status": {"privacyStatus": cfg.get("privacy", "private"), "selfDeclaredMadeForKids": False}}
    media = MediaFileUpload(m["file"], chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp, tries = None, 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            if status:
                print(f"  {int(status.progress() * 100)}%", flush=True)
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and tries < 8:
                tries += 1
                time.sleep(2 ** tries)
            else:
                raise
    vid = resp["id"]
    if m.get("thumbnail") and Path(m["thumbnail"]).exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(m["thumbnail"])).execute()
        except Exception as e:  # थंबनेल के लिए चैनल verified होना चाहिए
            print("थंबनेल नहीं लगा:", e)
    if cfg.get("playlist_id"):
        try:
            yt.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": cfg["playlist_id"],
                                      "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
        except Exception as e:
            print("प्लेलिस्ट में नहीं जुड़ा:", e)
    return vid


def main():
    cfg, job = load_config(), load_job(sys.argv[1])
    out = ROOT / "out" / job["name"]
    meta = load_json(out / "meta.json")
    yt = service()
    done = []
    for m in meta:
        print("अपलोड:", m["title"], flush=True)
        vid = upload_one(yt, m, cfg)
        done.append({**m, "video_id": vid, "url": f"https://youtu.be/{vid}"})
        save_json(out / "uploaded.json", done)
    lines = "\n".join(f"• Part {d['part']}: {d['url']}" for d in done)
    send(f"✅ {cfg['channel']}: वीडियो अपलोड हो गया ({cfg.get('privacy', 'private')})\n{lines}")


if __name__ == "__main__":
    main()
