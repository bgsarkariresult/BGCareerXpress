#!/usr/bin/env python3
"""Automatically turn newly added books/*.pdf files into quiz videos."""
import hashlib, json, os, re, subprocess, sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_config, save_json
from notify import send

def sh(args):
    print("$", " ".join(map(str, args)), flush=True)
    p = subprocess.run(args, cwd=ROOT, text=True, capture_output=True)
    if p.stdout: print(p.stdout, end="", flush=True)
    if p.returncode:
        if p.stderr: print(p.stderr[-5000:], file=sys.stderr, flush=True)
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(map(str, args))}")
    return p.stdout

def display_name(path):
    return re.sub(r"^\d{10,13}-", "", path.stem).strip() or path.stem

def slug_for(path):
    stem = unicodedata.normalize("NFKD", display_name(path)).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")[:55]
    return slug or ("book_" + hashlib.sha1(path.as_posix().encode()).hexdigest()[:10])

def changed_pdfs():
    if os.environ.get("GITHUB_EVENT_NAME") != "push":
        requested = os.environ.get("INPUT_PDF_PATH", "").strip().replace("\\\\", "/")
        requested = requested.strip('"').strip("'")
        while requested.startswith("./"):
            requested = requested[2:]
        books_dir = ROOT / "books"
        if not requested or requested.rstrip("/") == "books":
            # Empty input or books/ means process every PDF in the books folder.
            return sorted(p for p in books_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf" and "catalog" not in p.parts)
        rel = Path(requested)
        if rel.is_absolute() or ".." in rel.parts or not rel.as_posix().startswith("books/") or rel.suffix.lower() != ".pdf":
            raise RuntimeError(
                f"गलत PDF path: {requested!r}. पूरा path दें (जैसे books/ITITO_2024.pdf), "
                "या सभी PDFs के लिए books/ लिखें। GitHub folder URL न दें।"
            )
        target = ROOT / rel
        if not target.is_file():
            raise RuntimeError(f"चुनी गई PDF नहीं मिली: {requested}. books/ में मौजूद exact filename जाँचें।")
        return [target]
    before, after = os.environ.get("GITHUB_EVENT_BEFORE", ""), os.environ.get("GITHUB_SHA", "")
    if before and set(before) != {"0"}:
        names = sh(["git", "diff", "--name-only", before, after, "--", "books"]).splitlines()
    else:
        names = sh(["git", "ls-tree", "-r", "--name-only", after, "books"]).splitlines()
    return sorted({ROOT / n for n in names if n.lower().endswith(".pdf") and (ROOT / n).is_file() and "catalog" not in n})

def page_count(pdf):
    out = sh(["pdfinfo", str(pdf)])
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    if not m: raise RuntimeError("PDF की कुल pages संख्या नहीं पढ़ पाए।")
    return int(m.group(1))

def main():
    cfg = load_config()
    # Manual workflow_dispatch values override config.json for this run only.
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        overrides = {
            "voice": ("INPUT_VOICE", {"Hindi Male", "Hindi Female"}),
            "video_minutes": ("INPUT_VIDEO_MINUTES", {"auto", "10", "20", "30"}),
            "countdown_seconds": ("INPUT_COUNTDOWN_SECONDS", {"3", "5", "10"}),
            "privacy": ("INPUT_PRIVACY", {"private", "unlisted", "public"}),
        }
        for key, (env_key, allowed) in overrides.items():
            value = os.environ.get(env_key, "").strip()
            if value:
                if value not in allowed:
                    raise RuntimeError(f"Invalid workflow input: {key}={value}")
                cfg[key] = {"Hindi Male": "hi-IN-MadhurNeural", "Hindi Female": "hi-IN-SwaraNeural"}.get(value, value) if key == "voice" else value
        for key, env_key in (
            ("video_title", "INPUT_VIDEO_TITLE"),
            ("video_description", "INPUT_VIDEO_DESCRIPTION"),
        ):
            value = os.environ.get(env_key, "")
            if value.strip():
                cfg[key] = value.strip()
        auto_upload = os.environ.get("INPUT_AUTO_UPLOAD", "").strip().lower()
        if auto_upload:
            if auto_upload not in {"true", "false"}:
                raise RuntimeError("Auto Upload input true/false होना चाहिए।")
            cfg["auto_upload"] = auto_upload == "true"
    pdfs = changed_pdfs()
    if not pdfs:
        send("ℹ️ BG Career Xpress: books/ में कोई नई PDF नहीं मिली।")
        return
    send(f"📚 BG Career Xpress: {len(pdfs)} PDF मिलीं। Automatic processing शुरू।")
    jobs_dir, catalog_dir = ROOT / "jobs", ROOT / "books" / "catalog"
    jobs_dir.mkdir(exist_ok=True); catalog_dir.mkdir(parents=True, exist_ok=True)
    used = set()
    for pdf in pdfs:
        rel = pdf.relative_to(ROOT).as_posix()
        slug = slug_for(pdf)
        if slug in used: slug += "_" + hashlib.sha1(rel.encode()).hexdigest()[:6]
        used.add(slug)
        try:
            pages = page_count(pdf)
            if pages < 1: raise RuntimeError("PDF में कोई page नहीं है।")
            title = display_name(pdf) or "Practice Set"
            job = {"name":slug,"pdf":rel,"question_pages":f"1-{pages}","first_question":1,"count":0,
                   "title_prefix":title,"topic":title,"tags":["BG Career Xpress","Hindi Quiz","Practice Set"]}
            save_json(jobs_dir / f"{slug}.json", job)
            save_json(catalog_dir / f"{slug}.json", {"book_name":title,"description":"Automatically registered from the PDF filename.","pdf_path":rel,"topic":title})
            send(f"📖 PDF मिली: {pdf.name}\n🆔 Auto Job: {slug}\n📄 कुल Pages: {pages}\n🎙 Voice: {cfg.get('voice')}\n⏱ Part Length: {cfg.get('video_minutes')}\n⏳ Countdown: {cfg.get('countdown_seconds')} सेकंड\n🔒 Privacy: {cfg.get('privacy')}\nप्रश्न निकालना शुरू।")
            sh([sys.executable,"scripts/extract.py",f"jobs/{slug}.json"])
            qfile = ROOT / "data" / slug / "questions.json"
            if not qfile.is_file(): raise RuntimeError("questions.json नहीं बनी।")
            questions = json.loads(qfile.read_text(encoding="utf-8"))
            if not questions: raise RuntimeError("PDF से कोई प्रश्न नहीं निकला। PDF में प्रश्नों का layout जाँचें।")
            # बड़े question-paper PDFs में partial OCR को सफल मानकर वीडियो न बनाएँ।
            min_expected = max(1, pages // 10) if pages >= 100 else 1
            if pages >= 100 and len(questions) < min_expected:
                raise RuntimeError(
                    f"PDF extraction अधूरी लग रही है: {pages} pages से केवल {len(questions)} प्रश्न मिले "
                    f"(कम-से-कम {min_expected} अपेक्षित)। वीडियो रोक दिया; extraction log जाँचें।"
                )
            source_numbers = {q.get("source_n") for q in questions if q.get("source_n") is not None}
            no_answer = sum(1 for q in questions if q.get("ans") is None)
            send(f"✅ Extraction पूरा: {pdf.name}\n📝 कुल प्रश्न रिकॉर्ड: {len(questions)}\n🔢 मूल Q.No अलग-अलग: {len(source_numbers)}\n❔ बिना उत्तर: {no_answer}\nअब वीडियो बनना शुरू होगा।")
            render_args = [sys.executable,"scripts/render.py",slug]
            if str(cfg.get("video_minutes", 30)).lower() != "auto":
                render_args += ["--minutes", str(cfg.get("video_minutes", 30))]
            sh(render_args)
            videos = sorted((ROOT / "out" / slug).glob("part*.mp4"))
            if not videos: raise RuntimeError("वीडियो की MP4 फाइल नहीं बनी।")
            total_mb = sum(v.stat().st_size for v in videos)/(1024*1024)
            send(f"🎬 वीडियो तैयार: {pdf.name}\n📦 Parts: {len(videos)}\n💾 Size: {total_mb:.1f} MB\n🎙 Voice: {cfg.get('voice')}\nActions के Artifacts में MP4 और review.html मिलेंगे।")
            if not cfg.get("auto_upload", True):
                send("ℹ️ Auto Upload बंद है। वीडियो केवल GitHub Actions Artifact में रखा गया है।")
            elif all(os.environ.get(k) for k in ("YT_CLIENT_ID","YT_CLIENT_SECRET","YT_REFRESH_TOKEN")):
                send(f"⬆️ YouTube upload शुरू: {pdf.name} ({len(videos)} Parts)")
                sh([sys.executable,"scripts/upload.py",slug])
            else:
                send("ℹ️ YouTube upload नहीं किया: YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN Secrets उपलब्ध नहीं हैं। वीडियो Artifact में है।")
        except Exception as exc:
            send(f"❌ BG Career Xpress processing failed\n📄 PDF: {pdf.name}\n⚠️ Error: {str(exc)[:1200]}\nRun: {os.environ.get('GITHUB_SERVER_URL','https://github.com')}/{os.environ.get('GITHUB_REPOSITORY','bgsarkariresult/BGCareerXpress')}/actions/runs/{os.environ.get('GITHUB_RUN_ID','')}")
            raise
    send(f"🏁 BG Career Xpress: {len(pdfs)} PDF की automatic processing पूरी हुई।")

if __name__ == "__main__":
    main()
