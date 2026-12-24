#!/usr/bin/env python3
"""PDF -> queue/*.txt : पहले OCR, शक वाले pages पर ही Gemini।

GitHub Actions में inputs event फ़ाइल से पढ़े जाते हैं (ताकि PDF का link log में न दिखे)।
pdf_link न हो तो pdfs/ की PDF से हर बार सिर्फ़ एक फ़ाइल (25-30 प्रश्न) बनती है; अगली बार वहीं से आगे।
कहाँ तक पढ़ा, यह pdfs/progress.json में रहता है। किताब ख़त्म होने पर PDF हट जाती है।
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
from ocr_mcq import (clean_question, crop_letter, dedupe, one_line, read_block, set_answers,  # noqa: E402
                     split_blocks, to_text)
from parse_quiz import parse  # noqa: E402
import notify  # noqa: E402
import apsdv_text  # noqa: E402
import apnatest  # noqa: E402
import imgdeck  # noqa: E402

EXTRA = 5                  # per_video 25 हो तो एक फ़ाइल में ज़्यादा से ज़्यादा 30
MAX_PAGES = 80             # एक run में इससे ज़्यादा page नहीं

PROMPT = """These are page images from an Indian competitive-exam MCQ book or lecture slide.
Copy every multiple-choice question that is visible. Return a JSON array; each item:
{"number": int or null, "question": str, "exam": str, "options": [4 strings], "answer": "a"|"b"|"c"|"d"|null, "explanation": str}
Rules:
- Use the Hindi text when a question is printed in both Hindi and English.
- "answer" must be ONLY what the page itself shows: a printed answer key, or a hand-drawn tick/circle on one option.
  Never solve the question yourself. If the page does not show the answer, or it is unclear, use null.
- "explanation" only if printed on the page, otherwise "".
- "exam": the exam name / date / shift printed next to that question (for example "SSC CGL 2022 Shift-1" or "RRB Group D 17/08/2022"), kept short. Copy it only if it is printed, otherwise "". Never guess it. Do not repeat it inside "question".
- A page may be given as two images: the LEFT column, then the RIGHT column (then the next page the same way). Read them in that order; a question can start at the bottom of the left column and continue at the top of the right column.
- In books with an "Ans. (c):" box under each question, the answer is the letter in that box and the explanation is the text inside the box. The exam name (e.g. "RRB NTPC (Stage-2) 14/06/2022 (Shift-I)") is printed just above that box: use it as "exam" for that question.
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
        layer = apsdv_text.page_text(pdf, page)     # पुराने APS-DV फ़ॉन्ट का text layer साफ़ बदल सके तो OCR नहीं
        if layer:
            out.write_text(layer, encoding="utf-8")
            return layer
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


def _halves(im, jpg_bytes, cut):
    import io
    w, h = im.size
    out = []
    for box in ((0, 0, cut, h), (cut + 1, 0, w, h)):
        buf = io.BytesIO()
        im.crop(box).save(buf, "JPEG", quality=88)
        out.append(buf.getvalue())
    return out


def split_columns(jpg_bytes):
    """दो कॉलम वाला page हो तो बीच की खाली पट्टी पर काटकर [बायाँ, दायाँ] (हर एक बड़ा और साफ़ पढ़ने लायक); नहीं तो [पूरा]।"""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(jpg_bytes)).convert("L")
        w, h = im.size
        px = im.load()
        lo, hi = int(w * 0.42), int(w * 0.58)
        top, bot = int(h * 0.06), int(h * 0.94)            # ऊपर-नीचे की पट्टी (header/footer) गिनती से बाहर
        blank, frac = [], []
        for x in range(lo, hi):
            dark = sum(1 for y in range(top, bot, 2) if px[x, y] < 160)
            frac.append(dark / ((bot - top) / 2))
            blank.append(frac[-1] < 0.03)
        lines = [i for i, f in enumerate(frac) if f > 0.85]        # दोनों कॉलम के बीच पूरी ऊँचाई की खड़ी रेखा
        if lines:
            return _halves(im, jpg_bytes, lo + lines[len(lines) // 2])
        best, run, start = (0, 0), 0, 0
        for i, b in enumerate(blank + [False]):
            if b:
                if run == 0:
                    start = i
                run += 1
            else:
                if run > best[0]:
                    best = (run, start)
                run = 0
        if best[0] < max(5, int(w * 0.004)):
            return [jpg_bytes]
        return _halves(im, jpg_bytes, lo + best[1] + best[0] // 2)
    except Exception as e:  # noqa: BLE001
        print("कॉलम नहीं काट सके, पूरा page भेज रहे:", e, flush=True)
        return [jpg_bytes]


def page_images(pdf, page, work):
    sh(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "150", "-jpeg", "-singlefile", str(pdf), str(work / "ai")])
    return split_columns((work / "ai.jpg").read_bytes())


def _ask_gemini(pdf, pages, work, key, model, waits=(30, 60, 120, 0)):
    cache = work / f"ai_{'_'.join(map(str, pages))}.json"
    if cache.exists():
        return load_json(cache)
    parts = [{"text": PROMPT}]
    for p in pages:
        for img in page_images(pdf, p, work):
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(img).decode()}})
    body = json.dumps({"contents": [{"parts": parts}],
                       "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    error = ""
    for wait in waits:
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
        q = clean_question(str(item["question"]))
        ans = str(item.get("answer") or "").strip().lower()
        num = item.get("number")
        if len(opts) != 4 or not q or not all(opts):
            return None
        return {"num": num if isinstance(num, int) else None, "page": page, "q": q, "opts": opts,
                "ans": "abcd".index(ans) if ans in ("a", "b", "c", "d") else None,
                "exp": one_line(str(item.get("explanation") or "")), "doubt": "", "ai": True,
                "exam": one_line(str(item.get("exam") or ""))[:45]}
    except (KeyError, TypeError, AttributeError):
        return None


EXP_PROMPT = """नीचे बहुविकल्पीय प्रश्न JSON में हैं; "correct" सही उत्तर है।
हर प्रश्न के लिए आसान हिंदी में 2-3 वाक्यों की सही व्याख्या लिखो कि वह उत्तर क्यों सही है।
विकल्पों के अक्षर (a, b, c, d), markdown या सूची मत लिखो।
JSON array लौटाओ: [{"id": int, "explanation": str}]
"""


def _add_explanations(questions, key, model, waits=(30, 60, 120, 0)):
    """जिन प्रश्नों में व्याख्या नहीं है, उनकी Gemini से लिखवाएँ।"""
    todo = [q for q in questions if not q.get("exp")]
    if not todo or not key:
        return
    rows = [{"id": i, "question": q["q"], "options": q["opts"], "correct": q["opts"][q["ans"]]}
            for i, q in enumerate(todo)]
    body = json.dumps({"contents": [{"parts": [{"text": EXP_PROMPT + json.dumps(rows, ensure_ascii=False)}]}],
                       "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    error = ""
    for wait in waits:
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                res = json.load(r)
            got = {int(x["id"]): one_line(str(x["explanation"]))
                   for x in json.loads(res["candidates"][0]["content"]["parts"][0]["text"])}
            if not all(got.get(i) for i in range(len(todo))):
                raise ValueError("कुछ व्याख्या नहीं मिलीं")
            for i, q in enumerate(todo):
                q["exp"] = got[i]
            return
        except urllib.error.HTTPError as e:
            error = f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as e:
            error = f"{type(e).__name__}: {e}"
        time.sleep(wait)
    raise AiStop(error)


def gemini_keys():
    """Gemini की सारी keys (GEMINI_API_KEY, _1, _2, _3) — एक रुके तो अगली।"""
    keys = []
    for name in ("GEMINI_API_KEY", "GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
        v = os.environ.get(name, "").strip()
        if v and v not in keys:
            keys.append(v)
    return keys


def groq_key():
    return os.environ.get("GROQ_API_KEY", "").strip()


def or_key():
    return os.environ.get("OPENROUTER_API_KEY", "").strip()


def any_ai():
    return bool(gemini_keys() or groq_key() or or_key())


def chat_json(label, url, key, models, parts):
    """OpenAI जैसा API (Groq / OpenRouter): models बारी-बारी आज़माता है। parts = [{"text"}|{"image": b64 jpeg}]।
    404/400/402/403 (मॉडल बंद/बदला) -> तुरंत अगला मॉडल; 429/5xx -> थोड़ा रुककर फिर अगला। सब विफल हों तो AiStop।"""
    content = []
    for part in parts:
        if "text" in part:
            content.append({"type": "text", "text": part["text"]})
        else:
            content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + part["image"]}})
    if all("text" in part for part in parts):
        content = "\n\n".join(part["text"] for part in parts)   # text वाले मॉडल को content string चाहिए
    error = f"{label}: कोई मॉडल नहीं मिला"
    for model in models:
        body = json.dumps({"model": model, "temperature": 0,
                           "messages": [{"role": "user", "content": content}]}).encode()
        req = urllib.request.Request(url, data=body,
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + key,
                                              "User-Agent": "Mozilla/5.0 (compatible; BGQuizBot/1.0)"})
        for wait in (20, 0):
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    res = json.load(r)
                text = res["choices"][0]["message"]["content"].strip()
                text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
                items = json.loads(text)
                if not isinstance(items, list):
                    raise ValueError("list नहीं मिली")
                print(f"{label}: {model} OK", flush=True)
                return items
            except urllib.error.HTTPError as e:
                error = f"{label} {model} HTTP {e.code}: {e.read().decode(errors='replace')[:200]}"
                if e.code not in (429, 500, 502, 503, 504):
                    break
            except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as e:
                error = f"{label} {model} {type(e).__name__}: {e}"
                break
            if wait:
                time.sleep(wait)
        print("⚠️", error[:240], flush=True)
    raise AiStop(error)


def openrouter_models(vision):
    """OpenRouter के अभी-मुफ़्त मॉडल (सूची से अपने आप); config वाले नाम पहले, आख़िर में openrouter/free।"""
    cfg = load_config()
    names = [cfg.get("openrouter_vision_model" if vision else "openrouter_model", "")]
    try:
        with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=30) as r:
            data = json.load(r).get("data", [])
        free = []
        for m in data:
            pr = m.get("pricing") or {}
            if str(pr.get("prompt")) != "0" or str(pr.get("completion")) != "0":
                continue
            outs = (m.get("architecture") or {}).get("output_modalities") or ["text"]
            if set(outs) != {"text"} or any(x in m["id"] for x in ("lyria", "audio", "tts", "image")):
                continue   # सिर्फ़ text लौटाने वाले मॉडल (संगीत/ऑडियो/चित्र वाले नहीं)
            mods = (m.get("architecture") or {}).get("input_modalities") or []
            if vision and "image" not in mods:
                continue
            if not vision and any(x in m["id"] for x in ("vision", "-vl", "guard", "embed")):
                continue
            free.append((int(m.get("context_length") or 0), m["id"]))
        names += [i for _, i in sorted(free, reverse=True)[:6]]
    except Exception as e:  # noqa: BLE001
        print("OpenRouter मॉडल सूची नहीं मिली:", e, flush=True)
    names.append("openrouter/free")
    return [n for n in dict.fromkeys(names) if n]


def groq_models(vision, cfg):
    """Groq के अभी-चालू मॉडल (सूची से अपने आप): config वाला पहले, फिर vision (scout/maverick/vl) या text मॉडल।"""
    first = cfg.get("groq_vision_model" if vision else "groq_model", "")
    found = []
    try:
        req = urllib.request.Request("https://api.groq.com/openai/v1/models",
                                     headers={"Authorization": "Bearer " + groq_key(),
                                              "User-Agent": "Mozilla/5.0 (compatible; BGQuizBot/1.0)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            ids = [m["id"] for m in json.load(r).get("data", []) if m.get("active", True)]
        bad = ("whisper", "guard", "tts", "playai", "orpheus", "embed", "distil")
        ids = [i for i in ids if not any(b in i for b in bad)]
        print("Groq के मॉडल:", ", ".join(ids)[:600], flush=True)
        if vision:
            found = [i for i in ids if re.search(r"scout|maverick|vision|-vl|vl-|llama-4|gemma|qwen|kimi", i)]
        else:
            found = [i for i in ids if re.search(r"70b|120b|versatile|gpt-oss|kimi|qwen", i)]
    except Exception as e:  # noqa: BLE001
        print("Groq मॉडल सूची नहीं मिली:", e, flush=True)
    names = [first] + found[:8]
    if not vision:
        names.append("llama-3.3-70b-versatile")
    return [n for n in dict.fromkeys(names) if n]


GROQ_MAX_IMAGES = 3        # Groq का vision मॉडल एक अनुरोध में इतनी ही तस्वीर लेता है


def image_chunks(parts, limit=GROQ_MAX_IMAGES):
    """parts को ऐसे टुकड़ों में बाँटता है कि हर में <= limit तस्वीर हों; एक page के दोनों कॉलम साथ रहें।"""
    texts = [x for x in parts if "image" not in x]
    pages = {}
    for n, x in enumerate(x for x in parts if "image" in x):
        pages.setdefault(x.get("page", f"#{n}"), []).append(x)
    chunks = [[]]
    for images in pages.values():
        if chunks[-1] and len(chunks[-1]) + len(images) > limit:
            chunks.append([])
        chunks[-1] += images
    return [texts + c for c in chunks]


def backup_json(parts, vision):
    """Gemini के बाद: Groq, फिर OpenRouter। दोनों विफल हों तो AiStop।"""
    cfg, errors = load_config(), []
    if groq_key():
        models = groq_models(vision, cfg)
        try:
            items = []
            for chunk in image_chunks(parts):
                items += chat_json("Groq", "https://api.groq.com/openai/v1/chat/completions", groq_key(), models, chunk)
            return items
        except AiStop as e:
            errors.append(str(e))
    if or_key():
        try:
            return chat_json("OpenRouter", "https://openrouter.ai/api/v1/chat/completions", or_key(),
                             openrouter_models(vision), parts)
        except AiStop as e:
            errors.append(str(e))
    raise AiStop(" || ".join(errors) or "कोई backup AI key नहीं है")


DEAD_KEYS = set()      # (model, key) जिनकी quota इस run में ख़त्म हो चुकी
DEFAULT_GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash"]


def gemini_models():
    """config.json का "gemini_models" क्रम; एक मॉडल की सारी keys रुकें तो अगला मॉडल।"""
    return load_config().get("gemini_models") or DEFAULT_GEMINI_MODELS


def ask_gemini(pdf, pages, work, key):
    """पेज पढ़ना: Gemini की हर key बारी-बारी, फिर Groq, फिर OpenRouter।"""
    keys, errors = gemini_keys(), []
    tries = [(m, i, k) for m in gemini_models() for i, k in enumerate(keys, 1)]
    for n, (model, i, k) in enumerate(tries, 1):
        if (model, k) in DEAD_KEYS:   # इस run में quota खत्म हो चुकी key पर समय नहीं गँवाना
            errors.append(f"Gemini key #{i} {model}: quota खत्म (इस run में छोड़ी)")
            continue
        try:
            return _ask_gemini(pdf, pages, work, k, model, waits=(5, 0) if n < len(tries) else (30, 60, 120, 0))
        except AiStop as e:
            errors.append(f"Gemini key #{i} {model}: {str(e)[:150]}")
            print("⚠️", errors[-1], flush=True)
            if "429" in str(e):
                DEAD_KEYS.add((model, k))
    if not (groq_key() or or_key()):
        raise AiStop(" || ".join(errors) or "कोई AI key नहीं है")
    print("Gemini रुका -> Groq/OpenRouter", flush=True)
    cache = work / f"ai_{'_'.join(map(str, pages))}.json"
    if cache.exists():
        return load_json(cache)
    parts = [{"text": PROMPT}]
    for p in pages:
        for img in page_images(pdf, p, work):
            parts.append({"image": base64.b64encode(img).decode(), "page": p})
    items = backup_json(parts, vision=True)
    save_json(cache, items)
    return items


def add_explanations(questions, key=None):
    """व्याख्या: Gemini की हर key बारी-बारी, फिर Groq, फिर OpenRouter।"""
    todo = [q for q in questions if not q.get("exp")]
    if not todo or not any_ai():
        return
    keys, errors = gemini_keys(), []
    tries = [(m, i, k) for m in gemini_models() for i, k in enumerate(keys, 1)]
    for n, (model, i, k) in enumerate(tries, 1):
        if (model, k) in DEAD_KEYS:   # इस run में quota खत्म हो चुकी key पर समय नहीं गँवाना
            errors.append(f"Gemini key #{i} {model}: quota खत्म (इस run में छोड़ी)")
            continue
        try:
            return _add_explanations(questions, k, model, waits=(5, 0) if n < len(tries) else (30, 60, 120, 0))
        except AiStop as e:
            errors.append(f"Gemini key #{i} {model}: {str(e)[:150]}")
            print("⚠️", errors[-1], flush=True)
            if "429" in str(e):
                DEAD_KEYS.add((model, k))
    if not (groq_key() or or_key()):
        raise AiStop(" || ".join(errors) or "कोई AI key नहीं है")
    print("Gemini रुका -> Groq/OpenRouter", flush=True)
    rows = [{"id": i, "question": q["q"], "options": q["opts"], "correct": q["opts"][q["ans"]]}
            for i, q in enumerate(todo)]
    got_list = backup_json([{"text": EXP_PROMPT + json.dumps(rows, ensure_ascii=False)}], vision=False)
    try:
        got = {int(x["id"]): one_line(str(x["explanation"])) for x in got_list}
    except (KeyError, TypeError, ValueError):
        raise AiStop("backup AI: गलत आकार का जवाब")
    if not all(got.get(i) for i in range(len(todo))):
        raise AiStop("backup AI: कुछ व्याख्या नहीं मिलीं")
    for i, q in enumerate(todo):
        q["exp"] = got[i]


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
        looks_mcq = (not here and (texts[page].count(")") >= 2 or "?" in texts[page])
                     and not re.match(r"\W*Answer\s*:", texts[page]))     # उत्तर वाली slide पहले ही भेजी जा चुकी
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
    final = []
    for q in dedupe(good):                      # दो pages भेजने से या OCR+AI से दोहराव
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


def write_queue(title, slug, questions, per_video, custom=False):
    names = []
    (ROOT / "queue").mkdir(exist_ok=True)
    for k in range(0, len(questions), per_video):
        part = k // per_video + 1
        text, count = queue_text(part_title(title, part, custom), questions[k:k + per_video])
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
                    f"{q['q']}\n{opts}सही उत्तर: ({letter})\n\n")
    (ROOT / "review").mkdir(exist_ok=True)
    with open(ROOT / "review" / f"{slug}.txt", "a", encoding="utf-8") as f:
        f.write("".join(rows))


def extract(pdf, pages, keep, work, gem_key):
    """pages पढ़ें; keep वाले pages से शुरू होने वाले प्रश्न -> (साफ़, रुके, AI चाहिए वाले, AI के जवाब)"""
    if imgdeck.is_image_deck(pdf):                  # तस्वीर वाली स्लाइड-PDF (प्रश्न-स्लाइड के बाद उत्तर-स्लाइड)
        good, held = [], []
        total = len(imgdeck._doc(pdf))
        for p in keep:
            g, h = imgdeck.extract_page(pdf, p, work, total)
            good += g
            for q in h:
                if q.get("ans") is not None and any_ai():   # उत्तर मिला पर पढ़ाई कमज़ोर: तस्वीर से AI
                    ai = [x for x in (from_ai(i, p) for i in ask_gemini(pdf, [p], work, gem_key)) if x]
                    print(f"Gemini slide {p}", flush=True)
                    m = ai[0] if len(ai) == 1 else next((x for x in ai if similar(x["q"], q["q"]) > 0.35), None)
                    if m:
                        good.append({**m, "ans": q["ans"], "exp": q["exp"] or m.get("exp", ""), "page": p})
                        continue
                held.append(q)
        return good, held, {}, {}
    if apnatest.is_apnatest(pdf):                   # ApnaTest किताब: प्रश्न एक जगह, उत्तर आगे के पन्नों में
        good, held = [], []
        for p in keep:
            g, h = apnatest.extract_page(pdf, p, work)
            good += g
            if h and any_ai():                      # सिर्फ़ जिन पन्नों पर शक वाले प्रश्न बचे, वहीं AI (तस्वीर से)
                ai = [x for x in (from_ai(i, p) for i in ask_gemini(pdf, [p], work, gem_key)) if x]
                print(f"Gemini page {p} (शक वाले {len(h)})", flush=True)
                for q in h:
                    m = next((x for x in ai if q["num"] and x["num"] == q["num"] and similar(x["q"], q["q"]) > 0.3), None) \
                        or next((x for x in ai if similar(x["q"], q["q"]) > 0.6), None)
                    ans = apnatest.answer_for(pdf, p, (m or {}).get("num") or q["num"]) if m else None
                    if m and ans is not None:       # प्रश्न-विकल्प AI से, उत्तर किताब के उत्तर-पन्नों से
                        good.append({**m, "ans": ans, "page": p})
                    else:
                        held += [{**q, "doubt": q["doubt"] or "AI भी नहीं पढ़ पाया"}]
            else:
                held += h
        return good, held, {}, {}
    texts = {p: ocr_page(pdf, p, work) for p in pages}
    found = [read_block(*b) for b in split_blocks([(p, texts[p]) for p in pages])]
    want = {p: v for p, v in plan_ai(pages, texts, found).items() if p in keep}
    replies = {}
    if any_ai():
        for page, (send, _) in want.items():
            replies[page] = ask_gemini(pdf, send, work, gem_key)
            print(f"Gemini page {page}", flush=True)
    good, held = merge([q for q in found if q["page"] in keep], want, replies)
    return good, held, want, replies


def summary(lines):
    report = "\n".join(lines)
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report.replace("\n", "  \n") + "\n")
    notify.send(report)


def stopped(error, note):
    msg = f"⏸️ PDF का काम रुका (AI): {error}\n{note}\n" + notify.run_link()
    notify.send(msg)
    raise SystemExit(msg)


def file_title(book):
    """.url फ़ाइल की दूसरी लाइन 'शीर्षक: ...' (या 'title: ...') हो तो वही title; नहीं तो ''।"""
    if book.suffix.lower() != ".url":
        return ""
    for line in book.read_text(encoding="utf-8-sig").splitlines()[1:]:
        m = re.match(r"\s*(?:शीर्षक|title)\s*[:：=]\s*(.+)", line, re.I)
        if m:
            return one_line(m.group(1))
    return ""


def part_title(title, part, custom):
    """अपना title हो तो 'title | part N', नहीं तो 'title - भाग N'"""
    if not custom:
        return f"{title} - भाग {part}"
    m = re.search(r"\s*\|?\s*(part|भाग)\s*$", title, re.I)      # title के अंत में लिखा PART/part जैसा है, वैसा ही रहे
    base, word = (title[:m.start()], m.group(1)) if m else (title, "part")
    return f"{base} | {word} {part}"


def book_title(stem):
    """8. Railway_Science_Hindi_Done -> Railway Science Hindi"""
    name = re.sub(r"^\s*\d+\s*[.)\-_]+", "", stem).replace("_", " ")
    return one_line(re.sub(r"(?i)\b(done|final|copy)\b", "", name)) or stem


ACTIVE_BOOKS = 2           # एक समय में इतनी किताबें चालू (नाम के क्रम में पहली); बाकी बैकअप
SEQ_START = 1000           # queue फ़ाइल का क्रम-नंबर (पुरानी फ़ाइलों से बड़ा), ताकि किताबें बारी-बारी से निकलें


class BookStop(Exception):
    """एक किताब पर AI रुका; progress सेव है, दूसरी किताब आज़माई जा सकती है।"""
    def __init__(self, error, note):
        super().__init__(str(error))
        self.error, self.note = error, note


def pdf_files():
    """pdfs/ की किताबें: .pdf (सीधी फ़ाइल) या .url (बड़ी PDF का Release/Drive link, फ़ाइल में सिर्फ़ link)।"""
    return sorted(p for p in (ROOT / "pdfs").glob("*") if p.suffix.lower() in (".pdf", ".url"))


def local_pdf(book):
    """.url फ़ाइल हो तो PDF उतारकर उसका रास्ता; .pdf हो तो वही।"""
    if book.suffix.lower() != ".url":
        return book
    lines = [x.strip() for x in book.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    if not lines or not lines[0].startswith("http"):
        raise BookStop(f"{book.name} में link नहीं है", "फ़ाइल में सिर्फ़ PDF का link (https://...) लिखें।")
    dest = ROOT / "work" / "pdf-dl" / (hashlib.sha1(lines[0].encode()).hexdigest()[:12] + ".pdf")
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            download(lines[0], dest)
        except SystemExit as e:                       # एक किताब का link खराब हो तो दूसरी चले
            raise BookStop(f"{book.name}: {e}", "link जाँचें (Release publish हो, file सबको दिखे)।")
    return dest


def pdf_total(book):
    try:
        return int(re.search(r"Pages:\s*(\d+)", sh(["pdfinfo", str(book)])).group(1))
    except Exception:  # noqa: BLE001
        return 0


def next_batch(a):
    """pdfs/ की पहली 2 किताबों से बारी-बारी एक-एक फ़ाइल; एक अटके तो दूसरी से। बाकी किताबें बैकअप।"""
    books = pdf_files()
    if not books:
        print("pdfs/ में कोई PDF नहीं।")
        return
    if not any_ai():
        raise SystemExit("GEMINI_API_KEY (या GROQ_API_KEY / OPENROUTER_API_KEY) secret डालें, तभी किताब आगे पढ़ी जाएगी (वरना शक वाले प्रश्न छूट जाएँगे)।")
    state_file = ROOT / "pdfs" / "progress.json"
    states = load_json(state_file) if state_file.exists() else {}
    active = books[:ACTIVE_BOOKS]
    names = [b.name for b in active]
    order = active
    if states.get("__last__") in names:                       # पिछली बार जिससे बनी, उसके बाद वाली पहले
        i = names.index(states["__last__"])
        order = active[i + 1:] + active[:i + 1]
    lines, errors = [], []
    for book in order:
        try:
            lines += run_book(a, book, states, state_file)
        except BookStop as e:
            errors.append(f"{book.name}: {e.error}")
            lines.append(f"⚠️ {book.name} पर रुका ({str(e.error)[:90]}) — दूसरी किताब से चलाया")
            continue
        states["__last__"] = book.name
        save_json(state_file, states)
        break
    else:
        stopped(" || ".join(errors), "चालू किताबों पर AI रुका। प्रश्न सेव हैं, अगली run यहीं से चलेगी।")
    left = pdf_files()
    def stat(book):
        st = states.get(book.name) or {}
        total = st.get("total") or (pdf_total(book) if book.suffix.lower() == ".pdf" else "?")
        return f"{book.name} (page {max(st.get('next', 1) - 1, 0)}/{total})"
    lines.append("📚 चालू: " + (", ".join(stat(b) for b in left[:ACTIVE_BOOKS]) or "कोई नहीं"))
    if left[ACTIVE_BOOKS:]:
        lines.append("🗂️ बैकअप में: " + ", ".join(b.name for b in left[ACTIVE_BOOKS:]))
    summary(lines)


def run_book(a, book, states, state_file):
    """एक किताब से अगली एक फ़ाइल। लौटाता है: सूचना की पंक्तियाँ। AI रुके तो BookStop।"""
    gem_key = os.environ.get("GEMINI_API_KEY", "").strip()
    src = local_pdf(book)                                   # .url हो तो पहले PDF उतरती है
    digest = file_hash(src)
    st = states.get(book.name)
    if not st or st.get("hash") != digest:
        st = {"hash": digest, "next": 1, "part": 1, "carry": []}
    states[book.name] = st
    work = ROOT / "work" / "pdf" / digest[:12]
    work.mkdir(parents=True, exist_ok=True)
    total = pdf_total(src)
    st["total"] = total
    custom_title = file_title(book)
    title = a.title or custom_title or book_title(book.stem)
    custom = bool(custom_title and not a.title)
    slug = (re.sub(r"[^\wऀ-ॿ]+", "-", book.stem).strip("-") or "pdf") + "-" + digest[:4]
    want_n, start, held_n = max(1, a.per_video), st["next"], 0

    while len(st["carry"]) < want_n and st["next"] <= total and st["next"] - start < MAX_PAGES:
        page = st["next"]
        pages = [page, page + 1] if page < total else [page]   # अगला page: अधूरा प्रश्न पूरा करने के लिए
        try:
            good, held, _, replies = extract(src, pages, [page], work, gem_key)
        except AiStop as e:
            save_json(state_file, states)
            raise BookStop(e, f"page {page} पर रुका। अगली run यहीं से चलेगी।")
        st["carry"] = dedupe(st["carry"] + good)
        if held:
            write_review(slug, held)
            held_n += len(held)
        st["next"] = page + 1
        ai_n = len(replies.get(page, []))
        extra = (f", रुके {len(held)}" if held else "") + (f", AI ने {ai_n} पढ़े" if ai_n else "")
        print(f"page {page}/{total}: {len(good)} प्रश्न{extra} (कुल {len(st['carry'])})", flush=True)

    done = st["next"] > total
    batch = []
    if len(st["carry"]) >= want_n or (done and st["carry"]):
        try:
            add_explanations(st["carry"][:want_n + EXTRA], gem_key)
        except AiStop as e:
            save_json(state_file, states)
            raise BookStop(e, "व्याख्या नहीं बनीं। प्रश्न सेव हैं, अगली run यहीं से चलेगी।")
        batch, st["carry"] = st["carry"][:want_n + EXTRA], st["carry"][want_n + EXTRA:]
    name = ""
    if batch:
        text, count = queue_text(part_title(title, st["part"], custom), batch)
        seq = int(states.get("__seq__", SEQ_START))
        states["__seq__"] = seq + 1
        name = f"{seq:05d}-{slug}-{st['part']:03d}.txt"      # क्रम-नंबर पहले: कतार में किताबें बारी-बारी
        (ROOT / "queue").mkdir(exist_ok=True)
        (ROOT / "queue" / name).write_text(text, encoding="utf-8")
        st["part"] += 1
    if done and not st["carry"]:
        del states[book.name]
        book.unlink()
    save_json(state_file, states)
    return ([f"📘 {book.name}: page {start}-{st['next'] - 1} (कुल {total})",
             f"नई फ़ाइल: {name} — {len(batch)} प्रश्न" if name else "अभी पूरे प्रश्न नहीं हुए, अगली run आगे पढ़ेगी।",
             f"अगली बार के लिए बचे: {len(st['carry'])}, रुके (review/): {held_n}"]
            + (["✅ किताब पूरी हुई।"] if done and not st["carry"] else []))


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
    else:
        next_batch(a)


def process(a):
    """Drive link या --pdf: दिए गए सारे pages एक साथ।"""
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

    gem_key = os.environ.get("GEMINI_API_KEY", "").strip()
    try:
        good, held, want, replies = extract(pdf, pages, pages, work, gem_key)
    except AiStop as e:
        stopped(e, "बाद में वही link और pages देकर दोबारा चलाएँ।")
    try:
        add_explanations(good, gem_key)
    except AiStop as e:
        stopped(e, "बाद में वही link और pages देकर दोबारा चलाएँ।")
    names = write_queue(title, slug, good, max(1, a.per_video))
    if held:
        write_review(slug, held)

    by_ai = sum(1 for q in good if q.get("ai"))
    lines = [f"📘 PDF के {len(pages)} pages से {len(good)} प्रश्न कतार में ({len(good) - by_ai} OCR से, {by_ai} AI से)।",
             f"AI को भेजे pages: {len(replies)}", f"रुके प्रश्न (review/): {len(held)}",
             "फ़ाइलें: " + (", ".join(names) or "कोई नहीं")]
    if want and not any_ai():
        lines.append(f"⚠️ GEMINI_API_KEY नहीं है — {len(want)} pages AI के बिना रह गए।")
    summary(lines)


if __name__ == "__main__":
    main()
