#!/usr/bin/env python3
"""<work>/meta.json वाला वीडियो YouTube पर अपलोड करता है (default: unlisted)।

Secrets — इनमें से कोई भी तरीका चलेगा:
  1) YT_CLIENT  = client_secret....json फ़ाइल का पूरा text
     YT_TOKEN   = token.json का पूरा text  (या सिर्फ़ refresh token)
  2) YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN  अलग-अलग

Usage: python scripts/upload.py <work> [--privacy unlisted]
दोबारा चलाने पर, अगर वीडियो पहले ही अपलोड हो चुका है तो दोबारा अपलोड नहीं होगा।
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import load_config, load_json, save_json  # noqa: E402
import notify  # noqa: E402
import yt_schedule  # noqa: E402
import tg_quiz  # noqa: E402
from notify import send  # noqa: E402

def _json(name):
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return {}, ""
    try:
        d = json.loads(raw)
        if isinstance(d, dict):
            for k in ("installed", "web"):
                if isinstance(d.get(k), dict):
                    d = {**d, **d[k]}
            return d, raw
    except json.JSONDecodeError:
        pass
    return {}, raw


def credentials():
    client, _ = _json("YT_CLIENT")
    token, token_raw = _json("YT_TOKEN")
    cid = os.environ.get("YT_CLIENT_ID", "").strip() or client.get("client_id") or token.get("client_id")
    csec = os.environ.get("YT_CLIENT_SECRET", "").strip() or client.get("client_secret") or token.get("client_secret")
    rtok = (os.environ.get("YT_REFRESH_TOKEN", "").strip() or token.get("refresh_token")
            or (token_raw if token_raw and not token else ""))
    missing = [n for n, v in (("client_id", cid), ("client_secret", csec), ("refresh_token", rtok)) if not v]
    if missing:
        raise SystemExit("❌ YouTube secrets अधूरे हैं, नहीं मिला: " + ", ".join(missing) +
                         "\n   YT_CLIENT (client_secret JSON) + YT_TOKEN (token JSON) डालें, "
                         "या YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN।")
    from google.oauth2.credentials import Credentials
    scopes = token.get("scopes") or None          # token जितनी अनुमति वाला है, उतनी ही माँगो
    if isinstance(scopes, str):
        scopes = scopes.split()
    return Credentials(None, refresh_token=rtok, client_id=cid, client_secret=csec,
                       token_uri=token.get("token_uri") or client.get("token_uri") or "https://oauth2.googleapis.com/token",
                       scopes=scopes)


def in_playlist(yt, pid, vid):
    try:
        return bool(yt.playlistItems().list(part="id", playlistId=pid, videoId=vid, maxResults=1).execute().get("items"))
    except Exception as e:  # noqa: BLE001  अभी-अभी बनी playlist कुछ सेकंड "नहीं मिली" रहती है
        if "playlistNotFound" in str(e) or "cannot be found" in str(e):
            return False
        raise


def add_video(yt, pid, vid, wait=10):
    """YouTube कभी-कभी (नई playlist पर) 409 देता है जबकि वीडियो जुड़ा नहीं होता: जाँचकर दोबारा कोशिश।"""
    for attempt in range(4):
        try:
            yt.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": pid,
                                      "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
            return
        except Exception as e:  # noqa: BLE001
            if not any(w in str(e) for w in ("alreadyExists", "SERVICE_UNAVAILABLE", "playlistNotFound", "cannot be found")):
                raise
            if in_playlist(yt, pid, vid):      # सचमुच पहले से जुड़ा है
                return
            if attempt == 3:
                raise
            time.sleep(wait * (attempt + 1))


def find_or_create_playlist(yt, title, privacy="public"):
    """इसी नाम की playlist हो तो उसका id, नहीं तो नई बनाओ।"""
    page = None
    while True:
        res = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=page).execute()
        for item in res.get("items", []):
            if item["snippet"]["title"] == title:
                return item["id"]
        page = res.get("nextPageToken")
        if not page:
            break
    body = {"snippet": {"title": title, "defaultLanguage": "hi"}, "status": {"privacyStatus": privacy}}
    return yt.playlists().insert(part="snippet,status", body=body).execute()["id"]


def add_to_playlist(yt, pid, vid, tries=4):
    """409 आने पर जाँचो कि वीडियो जुड़ा या नहीं; न जुड़ा हो तो थोड़ा रुककर दोबारा कोशिश करो।"""
    body = {"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}
    for attempt in range(1, tries + 1):
        try:
            yt.playlistItems().insert(part="snippet", body=body).execute()
            return
        except Exception as e:  # noqa: BLE001
            if getattr(getattr(e, "resp", None), "status", None) != 409:
                raise
            try:
                if yt.playlistItems().list(part="id", playlistId=pid, videoId=vid).execute().get("items"):
                    return
            except Exception as check:  # noqa: BLE001  नई playlist पर जाँच भी फ़ेल हो सकती है
                print("playlist जाँच नहीं हुई:", check)
            if attempt == tries:
                raise
            time.sleep(5 * attempt)


def add_to_playlists(yt, cfg, meta, vid, privacy):
    """किताब वाली playlist और config की playlist_id में जोड़ो। न जुड़े तो वीडियो अपलोड फिर भी पूरा माना जाता है।"""
    try:
        ids = [cfg.get("playlist_id")]
        if meta.get("playlist"):
            ids.append(find_or_create_playlist(yt, meta["playlist"]))   # playlist हमेशा public, वरना चैनल पर नहीं दिखती
        for pid in filter(None, ids):
            add_video(yt, pid, vid)
            print("📂 playlist में है: https://youtube.com/playlist?list=" + pid)
    except Exception as e:  # noqa: BLE001
        print("प्लेलिस्ट में नहीं जुड़ा:", e)
        hint = ("\nYT_TOKEN में playlist की अनुमति (scope youtube या youtube.force-ssl) नहीं है, token दोबारा बनाना होगा।"
                if "insufficient" in str(e).lower() else "")
        send(f"⚠️ वीडियो अपलोड हो गया, पर playlist में नहीं जुड़ा\n{str(e)[:300]}{hint}")


def main():
    try:
        run()
    except SystemExit as e:
        if e.code not in (None, 0):
            send(f"❌ YouTube अपलोड नहीं हुआ\n{e.code}\n\n{notify.run_link()}")
        raise
    except Exception as e:
        send(f"❌ YouTube अपलोड में गड़बड़\n{type(e).__name__}: {str(e)[:500]}\n\n"
             f"वीडियो सेव है — 'Re-run all jobs' दबाने पर सिर्फ़ अपलोड दोबारा होगा।\n{notify.run_link()}")
        raise


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("--privacy", default="")
    args = ap.parse_args()
    cfg, work = load_config(), Path(args.work)
    privacy = args.privacy or cfg.get("privacy", "unlisted")
    done_f = work / "uploaded.json"
    if done_f.exists():
        d = load_json(done_f)
        print("⏭  यह वीडियो पहले ही अपलोड हो चुका है:", d["url"])
        return
    m = load_json(work / "meta.json")

    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    body = {"snippet": {"title": m["title"], "description": m["description"], "tags": m.get("tags", [])[:25],
                        "categoryId": "27", "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    # YT_SCHEDULE_TIMES set ho to video private upload hoti hai aur agle khali time par apne aap public
    queue = os.environ.get("YT_QUEUE") or "quiz"      # "series" = सुबह 6 वाली सीरीज़ के अपने slot
    slot = yt_schedule.next_slot(queue)
    shown = privacy
    if slot:
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = yt_schedule.rfc3339(slot)
        shown = f"{yt_schedule.label(slot)} par public"
        print("⏰ Schedule:", yt_schedule.label(slot), flush=True)
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(m["file"], chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4"))
    resp, tries = None, 0
    print(f"⬆️  अपलोड ({shown}): {m['title']}", flush=True)
    mid, last = send(f"⬆️ YouTube पर अपलोड शुरू ({shown})\n{notify.bar(0, 100)}%"), 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"  {pct}%", flush=True)
                if pct - last >= 20:
                    last = pct
                    notify.edit(mid, f"⬆️ YouTube पर अपलोड हो रहा है ({shown})\n{notify.bar(pct, 100)}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and tries < 8:
                tries += 1
                time.sleep(2 ** tries)
            else:
                raise
    vid = resp["id"]
    url = f"https://youtu.be/{vid}"
    save_json(done_f, {"video_id": vid, "url": url, "privacy": "scheduled" if slot else privacy})
    if slot:
        yt_schedule.mark_used(queue, slot)
    print("✅ अपलोड हो गया:", url, flush=True)
    try:  # Telegram क्वीज़ के लिए वीडियो + सवाल की सूची (पब्लिक होने पर tg-quiz.yml भेजेगा)
        from datetime import datetime, timezone
        if not os.environ.get("NO_TG_QUIZ"):      # मैराथन के 100 पोल group में न भरें
            tg_quiz.add(url, m["title"], slot.astimezone(timezone.utc) if slot else datetime.now(timezone.utc),
                        load_json(work / "parsed.json")["questions"],
                        split=os.environ.get("TG_SPLIT", ""))
    except Exception as e:  # noqa: BLE001  इससे अपलोड कभी न रुके
        print("tg_queue में नहीं जुड़ा:", e)
    notify.edit(mid, f"⬆️ अपलोड पूरा\n{notify.bar(100, 100)}%")
    if m.get("thumbnail") and Path(m["thumbnail"]).exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(m["thumbnail"])).execute()
        except Exception as e:  # noqa: BLE001  (थंबनेल के लिए चैनल verified होना चाहिए)
            print("थंबनेल नहीं लगा:", e)
    add_to_playlists(yt, cfg, m, vid, privacy)
    send(f"✅ {cfg['channel']}: वीडियो अपलोड हो गया ({shown})\n{m['title']}\n{url}")


if __name__ == "__main__":
    main()
