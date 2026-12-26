#!/usr/bin/env python3
"""चैनल की playlists जाँचो/सुधारो।

  check   हर playlist का नाम, privacy, वीडियो की गिनती, और बीते अपलोड किस playlist में हैं (कुछ बदलता नहीं)
  fix     इस रिपो की playlists (नाम में "... प्रश्न") public करो, और जो वीडियो छूटे हैं उन्हें जोड़ो
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_config, load_json  # noqa: E402
from upload import credentials, in_playlist  # noqa: E402
import youtube_meta  # noqa: E402


def pages(fn, **kw):
    token = None
    while True:
        res = fn(pageToken=token, maxResults=50, **kw).execute()
        yield from res.get("items", [])
        token = res.get("nextPageToken")
        if not token:
            return


def main(mode):
    from googleapiclient.discovery import build
    yt = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    cfg = load_config()
    lists = list(pages(yt.playlists().list, part="snippet,status,contentDetails", mine=True))
    print(f"कुल playlists: {len(lists)}")
    for p in lists:
        print(f"  [{p['status']['privacyStatus']}] {p['contentDetails']['itemCount']} वीडियो | {p['snippet']['title']} | "
              f"https://youtube.com/playlist?list={p['id']}")
    ids = {p["snippet"]["title"]: p["id"] for p in lists}
    for v in load_json(ROOT / "quiz_history.json")[-30:]:
        if not v.get("id"):
            continue
        name = youtube_meta.build(cfg, v["title"], 0, False)["playlist"]
        # history में YouTube वाला title है; उसी से शुरू होने वाली playlist ढूँढो
        pid = ids.get(name) or next((i for t, i in ids.items() if v["title"].startswith(t.rsplit(" | ", 1)[0])), None)
        there = bool(pid) and in_playlist(yt, pid, v["id"])
        print(f"  {'✅' if there else '❌'} {v['id']} {v['title'][:80]}")
        if mode == "fix" and pid and not there:
            yt.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": pid,
                                      "resourceId": {"kind": "youtube#video", "videoId": v["id"]}}}).execute()
            print("     ➕ जोड़ा")
    if mode == "fix":
        for p in lists:
            title = p["snippet"]["title"]
            if title.endswith("प्रश्न") and p["status"]["privacyStatus"] != "public":
                yt.playlists().update(part="snippet,status", body={"id": p["id"],
                    "snippet": {"title": title, "description": p["snippet"].get("description", ""), "defaultLanguage": "hi"},
                    "status": {"privacyStatus": "public"}}).execute()
                print("🌍 public की:", title)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "check")
