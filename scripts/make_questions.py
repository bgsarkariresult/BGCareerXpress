#!/usr/bin/env python3
"""बिना AI के गणना वाले नए प्रश्न बनाता है -> jobs/<name>.json, data/<name>/questions.json और questions.csv

Usage: python scripts/make_questions.py --topic electricity --count 20 --seed 1 --name auto_electricity
"""
import argparse
import csv
import random
from fractions import Fraction

from common import ROOT, save_json


def num(x):
    return str(x.numerator) if x.denominator == 1 else f"{float(x):.2f}".rstrip("0").rstrip(".")


# हर फ़ंक्शन लौटाता है: (प्रश्न, सही मान, ग़लत मान, इकाई, व्याख्या)
def ohm(r):
    i, res = r.randint(2, 12), r.randint(2, 25)
    v = i * res
    return (f"{res} ओम के प्रतिरोध पर {v} वोल्ट लगाने पर कितनी धारा बहेगी?", i, [v - res, i * 2, i + 3],
            "एम्पियर", f"धारा = वोल्टेज ÷ प्रतिरोध = {v} ÷ {res} = {i} एम्पियर")


def series(r):
    a, b, c = r.sample(range(2, 40), 3)
    s = a + b + c
    return (f"{a}, {b} और {c} ओम के प्रतिरोध श्रेणीक्रम में जुड़े हैं। कुल प्रतिरोध कितना होगा?", s, [s - a, s + b, a + b],
            "ओम", f"श्रेणीक्रम में प्रतिरोध जुड़ते हैं: {a} + {b} + {c} = {s} ओम")


def parallel(r):
    a, b = r.choice([(3, 6), (4, 12), (6, 12), (10, 15), (12, 24), (20, 30), (5, 20), (8, 24), (15, 30), (40, 10)])
    k = r.randint(1, 4)
    a, b = a * k, b * k
    p = Fraction(a * b, a + b)
    return (f"{a} ओम और {b} ओम के प्रतिरोध समांतर क्रम में जुड़े हैं। तुल्य प्रतिरोध कितना होगा?", p, [a + b, abs(a - b), p * 2],
            "ओम", f"तुल्य प्रतिरोध = ({a} × {b}) ÷ ({a} + {b}) = {num(p)} ओम")


def power(r):
    v, i = r.choice([12, 24, 110, 220, 230]), r.randint(2, 15)
    return (f"{v} वोल्ट पर {i} एम्पियर धारा लेने वाले हीटर की शक्ति कितनी होगी?", v * i, [v + i, v * i * 2, v * (i + 1)],
            "वाट", f"शक्ति = वोल्टेज × धारा = {v} × {i} = {v * i} वाट")


def energy(r):
    w, h, d = r.choice([100, 200, 500, 1000, 1500, 2000]), r.randint(2, 10), r.choice([10, 15, 20, 30])
    e = Fraction(w * h * d, 1000)
    return (f"{w} वाट का उपकरण रोज़ {h} घंटे चलता है। {d} दिन में कितनी यूनिट बिजली लगेगी?", e, [e * 10, Fraction(w * h, 1000), e + h],
            "यूनिट", f"यूनिट = वाट × घंटे × दिन ÷ 1000 = {num(e)}")


def percent(r):
    p, base = r.choice([5, 10, 15, 20, 25, 40, 60, 75]), r.randint(2, 90) * 20
    x = Fraction(p * base, 100)
    return (f"{base} का {p} प्रतिशत कितना होता है?", x, [x + p, x * 2, base - x],
            "", f"{base} × {p} ÷ 100 = {num(x)}")


def average(r):
    mid, d = r.randint(20, 200), r.randint(2, 9)
    vals = [mid - 2 * d, mid - d, mid, mid + d, mid + 2 * d]
    r.shuffle(vals)
    return (f"{', '.join(map(str, vals))} का औसत क्या होगा?", mid, [mid + d, mid - d, mid * 2],
            "", f"कुल योग {sum(vals)} ÷ 5 = {mid}")


def speed(r):
    s, t = r.randrange(30, 121, 5), r.randint(2, 9)
    return (f"एक गाड़ी {s * t} किलोमीटर की दूरी {t} घंटे में तय करती है। उसकी चाल क्या है?", s, [s + 10, s - 5, s + t],
            "किमी प्रति घंटा", f"चाल = दूरी ÷ समय = {s * t} ÷ {t} = {s}")


TOPICS = {"electricity": ("विद्युत के आंकिक प्रश्न", [ohm, series, parallel, power, energy]),
          "maths": ("गणित अभ्यास", [percent, average, speed])}


def generate(topic, count, seed):
    r = random.Random(seed)
    makers = TOPICS[topic][1]
    out, seen = [], set()
    for attempt in range(count * 50):
        if len(out) == count:
            break
        q, right, wrong, unit, exp = makers[attempt % len(makers)](r)
        if q in seen:
            continue
        values = [Fraction(right)]
        for w in [*wrong, *(Fraction(right) + k for k in range(1, 20))]:
            w = Fraction(w)
            if len(values) < 4 and w > 0 and num(w) not in map(num, values):
                values.append(w)
        r.shuffle(values)
        seen.add(q)
        n = len(out) + 1
        out.append(dict(n=n, source_n=n, q=q, opts=[f"{num(v)} {unit}".strip() for v in values],
                        ans=values.index(Fraction(right)), exp=exp, mode="text", conf=100.0, flags=[], img=""))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", choices=TOPICS, default="electricity")
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--name", default="auto_quiz")
    a = ap.parse_args()
    questions = generate(a.topic, max(1, a.count), a.seed)
    title = TOPICS[a.topic][0]
    save_json(ROOT / "jobs" / f"{a.name}.json", dict(name=a.name, title_prefix=title, topic=title, tags=["BG Career Xpress"]))
    out = ROOT / "data" / a.name
    save_json(out / "questions.json", questions)
    with open(out / "questions.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["क्रम", "प्रश्न", "A", "B", "C", "D", "उत्तर", "व्याख्या"])
        for q in questions:
            w.writerow([q["n"], q["q"], *q["opts"], "ABCD"[q["ans"]], q["exp"]])
    print(f"✅ {len(questions)} प्रश्न बने: data/{a.name}/questions.csv")


if __name__ == "__main__":
    main()
