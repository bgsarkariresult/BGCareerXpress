#!/usr/bin/env python3
"""done/ के बन चुके प्रश्न: practice website का data.json और साप्ताहिक मैराथन का टेक्स्ट। AI नहीं लगता।

  python scripts/quiz_bank.py site              practice/data.json बनाता है
  python scripts/quiz_bank.py marathon [गिनती]   marathon/<तारीख>.txt बनाता है (पिछले 7 दिन के प्रश्न)
"""
import json
import os
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT  # noqa: E402
from parse_quiz import parse  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
PART = re.compile(r"\s*[-–|]\s*(?:भाग|part)\s*\d+\s*$", re.I)
MIN_MARATHON = 20


def collect(since=None, done=None):
    """{किताब: [प्रश्न]} — कुछ नहीं हटता; एक से ज़्यादा बार आए प्रश्न पर imp=True। since = इस दिन (YYYYMMDD) से बनी फ़ाइलें।"""
    books, seen = {}, {}
    for f in sorted((done or ROOT / "done").glob("*.txt")):
        if since and f.name[:8] < since:
            continue
        title, qs, _ = parse(f.read_text(encoding="utf-8-sig"))
        book = PART.sub("", title).strip() or "सामान्य ज्ञान"
        for q in qs:
            key = re.sub(r"\W+", "", q["q"] + "".join(sorted(q["opts"]))).lower()
            seen.setdefault(key, []).append(q)
            books.setdefault(book, []).append(q)
    for copies in seen.values():
        for q in copies:
            q["imp"] = len(copies) > 1
    return books


def site():
    books = collect()
    data = [{"name": name, "q": [[q["q"], q["opts"], q["ans"], q["exp"], q["head"], int(q["imp"])] for q in qs]}
            for name, qs in books.items()]
    out = ROOT / "practice" / "data.json"
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{out.name}: {len(data)} किताब, {sum(len(b['q']) for b in data)} प्रश्न")


def to_text(title, qs):
    lines = [title]
    for n, q in enumerate(qs, 1):
        stem = f"{q['head']} प्रश्न: {q['q']}" if q["head"] else q["q"]
        lines.append(f"{n}. {stem}")
        lines += [f"({'abcd'[i]}) {o}" for i, o in enumerate(q["opts"])]
        lines.append(f"सही उत्तर: ({'abcd'[q['ans']]})")
        if q["exp"]:
            lines.append(f"व्याख्या: {q['exp']}")
    return "\n".join(lines) + "\n"


def mix(books, count, seed):
    """बार-बार आए (imp) प्रश्न पहले, फिर हर किताब से बारी-बारी।"""
    rnd = random.Random(seed)
    piles = [rnd.sample(qs, len(qs)) for _, qs in sorted(books.items())]
    # एक ही वीडियो में वही प्रश्न दो बार न बोले जाएँ
    out = list({(q.get("q"), str(q.get("opts"))) if q.get("imp") else id(q): q
                for p in piles for q in p if q.get("imp")}.values())[:count]
    piles = [[q for q in p if not q.get("imp")] for p in piles]
    while len(out) < count and any(piles):
        for p in piles:
            if p and len(out) < count:
                out.append(p.pop())
    return out


def marathon(count=100, now=None):
    now = now or datetime.now(IST)
    out = ROOT / "marathon" / f"{now:%Y-%m-%d}-{count}.txt"
    if not out.exists():                      # दोबारा चलाने पर वही प्रश्न, ताकि बना हुआ काम बेकार न हो
        qs = mix(collect(since=f"{now - timedelta(days=7):%Y%m%d}"), count, out.stem)
        if len(qs) < MIN_MARATHON:
            raise SystemExit(f"इस हफ़्ते सिर्फ़ {len(qs)} प्रश्न हैं (कम से कम {MIN_MARATHON} चाहिए)।")
        title = f"साप्ताहिक मैराथन क्लास | {len(qs)} महत्वपूर्ण प्रश्न | {now:%d-%m-%Y}"
        out.parent.mkdir(exist_ok=True)
        out.write_text(to_text(title, qs), encoding="utf-8")
    n = len(parse(out.read_text(encoding="utf-8"))[1])
    batches = [{"id": i // 5, "only": f"{i + 1}-{min(i + 5, n)}"} for i in range(0, n, 5)]
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
        f.write(f"file={out.relative_to(ROOT).as_posix()}\nkey=marathon-{out.stem}\nbatches={json.dumps(batches)}\n")
    print(f"{out.name}: {n} प्रश्न, {len(batches)} हिस्से")


if __name__ == "__main__":
    if sys.argv[1] == "site":
        site()
    else:
        marathon(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else 100)
