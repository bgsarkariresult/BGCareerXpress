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
    import json
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    scope = ["https://www.googleapis.com/auth/youtube.upload"]
    # New JSON secrets: YT_CLIENT = downloaded OAuth client JSON; YT_TOKEN = token/credentials JSON.
    if os.environ.get("YT_CLIENT") and os.environ.get("YT_TOKEN"):
        client_data = json.loads(os.environ["YT_CLIENT"])
        token_data = json.loads(os.environ["YT_TOKEN"])
        client = client_data.get("installed") or client_data.get("web") or client_data
        token = token_data.get("credentials", token_data)
        creds = Credentials(
            token=token.get("token") or token.get("access_token"),
            refresh_token=token.get("refresh_token"),
            token_uri=token.get("token_uri") or client.get("token_uri") or "https://oauth2.googleapis.com/token",
            client_id=token.get("client_id") or client.get("client_id"),
            client_secret=token.get("client_secret") or client.get("client_secret"),
            scopes=token.get("scopes") or scope
        )
        if not creds.refresh_token or not creds.client_id or not creds.client_secret:
            raise RuntimeError("YT_CLIENT और YT_TOKEN JSON में OAuth client और refresh_token की जानकारी पूरी नहीं है।")
    else:
        required = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
        missing = [k for k in required if not os.environ.get(k)]
        if missing:
            raise RuntimeError("YouTube secrets missing: " + ", ".join(missing) +
                               " (या YT_CLIENT और YT_TOKEN JSON secrets दें)")
        creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                            token_uri="https://oauth2.googleapis.com/token",
                            client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
                            scopes=scope)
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
