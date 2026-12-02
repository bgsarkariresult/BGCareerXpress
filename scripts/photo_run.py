#!/usr/bin/env python3
"""GitHub Actions: बदले हुए सेट ढूँढो -> प्रश्न निकालो -> उत्तर पूरे हों तो वीडियो बनाओ।

Usage: python scripts/photo_run.py [set ...]
बिना नाम के: पिछली push में बदले pages/<set>/ और sets/<set>/questions.csv
"""
import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, sh  # noqa: E402
from notify import send  # noqa: E402
from photo_extract import IMAGE_EXT, extract_set  # noqa: E402
from photo_video import problems, render  # noqa: E402


def has_input(d):
    return d.is_dir() and any(f.suffix.lower() in IMAGE_EXT | {".pdf"} for f in d.iterdir())


def changed_sets():
    before, after = os.environ.get("BEFORE", ""), os.environ.get("AFTER", "HEAD")
    if before and set(before) != {"0"}:
        names = sh(["git", "-c", "core.quotepath=false", "diff", "--name-only", before, after, "--",
                    "pages", "sets"], cwd=ROOT).splitlines()
    else:
        names = sh(["git", "-c", "core.quotepath=false", "ls-files", "pages"], cwd=ROOT).splitlines()
    found = set()
    for n in names:
        p = Path(n)
        if len(p.parts) == 3 and (p.parts[0] == "pages" or p.name == "questions.csv"):
            found.add(p.parts[1])
    return sorted(found)


def gather_loose_photos():
    """pages/ में सीधे डाली गई फ़ोटो को pages/set-<run>/ में रखो"""
    pages = ROOT / "pages"
    loose = [f for f in pages.glob("*") if f.is_file() and f.suffix.lower() in IMAGE_EXT | {".pdf"}]
    if not loose:
        return None
    name = f"set-{os.environ.get('GITHUB_RUN_NUMBER', '1')}"
    (pages / name).mkdir(exist_ok=True)
    for f in loose:
        f.rename(pages / name / f.name)
    return name


def summary(text):
    print(text, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text.replace("\n", "  \n") + "\n\n")
    send(text[:4000])


def csv_link(name):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    return f"https://github.com/{repo}/edit/main/sets/{name}/questions.csv" if repo else f"sets/{name}/questions.csv"


def process(name):
    if has_input(ROOT / "pages" / name):
        rows = extract_set(name)
    else:
        from photo_extract import read_csv
        rows = read_csv(ROOT / "sets" / name / "questions.csv")
    if not rows:
        raise RuntimeError("फ़ोटो से कोई प्रश्न नहीं निकला। सीधी, साफ़ और पूरे पेज की फ़ोटो डालें।")
    state = ROOT / "sets" / name / "state.json"
    missing = json.loads(state.read_text(encoding="utf-8")).get("missing", []) if state.exists() else []
    note = (f"📄 सेट {name}: {len(rows)} प्रश्न, जिनमें {sum(r['type'] == 'photo' for r in rows)} "
            "पेज की तस्वीर के रूप में।")
    if missing:
        note += f"\n⚠️ ये प्रश्न क्रमांक नहीं मिले: {', '.join(map(str, missing[:40]))}"
    bad = problems(rows)
    if bad:
        summary(note + f"\n✍️ वीडियो रुका है, {len(bad)} कमी पूरी करें:\n" + "\n".join(bad[:30])
                + f"\nयहाँ सुधारें और Commit करें: {csv_link(name)}")
        return
    video = render(name)
    url = ""
    if os.environ.get("GITHUB_RUN_ID"):
        url = (f"\nडाउनलोड: https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/"
               f"{os.environ['GITHUB_RUN_ID']} (Artifacts)")
    summary(note + f"\n🎬 वीडियो तैयार: {video.name}{url}\nजाँच/सुधार: {csv_link(name)}")


def main():
    loose = gather_loose_photos()
    names = sys.argv[1:] or changed_sets()
    if loose and loose not in names:
        names.append(loose)
    names = [n for n in names if has_input(ROOT / "pages" / n) or (ROOT / "sets" / n / "questions.csv").is_file()]
    if not names:
        print("कोई नया सेट नहीं मिला।")
        return
    failed = False
    for name in names:
        try:
            process(name)
        except Exception as e:
            traceback.print_exc()
            summary(f"❌ सेट {name} में गड़बड़: {str(e)[:800]}")
            failed = True
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
