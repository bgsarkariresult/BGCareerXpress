"""apsdv.js की जाँच: PDF के APS-DV हिस्से बदलकर पन्नों का टेक्स्ट और छूटे अक्षर दिखाता है।"""
import sys, json, subprocess, collections, re, os
import fitz
pdf = sys.argv[1]
show = [int(x) for x in sys.argv[2].split(",")]
scan = int(sys.argv[3]) if len(sys.argv) > 3 else 60
doc = fitz.open(pdf)

def spans(pno):
    out = []
    page = doc[pno]
    for b in page.get_text("dict", sort=True)["blocks"]:
        for l in b.get("lines", []):
            line = []
            for s in l["spans"]:
                line.append((s["font"], s["text"]))
            out.append(line)
    return out

pages = sorted(set([p - 1 for p in show] + list(range(10, 10 + scan))))
data = {p: spans(p) for p in pages}
flat = [t for p in data.values() for ln in p for (f, t) in ln if "APS" in f.upper()]
json.dump(flat, open("aps_in.json", "w"), ensure_ascii=False)
js = r"""
const {convertApsDv}=require('./scripts/apsdv.js');
const a=JSON.parse(require('fs').readFileSync('aps_in.json','utf8'));
require('fs').writeFileSync('aps_out.json',JSON.stringify(a.map(t=>convertApsDv(t,{forceApsDv:true}))));
"""
open("run_conv.js", "w").write(js)
subprocess.check_call(["node", "run_conv.js"])
conv = json.load(open("aps_out.json"))
mp = dict(zip(flat, conv))

left = collections.Counter()
ctx = {}
for t, c in zip(flat, conv):
    for i, ch in enumerate(c):
        o = ord(ch)
        ok = (0x900 <= o <= 0x97F) or ch in " \t.,;:?!()-–—/'\"‘’“”%&+=[]0123456789\u200c\u200d"
        if not ok:
            left[ch] += 1
            ctx.setdefault(ch, t[:60])
print("== छूटे/अजीब अक्षर (गिनती) ==")
for ch, n in left.most_common(40):
    print(repr(ch), hex(ord(ch)), n, "| उदाहरण:", ctx[ch])
print("APS spans:", len(flat), "कुल अजीब अक्षर:", sum(left.values()))

for p in show:
    print(f"\n======== पन्ना {p} ========")
    for ln in data[p - 1]:
        s = "".join(mp.get(t, t) if "APS" in f.upper() else t for f, t in ln)
        if s.strip():
            print(s)
