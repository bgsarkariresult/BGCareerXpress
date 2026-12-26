#!/usr/bin/env python3
"""चैनल की playlists जाँचो/सुधारो।

  check   हर playlist का नाम, privacy, वीडियो की गिनती, और बीते अपलोड किस playlist में हैं (कुछ बदलता नहीं)
  fix     इस रिपो की playlists (नाम में "... प्रश्न") public करो, और जो वीडियो छूटे हैं उन्हें जोड़ो
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_config  # noqa: E402
from upload import add_video, credentials, find_or_create_playlist, in_playlist  # noqa: E402
import youtube_meta  # noqa: E402
from parse_quiz import parse  # noqa: E402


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
    if mode == "fix":
        make_public(yt, lists)
    failed = []
    for v in uploads(yt):
        name = book_playlist(cfg, v["title"], ids)
        if not name:
            print(f"  ❔ {v['id']} playlist तय नहीं हुई: {v['title'][:80]}")
            continue
        try:
            if name not in ids:
                if mode != "fix":
                    print(f"  ❌ {v['id']} playlist बनी ही नहीं: {name}")
                    continue
                ids[name] = find_or_create_playlist(yt, name)
                print("📁 बनाई:", name)
            there = in_playlist(yt, ids[name], v["id"])
            if mode == "fix" and not there:
                add_video(yt, ids[name], v["id"])
                there = True
            print(f"  {'✅' if there else '❌'} {v['id']} {v['title'][:80]}")
        except Exception as e:  # noqa: BLE001  एक वीडियो अटके तो बाकी चलते रहें
            failed.append(v["id"])
            print(f"  ⚠️ {v['id']} {str(e)[:300]}")
    if failed:
        sys.exit(f"{len(failed)} वीडियो नहीं जुड़े: {failed}")


def uploads(yt, limit=160):
    """चैनल के अपने नए अपलोड (Shorts छोड़कर), पुराना पहले: playlist में भाग क्रम से लगें।"""
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    out = []
    for it in pages(yt.playlistItems().list, part="snippet", playlistId=ch["contentDetails"]["relatedPlaylists"]["uploads"]):
        title = it["snippet"]["title"]
        if "#Shorts" not in title:
            out.append({"id": it["snippet"]["resourceId"]["videoId"], "title": title})
        if len(out) >= limit:
            break
    return out[::-1]


def book_playlist(cfg, yt_title, ids):
    """history में YouTube वाला title है -> उस किताब की playlist का नाम।"""
    for name in ids:
        if yt_title.startswith(name.rsplit(" | ", 1)[0]):
            return name
    same = [n for n in ids if n.split(" | ")[0] == yt_title.split(" | ")[0]]
    if len(same) == 1:                              # वही किताब, पुराने title वाले भाग
        return same[0]
    for key in ("General Knowledge Hindi", "GK GS Marathon"):     # title बाद में बदला गया हो
        hit = [n for n in ids if key in n and key in yt_title]
        if len(hit) == 1:
            return hit[0]
    if "विज्ञान" in yt_title:                       # इस title में किताब का नाम नहीं, done/ की फ़ाइल से लो
        for f in sorted((ROOT / "done").glob("*Railway_Science*.txt"), reverse=True):
            title = parse(f.read_text(encoding="utf-8-sig"))[0]
            return youtube_meta.build(cfg, title, 0, False)["playlist"]
    part = re.search(r"(?:भाग|part)\s*(\d+)\s*$", yt_title)
    if part and "|" in yt_title:
        return youtube_meta.build(cfg, f"{yt_title.split(' | ')[0]} - भाग {part.group(1)}", 0, False)["playlist"]
    return ""


def make_public(yt, lists):
    for p in lists:
        title = p["snippet"]["title"]
        if title.endswith("प्रश्न") and p["status"]["privacyStatus"] != "public":
            yt.playlists().update(part="snippet,status", body={"id": p["id"],
                "snippet": {"title": title, "description": p["snippet"].get("description", ""), "defaultLanguage": "hi"},
                "status": {"privacyStatus": "public"}}).execute()
            print("🌍 public की:", title)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "check")
