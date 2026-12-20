"""YouTube का title, tags, hashtags, विवरण की शुरुआत और playlist का नाम (विषय के हिसाब से)।"""
import re

from thumbnail import SUBJECTS, split_title

ENGLISH = {"विज्ञान": "Science", "इतिहास": "History", "भूगोल": "Geography", "राजव्यवस्था": "Polity",
           "अर्थशास्त्र": "Economics", "गणित": "Maths", "रीज़निंग": "Reasoning", "करंट अफेयर्स": "Current Affairs",
           "कंप्यूटर": "Computer", "रसायन विज्ञान": "Chemistry", "भौतिकी": "Physics", "जीव विज्ञान": "Biology",
           "GK": "GK", "GS": "GS"}
assert set(SUBJECTS.values()) <= set(ENGLISH)


def build(cfg, title, total, has_exp):
    """title जैसे 'Railway Science Hindi - भाग 3' (भाग न हो तो playlist नहीं बनती)।"""
    exam = cfg.get("thumb_exam", "RRB NTPC")
    year = cfg.get("thumb_year", "2026-27")
    if title == cfg.get("default_title", "महत्वपूर्ण प्रश्न"):
        title = "GK"
    subject, part = split_title(title)
    book = re.sub(r"\s*[-–|]\s*(?:भाग|part)\s*\d+\s*$", "", title, flags=re.I).strip()
    series = book != title.strip()
    english = ENGLISH.get(subject)
    if english:
        head = f"{exam} {subject} के महत्वपूर्ण प्रश्न"
        rail = "Railway " if re.search(r"(?i)rrb|railway", exam) else ""
        search = f"{rail}{english} GK in Hindi" if english not in ("GK", "GS") else f"{rail}{english} in Hindi"
    else:                                          # विषय पहचाना न जाए तो दिया हुआ नाम ही
        head, search, english = book, f"{exam} महत्वपूर्ण प्रश्न", ""
    tail = f"भाग {part}" if series else ""
    custom = series and "|" in book                # .url में दिया अपना title: वही YouTube title बने
    if custom:
        head, search = book, ""
        word = re.search(r"[-–|]\s*(भाग|part)\s*\d+\s*$", title, re.I).group(1)
        tail = f"{word} {part}"
        english = english or ""
    name = " | ".join(x for x in (head, search, tail) if x)
    if len(name) > 100:
        name = " | ".join(x for x in (head, tail) if x)
    if len(name) > 100:
        name = head[:99 - len(tail) - 3].rstrip() + (f" | {tail}" if tail else "")

    words = [f"{exam} {english}".strip(), f"{english} GK in Hindi" if english else "",
             f"{subject} के प्रश्न" if english else book, f"{subject} क्विज़" if english else "",
             f"{exam} {year}", exam, "RRB ALP", "RRB Group D", "Railway GK", "SSC GK",
             english, subject if english else ""] + cfg.get("tags", [])
    tags, seen, size = [], set(), 0
    for w in (" ".join(x.split()) for x in words):
        cost = len(w) + (3 if " " in w else 1)      # YouTube: कुल सीमा 500, space वाले tag पर quotes भी गिने जाते हैं
        if w and w.lower() not in seen and size + cost <= 450:
            seen.add(w.lower())
            tags.append(w)
            size += cost

    hashes = ["#" + re.sub(r"[^A-Za-z0-9]", "", x) for x in (exam, english) if re.search("[A-Za-z]", x)]
    hashtags = list(dict.fromkeys(hashes + cfg.get("hashtags", [])))[:8]
    intro = (f"{head}" + (f" | {search}" if search else "") + "\n"
             f"{exam} {year}, ALP, Group D और SSC के लिए {total} प्रश्न, 4 विकल्प, 5 सेकंड टाइमर और सही उत्तर"
             + (" व्याख्या के साथ" if has_exp else "") + "।")
    playlist = f"{book} | {exam} प्रश्न"[:150] if series else ""
    return {"title": name, "intro": intro, "tags": tags, "hashtags": hashtags, "playlist": playlist}
