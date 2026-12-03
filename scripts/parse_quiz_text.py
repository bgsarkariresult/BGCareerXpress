#!/usr/bin/env python3
"""Convert quiz/*.txt into the questions.json format used by render.py."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPT_RE = re.compile(r"(?<![A-Za-z0-9])(?:\(([A-Da-d])\)|([A-Da-d])[.)])\s*", re.I)
ANSWER_RE = re.compile(r"(?is)(?:>\s*)?(?:\*\s*)?(?:सही\s*उत्तर|उत्तर|answer)\s*[:：-]\s*(.+?)(?=(?:\s*>?\s*\*?\s*(?:व्याख्या|स्पष्टीकरण|explanation)\s*[:：-])|\Z)")
EXPL_RE = re.compile(r"(?is)(?:>\s*)?(?:\*\s*)?(?:व्याख्या|स्पष्टीकरण|explanation)\s*[:：-]\s*(.*)\Z")

def clean(s):
    return re.sub(r"\s+", " ", s).strip(" \t:-,，*>")

def parse_options(text):
    matches = list(OPT_RE.finditer(text))
    opts = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        opts[(m.group(1) or m.group(2)).upper()] = clean(text[m.end():end])
    return opts, matches[0].start() if matches else -1

def answer_index(raw, opts):
    token = clean(raw).strip().strip("।")
    m = re.search(r"(?i)\b([A-D])\b", token)
    if not m:
        m = re.search(r"[（(]\s*([A-D])\s*[）)]", token)
    if m:
        return ord(m.group(1).upper()) - 65
    token = token.strip(" .।:()（）")
    for i, key in enumerate("ABCD"):
        if token.casefold() == opts.get(key, "").casefold():
            return i
    raise ValueError("उत्तर A/B/C/D या विकल्प के पूरे पाठ में दें: " + token[:80])

def make_question(block, number):
    am = ANSWER_RE.search(block)
    if not am:
        raise ValueError(f"प्रश्न {number}: 'उत्तर:' नहीं मिला")
    before = block[:am.start()]
    em = EXPL_RE.search(block)
    explanation = clean(em.group(1)) if em else ""
    opts, opt_start = parse_options(before)
    if opt_start < 0 or not all(k in opts and opts[k] for k in "ABCD"):
        raise ValueError(f"प्रश्न {number}: चार विकल्प A/B/C/D नहीं मिले")
    qtext = before[:opt_start]
    qtext = re.sub(r"(?is)^\s*(?:\*\s*)?प्रश्न\s*[:：-]\s*", "", qtext)
    qtext = re.sub(r"(?m)^\s*\d+[.)]\s*", "", qtext)
    qtext = re.sub(r"(?i)\s*(?:विकल्प|options?)\s*[:：-]?\s*$", "", qtext)
    qtext = clean(qtext)
    if not qtext:
        raise ValueError(f"प्रश्न {number}: प्रश्न का टेक्स्ट खाली है")
    ans = answer_index(am.group(1), opts)
    return {"n": number, "source_n": number, "q": qtext, "opts": [opts[k] for k in "ABCD"],
            "ans": ans, "exp": explanation, "mode": "text", "conf": 100, "flags": []}

def parse_file(path):
    raw = Path(path).read_text(encoding="utf-8-sig")
    lines = [x.rstrip() for x in raw.splitlines()]
    title = next((x.strip().lstrip("#").strip() for x in lines if x.strip()), "")
    if not title:
        raise ValueError("TXT की पहली लाइन में वीडियो का Title लिखें।")
    body = "\n".join(lines)
    # Attachment format: heading lines may precede each explicit प्रश्न: marker.
    qmarks = list(re.finditer(r"(?i)(?:^|\s)(?:\*\s*)?प्रश्न\s*[:：]", body))
    blocks = []
    if qmarks:
        for i, m in enumerate(qmarks):
            end = qmarks[i + 1].start() if i + 1 < len(qmarks) else len(body)
            chunk = body[m.start():end]
            if ANSWER_RE.search(chunk):
                blocks.append(chunk)
    else:
        # Direct format: numbered question lines (1. / 1) etc.)
        starts = list(re.finditer(r"(?<!\S)\d+\s*[.)]\s*", body))
        for i, m in enumerate(starts):
            end = starts[i + 1].start() if i + 1 < len(starts) else len(body)
            chunk = body[m.start():end]
            if ANSWER_RE.search(chunk):
                blocks.append(chunk)
    if not blocks:
        raise ValueError("कोई प्रश्न नहीं मिला। दोनों समर्थित TXT formats जाँचें।")
    questions = [make_question(b, i + 1) for i, b in enumerate(blocks)]
    return title, questions

def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: parse_quiz_text.py quiz/input.txt jobs/jobname")
    path, name = Path(sys.argv[1]), re.sub(r"[^a-zA-Z0-9_-]", "_", sys.argv[2])
    if not path.is_file() or path.suffix.lower() != ".txt":
        raise SystemExit("quiz/ के अंदर .txt फाइल दें")
    title, questions = parse_file(path)
    data = ROOT / "data" / name
    data.mkdir(parents=True, exist_ok=True)
    (data / "questions.json").write_text(json.dumps(questions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    job = {"name": name, "title_prefix": title, "topic": title, "hybrid_voice": True,
           "tags": ["BG Career Xpress", "Hindi Quiz", "Practice Questions"]}
    (ROOT / "jobs").mkdir(exist_ok=True)
    (ROOT / "jobs" / (name + ".json")).write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"JOB={name}\nTITLE={title}\nQUESTIONS={len(questions)}")

if __name__ == "__main__":
    main()
