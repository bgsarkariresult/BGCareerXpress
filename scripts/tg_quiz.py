#!/usr/bin/env python3
"""YouTube पर वीडियो पब्लिक होते ही उसके सवाल Telegram group में क्वीज़ पोल बनाकर भेजता है।

  upload.py हर अपलोड के बाद add() से tg_queue.json में वीडियो + सवाल लिख देता है।
  Worker तय समय पर tg-quiz.yml चलाता है -> यह script: जो वीडियो अब पब्लिक हो चुकी है, उसका लिंक + सवाल भेजता है।

env: TG_QUIZ_BOT_TOKEN, TG_QUIZ_CHAT_ID  (group का id, जैसे -1001234567890; bot group का admin हो)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "tg_queue.json"
WAIT_MIN = int(os.environ.get("TG_WAIT_MIN", "25"))   # वीडियो पब्लिक होने का इंतज़ार, मिनट
GAP = float(os.environ.get("TG_GAP", "3.2"))          # दो पोल के बीच सेकंड (Telegram: ~20/मिनट)


def load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save(items):
    FILE.write_text(json.dumps(items[-40:], ensure_ascii=False, indent=1), encoding="utf-8")


IST = timezone(timedelta(hours=5, minutes=30))


def split_times(publish_at, times):
    """"08:00,14:00" (IST) -> publish_at के बाद के उतने ही UTC समय, क्रम से।"""
    out, after = [], publish_at
    for text in times.split(","):
        h, m = map(int, text.strip().split(":"))
        t = after.astimezone(IST).replace(hour=h, minute=m, second=0, microsecond=0)
        if t <= after:
            t += timedelta(days=1)
        out.append(t.astimezone(timezone.utc))
        after = t
    return out


def add(url, title, publish_at, questions, split=""):
    """upload.py से: publish_at = UTC datetime (शेड्यूल न हो तो अभी)।
    split = "08:00,14:00" हो तो सवाल उतने बराबर हिस्सों में, उन समयों (IST) पर जाते हैं।"""
    items = load()
    if any(i["url"] == url for i in items):
        return
    qs = [{k: q.get(k, "") for k in ("n", "head", "q", "opts", "ans", "exp")} for q in questions]
    times = split_times(publish_at, split) if split else [publish_at]
    size = -(-len(qs) // len(times)) or 1
    for k, when in enumerate(times):
        chunk = qs[k * size:(k + 1) * size]
        if chunk:
            items.append({"url": url, "title": title, "publish_at": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "sent": False, "start": k * size + 1, "questions": chunk})
    save(items)


def cut(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def poll_params(q, n):
    head = f"[{q['head']}] " if q.get("head") else ""
    return {"question": cut(f"{n}. {head}{q['q']}", 300),
            "options": json.dumps([cut(o, 100) for o in q["opts"]], ensure_ascii=False),
            "type": "quiz", "correct_option_id": int(q["ans"]),
            **({"explanation": cut(q["exp"], 200)} if q.get("exp") else {})}


def api(method, params):
    token, chat = os.environ.get("TG_QUIZ_BOT_TOKEN"), os.environ.get("TG_QUIZ_CHAT_ID")
    data = urllib.parse.urlencode({"chat_id": chat, **params}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=data),
                                    timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        if e.code == 429:
            try:
                wait = int(json.loads(body)["parameters"]["retry_after"]) + 1
            except Exception:  # noqa: BLE001
                wait = 20
            print(f"Telegram ने रोका, {wait}s रुकता हूँ")
            time.sleep(wait)
            return api(method, params)
        print(f"Telegram {method} HTTP {e.code}: {body[:200]}")
    except Exception as e:  # noqa: BLE001
        print(f"Telegram {method} गड़बड़: {e}")
    return None


def is_public(url):
    """oEmbed सिर्फ़ पब्लिक वीडियो पर 200 देता है (private/शेड्यूल्ड पर नहीं)।"""
    try:
        with urllib.request.urlopen("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url),
                                    timeout=20) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def answers_text(qs, start=1):
    """सारे सवालों के उत्तर + पूरी व्याख्या (पोल में व्याख्या 200 अक्षर तक ही आती है) -> 4000 अक्षर तक के टुकड़े"""
    if not any(q.get("exp") for q in qs):
        return []
    parts, cur = [], "📝 उत्तर और व्याख्या\n"
    for n, q in enumerate(qs, start):
        line = f"\n{n}. ({'abcd'[int(q['ans'])]}) {' '.join(str(q['opts'][int(q['ans'])]).split())}"
        if q.get("exp"):
            line += f"\n💡 {' '.join(str(q['exp']).split())}"
        line += "\n"
        if len(cur) + len(line) > 3900:
            parts.append(cur)
            cur = ""
        cur += line
    parts.append(cur)
    return parts


def send_answers(qs, url, start=1):
    for text in answers_text(qs, start):
        api("sendMessage", {"text": text, "disable_web_page_preview": "true"})
        time.sleep(1.5)


def send_video(item):
    qs, start = item["questions"], item.get("start", 1)
    api("sendMessage", {"text": f"🎬 {item['title']}\n▶️ {item['url']}\n\n👇 इसी वीडियो के सवाल {start} से {start + len(qs) - 1}, नीचे क्वीज़ में हल करें",
                        "disable_web_page_preview": "false"})
    ok = 0
    for n, q in enumerate(qs, start):
        res = api("sendPoll", poll_params(q, n))
        if res and res.get("ok"):
            ok += 1
        else:
            print(f"सवाल {n} पोल नहीं बना")
        time.sleep(GAP)
    send_answers(qs, item["url"], start)
    api("sendMessage", {"text": f"✅ {ok}/{len(qs)} सवाल भेजे गए। वीडियो: {item['url']}", "disable_web_page_preview": "true"})
    return ok


def main():
    if not os.environ.get("TG_QUIZ_BOT_TOKEN") or not os.environ.get("TG_QUIZ_CHAT_ID"):
        print("TG_QUIZ_BOT_TOKEN / TG_QUIZ_CHAT_ID secret नहीं है — कुछ नहीं भेजा।")
        return 0
    items = load()
    now = datetime.now(timezone.utc)
    deadline = time.time() + WAIT_MIN * 60
    for item in items:
        if item.get("sent"):
            continue
        due = datetime.strptime(item["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if due - now > timedelta(minutes=WAIT_MIN):
            continue                                   # अभी दूर है, अगली बार
        if now - due > timedelta(days=3):
            item["sent"] = "expired"
            continue
        while not is_public(item["url"]) and time.time() < deadline:
            print("वीडियो अभी पब्लिक नहीं हुई, 60s बाद फिर देखता हूँ:", item["url"])
            time.sleep(60)
        if not is_public(item["url"]):
            print("अब भी पब्लिक नहीं — अगली बार:", item["url"])
            continue
        send_video(item)
        item["sent"] = True
        save(items)
    save(items)
    return 0


if __name__ == "__main__":
    sys.exit(main())
