#!/usr/bin/env python3
"""<work>/meta.json की Short को Buffer से Instagram / Facebook / TikTok पर schedule करता है (YouTube पर नहीं)।
Secret: BUFFER_API_KEY   Usage: python scripts/upload_buffer.py <work>   (YT_SCHEDULE_TIMES="12:00,20:00")
"""
import base64
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import load_config, load_json, save_json  # noqa: E402
import notify  # noqa: E402
import yt_schedule  # noqa: E402

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
# YouTube जान-बूझकर नहीं है
METADATA = {"instagram": {"instagram": {"type": "reel", "shouldShareToFeed": True}},
            "facebook": {"facebook": {"type": "reel"}}, "tiktok": None}


def http(url, data, headers):
    headers = {"Authorization": "Bearer " + os.environ["BUFFER_API_KEY"].strip(),
               "User-Agent": "BGCareerXpress", **headers}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Buffer {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None


def gql(query, variables=None):
    res = http(API, json.dumps({"query": query, "variables": variables or {}}).encode(),
               {"Content-Type": "application/json"})
    if res.get("errors"):
        raise RuntimeError("Buffer: " + "; ".join(e.get("message", "") for e in res["errors"])[:300])
    return res["data"]


def channels():
    """[(organizationId, channel)]"""
    out = []
    for org in gql("query { account { organizations { id } } }")["account"]["organizations"]:
        q = "query { channels(input: {organizationId: %s}) { id name service } }" % json.dumps(org["id"])
        out += [(org["id"], c) for c in gql(q)["channels"] if c["service"] in METADATA]
    return out


def upload(path, org):
    """video सीधे Buffer पर चढ़ाओ (कोई public link नहीं चाहिए) -> asset id"""
    data = Path(path).read_bytes()
    b64 = lambda s: base64.b64encode(s.encode()).decode()  # noqa: E731
    asset = http(UPLOADS, data, {"Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                                 "Upload-Length": str(len(data)),
                                 "Upload-Metadata": f"filename {b64('short.mp4')},organizationId {b64(org)}"})
    q = "query { assets(input: {organizationId: %s, ids: [%s]}) { edges { node { id status } } } }" % (
        json.dumps(org), json.dumps(asset["id"]))
    status, wait = asset.get("status"), 5
    while status != "ready":
        if status == "failed" or wait > 60:
            raise RuntimeError(f"Buffer ने video तैयार नहीं किया (status: {status})")
        time.sleep(wait)
        wait *= 2
        status = gql(q)["assets"]["edges"][0]["node"]["status"]
    return asset["id"]


def post(channel, asset, text, due):
    data = {"channelId": channel["id"], "text": text, "schedulingType": "automatic",
            "mode": "customScheduled", "dueAt": due, "assets": [{"video": {"id": asset}}]}
    if METADATA[channel["service"]]:
        data["metadata"] = METADATA[channel["service"]]
    res = gql("mutation($input: CreatePostInput!) { createPost(input: $input) { "
              "... on PostActionSuccess { post { id } } ... on MutationError { message } } }", {"input": data})["createPost"]
    if "post" not in res:
        raise RuntimeError(res.get("message", "post नहीं बनी"))
    return res["post"]["id"]


def run(work):
    cfg, work = load_config(), Path(work)
    done_f = work / "uploaded.json"
    if done_f.exists():
        print("⏭  यह शॉर्ट पहले ही भेजी जा चुकी है")
        return
    m = load_json(work / "meta.json")
    targets = channels()
    if not targets:
        raise SystemExit("❌ Buffer में Instagram / Facebook / TikTok का कोई channel नहीं जुड़ा")
    slot = yt_schedule.next_slot("buffer")
    if not slot:
        raise SystemExit("❌ YT_SCHEDULE_TIMES खाली है")
    text = f"{m['title'].replace(' #Shorts', '')}\n\n{m['description'].replace('#Shorts ', '')}"[:2000]
    assets, ok, bad = {}, {}, []
    for org, c in targets:
        label = f"{c['service']} ({c['name']})"
        try:
            if org not in assets:
                assets[org] = upload(m["file"], org)
            ok[label] = post(c, assets[org], text, yt_schedule.rfc3339(slot))
        except Exception as e:  # noqa: BLE001  एक channel अटके तो बाकी पर जाए
            bad.append(f"{label}: {str(e)[:200]}")
            print("❌", bad[-1], flush=True)
    if not ok:
        raise SystemExit("❌ किसी channel पर पोस्ट नहीं बनी\n" + "\n".join(bad))
    save_json(done_f, {"video_id": ",".join(ok.values()), "channels": list(ok)})
    yt_schedule.mark_used("buffer", slot)
    msg = f"✅ {cfg['channel']}: शॉर्ट Buffer में ({yt_schedule.label(slot)})\n" + ", ".join(ok)
    if bad:
        msg += "\n⚠️ " + "\n⚠️ ".join(bad)
    print(msg, flush=True)
    notify.send(msg)


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except SystemExit as e:
        if e.code not in (None, 0):
            notify.send(f"❌ Buffer पर शॉर्ट नहीं गई\n{e.code}\n\n{notify.run_link()}")
        raise
    except Exception as e:
        notify.send(f"❌ Buffer पर शॉर्ट भेजने में गड़बड़\n{type(e).__name__}: {str(e)[:400]}\n\n{notify.run_link()}")
        raise
