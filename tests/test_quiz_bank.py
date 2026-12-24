import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import quiz_bank  # noqa: E402
from parse_quiz import parse  # noqa: E402


def test_marathon_text_round_trips_every_done_question():
    qs = [q for book in quiz_bank.collect().values() for q in book]
    _, back, _ = parse(quiz_bank.to_text("जाँच", qs))
    strip = lambda items: [(q["q"], q["opts"], q["ans"], q["exp"]) for q in items]
    assert strip(back) == strip(qs)


def test_repeated_questions_are_kept_and_marked(tmp_path):
    q = "1. भारत की राजधानी?\n(a) दिल्ली\n(b) मुंबई\n(c) पुणे\n(d) गोवा\nसही उत्तर: (a)\n"
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text("GK\n" + q, encoding="utf-8")
    got = quiz_bank.collect(done=tmp_path)["GK"]
    assert [x["imp"] for x in got] == [True, True]


def test_mix_takes_from_every_book():
    books = {"a": [{"n": i} for i in range(50)], "b": [{"n": 100 + i} for i in range(3)]}
    got = quiz_bank.mix(books, 10, "x")
    assert len(got) == 10 and sum(q["n"] >= 100 for q in got) == 3
