#!/usr/bin/env python3
"""Telegram पर सूचना भेजता है (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID env में)।

send(text)      -> नया संदेश, message_id लौटाता है (या None)
edit(id, text)  -> उसी संदेश को बदलता है (प्रगति दिखाने के लिए, बार-बार नए संदेश नहीं)
Usage: python scripts/notify.py "संदेश"
"""
import json
import os
import sys
import urllib.parse
import urllib.request


def _call(method, params):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram secrets नहीं मिले, सूचना छोड़ी:", params.get("text", "")[:200])
        return None
    data = urllib.parse.urlencode({"chat_id": chat, "disable_web_page_preview": "true", **params}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=data), timeout=30) as r:
            return json.load(r)
    except Exception as e:  # noqa: BLE001  सूचना फेल होने से पूरा काम न रुके
        print("Telegram भेजने में गड़बड़:", e)
        return None


def run_link():
    s, r, i = os.environ.get("GITHUB_SERVER_URL"), os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_RUN_ID")
    return f"{s}/{r}/actions/runs/{i}" if s and r and i else ""


def send(text):
    res = _call("sendMessage", {"text": text[:4000]})
    return (res or {}).get("result", {}).get("message_id")


def edit(message_id, text):
    if not message_id:
        return None
    _call("editMessageText", {"message_id": message_id, "text": text[:4000]})
    return message_id


def bar(done, total, width=10):
    k = round(width * done / max(total, 1))
    return "▓" * k + "░" * (width - k) + f" {done}/{total}"


if __name__ == "__main__":
    send(" ".join(sys.argv[1:]))
