"""एक बार की जाँच: पुराने फ़ॉन्ट (APS-DV) का PDF-टेक्स्ट lipi से Unicode में कैसा बदलता है।"""
import subprocess
import sys

pdf, page = sys.argv[1], sys.argv[2]
raw = subprocess.run(["pdftotext", "-f", page, "-l", page, "-raw", pdf, "-"], capture_output=True, text=True).stdout
print("---- RAW (पुराना) ----")
print(raw[:500])
from lipi import HindiPreprocessor  # noqa: E402

hp = HindiPreprocessor()
try:
    print("पहचाना:", hp.detect_encoding(raw))
except Exception as e:  # noqa: BLE001
    print("detect ERR", type(e).__name__, e)
for ft in ("chanakya", "krutidev"):
    try:
        print(f"---- {ft} ----")
        print(hp.convert(raw, font_type=ft)[:900])
    except Exception as e:  # noqa: BLE001
        print(ft, "ERR", type(e).__name__, e)
try:
    from lipi.extractor import extract_unicode_text
    r = extract_unicode_text(pdf)
    print("---- extractor ----", {k: (str(v)[:700] if k == "full_text" else v) for k, v in r.items() if k != "pages"})
except Exception as e:  # noqa: BLE001
    print("extractor ERR", type(e).__name__, str(e)[:300])
