#!/usr/bin/env python3
"""Telegram पर सूचना भेजता है।
Usage: python scripts/notify.py "संदेश"      (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID env में)
"""
import json
import os
import sys
import urllib.parse
import urllib.request


def send(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram secrets नहीं मिले, सूचना छोड़ी:", text)
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text, "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data), timeout=30) as r:
            return json.load(r).get("ok", False)
    except Exception as e:  # सूचना फेल होने से पूरा काम न रुके
        print("Telegram भेजने में गड़बड़:", e)
        return False


if __name__ == "__main__":
    send(" ".join(sys.argv[1:]))
