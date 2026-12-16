#!/usr/bin/env python3
"""PDF -> queue/*.txt : पहले OCR, शक वाले pages पर ही Gemini।

GitHub Actions में inputs event फ़ाइल से पढ़े जाते हैं (ताकि PDF का link log में न दिखे)।
pdf_link न हो तो pdfs/ folder की हर PDF चलती है, और पूरी होने पर folder से हट जाती है।
लोकल: python scripts/pdf_to_queue.py --pdf book.pdf --pages 5-6 --title "विज्ञान"
"""
import argparse
import base64
import difflib
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_config, load_json, save_json, sh  # noqa: E402
from ocr_mcq import crop_letter, one_line, read_block, set_answers, split_blocks, to_text  # noqa: E402
from parse_quiz import parse  # noqa: E402
import notify  # noqa: E402

PROMPT = """These are page images from an Indian competitive-exam MCQ book or lecture slide.
Copy every multiple-choice question that is visible. Return a JSON array; each item:
{"number": int or null, "question": str, "options": [4 strings], "answer": "a"|"b"|"c"|"d"|null, "explanation": str}
Rules:
- Use the Hindi text when a question is printed in both Hindi and English.
- "answer" must be ONLY what the page itself shows: a printed answer key, or a hand-drawn tick/circle on one option.
  Never solve the question yourself. If the page does not show the answer, or it is unclear, use null.
- "explanation" only if printed on the page, otherwise "".
- No option letters inside the option strings. If there are no questions, return []."""


class AiStop(Exception):
    """Gemini limit/गड़बड़ — काम रोकें, अगली run यहीं से चलेगी।"""


def download(url, dest):
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?.*?id=)([\w-]+)", url)
    if m:
        url = f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=download&confirm=t"
    tmp = dest.with_suffix(".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
    except Exception as e:  # noqa: BLE001  error में link न छपे
        raise SystemExit(f"PDF download नहीं हुई ({type(e).__name__})। link जाँचें।")
    with open(tmp, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise SystemExit("link से PDF नहीं मिली। Drive में Share -> 'Anyone with the link' करें।")
    tmp.replace(dest)


def page_list(spec, total):
    if not spec.strip():
        return list(range(1, total + 1))
    out = set()
    for part in spec.replace(" ", "").split(","):
        a, _, b = part.partition("-")
        out.update(range(int(a), int(b or a) + 1))
    return sorted(p for p in out if 1 <= p <= total)


def answer_letters(image, tsv, work):
    """"Ans." के दाईं तरफ़ की कतरन अलग से (सिर्फ़ eng) पढ़ें — पूरे page वाले OCR से कहीं सही।"""
    letters = []
    for row in tsv.splitlines()[1:]:
        c = row.split("\t")
        if len(c) > 11 and c[11].startswith("Ans"):
            x, y, w, h = map(int, c[6:10])
            sh(["convert", str(image), "-crop", f"110x{h + 24}+{x + w + 4}+{max(y - 10, 0)}", "+repage",
                "-resize", "300%", "-bordercolor", "white", "-border", "30", str(work / "ans.png")])
            letters.append(crop_letter(sh(["tesseract", str(work / "ans.png"), "-", "-l", "eng", "--psm", "7"])))
    return letters


def ocr_page(pdf, page, work):
    """ऊपर-नीचे की पट्टी (header/footer) काटकर OCR।"""
    out = work / f"ocr_{page}.txt"
    if not out.exists():
        info = sh(["pdfinfo", "-f", str(page), "-l", str(page), str(pdf)])
        w, h = map(float, re.search(r"size:\s*([\d.]+) x ([\d.]+)", info).groups())
        px = 300 / 72
        sh(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "300", "-png", "-singlefile",
            "-x", "0", "-y", str(int(h * px * 0.07)), "-W", str(int(w * px)), "-H", str(int(h * px * 0.87)),
            str(pdf), str(work / "page")])
        sh(["tesseract", str(work / "page.png"), str(work / "page"), "-l", "hin+eng", "--psm", "1", "txt", "tsv"])
        letters = answer_letters(work / "page.png", (work / "page.tsv").read_text(encoding="utf-8"), work)
        out.write_text(set_answers((work / "page.txt").read_text(encoding="utf-8"), letters), encoding="utf-8")
    return out.read_text(encoding="utf-8")


def ask_gemini(pdf, pages, work, key, model):
    cache = work / f"ai_{'_'.join(map(str, pages))}.json"
    if cache.exists():
        return load_json(cache)
    parts = [{"text": PROMPT}]
    for p in pages:
        sh(["pdftoppm", "-f", str(p), "-l", str(p), "-r", "150", "-jpeg", "-singlefile", str(pdf), str(work / "ai")])
        data = base64.b64encode((work / "ai.jpg").read_bytes()).decode()
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": data}})
    body = json.dumps({"contents": [{"parts": parts}],
                       "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    error = ""
    for wait in (30, 60, 120, 0):
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                res = json.load(r)
            items = json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
            if not isinstance(items, list):
                raise ValueError("list नहीं मिली")
            save_json(cache, items)
            return items
        except urllib.error.HTTPError as e:
            error = f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError) as e:
            error = f"{type(e).__name__}: {e}"
        time.sleep(wait)
    raise AiStop(error)


def from_ai(item, page):
    """Gemini का एक item -> सवाल dict (गलत आकार हो तो None)"""
    try:
        opts = [one_line(str(o)) for o in item["options"]]
        q = one_line(str(item["question"]))
        ans = str(item.get("answer") or "").strip().lower()
        num = item.get("number")
        if len(opts) != 4 or not q or not all(opts):
            return None
        return {"num": num if isinstance(num, int) else None, "page": page, "q": q, "opts": opts,
                "ans": "abcd".index(ans) if ans in ("a", "b", "c", "d") else None,
                "exp": one_line(str(item.get("explanation") or "")), "doubt": "", "ai": True}
    except (KeyError, TypeError, AttributeError):
        return None


def norm(text):
    return re.sub(r"[\s।,.?!:;\"'()\-–—]+", "", text)


def similar(a, b):
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def plan_ai(pages, texts, found):
    """किन pages पर AI चाहिए -> {page: (भेजने वाले pages, गायब नंबर)}"""
    want = {}
    nums = {q["num"] for q in found if q["num"]}
    for i, page in enumerate(pages):
        here = [(k, q) for k, q in enumerate(found) if q["page"] == page]
        missing = set()
        for k, q in here:                       # क्रम में छेद = कोई सवाल OCR से छूटा
            nxt = found[k + 1]["num"] if k + 1 < len(found) else None
            if q["num"] and nxt and 1 < nxt - q["num"] <= 4:
                missing.update(n for n in range(q["num"] + 1, nxt) if n not in nums)
        looks_mcq = not here and (texts[page].count(")") >= 2 or "?" in texts[page])
        lost = bool(here) and texts[page].count("Ans") > len(here) + 1
        if lost:
            missing.add("lost")
        if not (looks_mcq or missing or any(q["doubt"] for _, q in here)):
            continue
        send = [page]
        if here and here[-1][1]["doubt"] and i + 1 < len(pages) and pages[i + 1] == page + 1:
            send.append(page + 1)               # आख़िरी सवाल अगले page पर जारी हो सकता है
        elif not here and i + 1 < len(pages) and re.search(r"Answer\s*:", texts[pages[i + 1]]):
            send.append(pages[i + 1])           # slide वाली PDF: उत्तर/व्याख्या अगली slide पर
        want[page] = (send, missing)
    return want


def merge(found, want, replies):
    """OCR + AI -> (साफ़ सवाल, रुके सवाल)"""
    good = [q for q in found if not q["doubt"]]
    held = []
    for q in (q for q in found if q["doubt"]):
        items = [x for x in (from_ai(i, q["page"]) for i in replies.get(q["page"], [])) if x]
        match = next((x for x in items
                      if q["num"] and x["num"] == q["num"] and similar(x["q"], q["q"]) > 0.3), None)
        match = match or next((x for x in items if similar(x["q"], q["q"]) > 0.6), None)
        if not match or match["ans"] is None:
            held.append(q)
        elif q["ans"] is not None and q["ans"] != match["ans"]:
            held.append({**q, "doubt": "OCR और AI का उत्तर अलग"})
        else:
            good.append(match)
    # जो सवाल OCR से छूट गए (पूरा page या नंबर का छेद), वे AI से
    for page, (_, missing) in want.items():
        whole = not any(q["page"] == page for q in found)
        for x in (from_ai(i, page) for i in replies.get(page, [])):
            unseen = "lost" in missing and x and all(similar(x["q"], q["q"]) < 0.5 for q in found)
            if x and (whole or unseen or x["num"] in missing):
                if x["ans"] is None:
                    held.append({**x, "doubt": "page पर उत्तर नहीं दिखा"})
                else:
                    good.append(x)
    good.sort(key=lambda q: (q["page"], q["num"] or 0))
    final, seen = [], set()
    for q in good:                              # दो pages भेजने से दोहराव
        mark = (norm(q["q"]), tuple(map(norm, q["opts"])))
        if mark in seen:
            continue
        seen.add(mark)
        if to_text(q):
            final.append(q)
        else:
            held.append({**q, "doubt": "format जाँच में फेल"})
    return final, held


def queue_text(title, batch):
    """एक वीडियो की फ़ाइल -> (text, कितने प्रश्न पढ़े जाएँगे)"""
    for with_exp in (True, False):
        body = [to_text(q if with_exp else {**q, "exp": ""}, n) for n, q in enumerate(batch, 1)]
        text = title + "\n" + "".join(body)
        count = len(parse(text)[1])
        if count == len(batch):
            break
    return text, count


def write_queue(title, slug, questions, per_video):
    names = []
    (ROOT / "queue").mkdir(exist_ok=True)
    for k in range(0, len(questions), per_video):
        part = k // per_video + 1
        text, count = queue_text(f"{title} - भाग {part}", questions[k:k + per_video])
        name = f"{slug}-{part:03d}.txt"
        (ROOT / "queue" / name).write_text(text, encoding="utf-8")
        names.append(f"{name} ({count})")
    return names


def write_review(slug, held):
    rows = []
    for q in held:
        letter = "?" if q["ans"] is None else "abcd"[q["ans"]]
        opts = "".join(f"({c}) {o}\n" for c, o in zip("abcd", q["opts"]))
        rows.append(f"page {q['page']}, प्रश्न {q['num'] or '?'} — {q['doubt']}\n"
                    f"{q['q']}\n{opts}सही उत्तर: ({letter})\n")
    (ROOT / "review").mkdir(exist_ok=True)
    (ROOT / "review" / f"{slug}.txt").write_text("\n".join(rows), encoding="utf-8")


def inputs():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf")
    ap.add_argument("--pages", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--per-video", type=int, default=25)
    a = ap.parse_args()
    a.url = ""
    event = os.environ.get("GITHUB_EVENT_PATH")
    if event and not a.pdf:
        i = load_json(event).get("inputs") or {}
        a.url, a.pages, a.title = i.get("pdf_link", ""), i.get("pages") or "", i.get("title") or ""
        a.per_video = int(i.get("per_video") or 25)
    return a


def file_hash(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def main():
    a = inputs()
    if a.pdf or a.url:
        process(a)
        return
    books = sorted(p for p in (ROOT / "pdfs").glob("*") if p.suffix.lower() == ".pdf")
    if not books:
        raise SystemExit("pdfs/ folder में कोई PDF नहीं, और pdf_link भी खाली है।")
    for book in books:
        complete = process(argparse.Namespace(pdf=str(book), url="", pages=a.pages,
                                   title=a.title if a.title and len(books) == 1 else book.stem,
                                   per_video=a.per_video))
        if complete:
            book.unlink()                       # रुका या AI के बिना अधूरा रहा तो फ़ाइल रहेगी


def process(a):
    # नाम नहीं, फ़ाइल के अंदर से पहचान — उसी नाम की नई PDF पर पुराना OCR न लगे
    source = a.url or file_hash(a.pdf)
    key = hashlib.sha1(f"{source}|{a.pages}".encode()).hexdigest()[:12]
    work = ROOT / "work" / "pdf" / key
    work.mkdir(parents=True, exist_ok=True)
    pdf = Path(a.pdf) if a.pdf else work / "book.pdf"
    if not pdf.exists():
        download(a.url, pdf)
    total = int(re.search(r"Pages:\s*(\d+)", sh(["pdfinfo", str(pdf)])).group(1))
    pages = page_list(a.pages, total)
    title = one_line(a.title) or "क्विज़"
    slug = (re.sub(r"[^\wऀ-ॿ]+", "-", a.title).strip("-") or "pdf") + "-" + key[:4]

    texts = {}
    for n, p in enumerate(pages, 1):
        texts[p] = ocr_page(pdf, p, work)
        print(f"OCR page {p} ({n}/{len(pages)})", flush=True)
    found = [read_block(*b) for b in split_blocks([(p, texts[p]) for p in pages])]
    want = plan_ai(pages, texts, found)

    gem_key, replies = os.environ.get("GEMINI_API_KEY", "").strip(), {}
    if gem_key:
        model = load_config().get("gemini_model", "gemini-flash-latest")
        for page, (send, _) in want.items():
            try:
                replies[page] = ask_gemini(pdf, send, work, gem_key, model)
            except AiStop as e:
                msg = (f"⏸️ PDF का काम रुका (Gemini): {e}\n{len(replies)}/{len(want)} pages हो चुके हैं। "
                       "बाद में वही link और pages देकर दोबारा चलाएँ।\n" + notify.run_link())
                notify.send(msg)
                raise SystemExit(msg)
            print(f"Gemini page {page}", flush=True)

    good, held = merge(found, want, replies)
    names = write_queue(title, slug, good, max(1, a.per_video))
    if held:
        write_review(slug, held)

    by_ai = sum(1 for q in good if q.get("ai"))
    lines = [f"📘 PDF के {len(pages)} pages से {len(good)} प्रश्न कतार में ({len(good) - by_ai} OCR से, {by_ai} AI से)।",
             f"AI को भेजे pages: {len(replies)}", f"रुके प्रश्न (review/): {len(held)}",
             "फ़ाइलें: " + (", ".join(names) or "कोई नहीं")]
    if want and not gem_key:
        lines.append(f"⚠️ GEMINI_API_KEY नहीं है — {len(want)} pages AI के बिना रह गए।")
    report = "\n".join(lines)
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report.replace("\n", "  \n") + "\n")
    notify.send(report)
    return bool(gem_key) or not want


if __name__ == "__main__":
    main()
