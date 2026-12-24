"""Groq एक अनुरोध में 3 से ज़्यादा तस्वीर नहीं लेता: page पूरे रखकर टुकड़ों में भेजना।"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import pdf_to_queue as p  # noqa: E402


def img(page, n):
    return {"image": f"{page}-{n}", "page": page}


def run(parts, monkeypatch):
    sent = []

    def fake(label, url, key, models, parts):
        sent.append([x.get("image", "T") for x in parts])
        return [len(sent)]

    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(p, "groq_models", lambda *a: ["m"])
    monkeypatch.setattr(p, "chat_json", fake)
    return p.backup_json(parts, vision=True), sent


def test_pages_stay_whole_and_replies_are_joined(monkeypatch):
    parts = [{"text": "x"}, img(1, 0), img(1, 1), img(2, 0), img(2, 1), img(3, 0)]
    items, sent = run(parts, monkeypatch)
    assert sent == [["T", "1-0", "1-1"], ["T", "2-0", "2-1", "3-0"]]
    assert items == [1, 2]


def test_three_images_go_in_one_request(monkeypatch):
    _, sent = run([{"text": "x"}, img(1, 0), img(2, 0), img(3, 0)], monkeypatch)
    assert sent == [["T", "1-0", "2-0", "3-0"]]


def test_text_only_is_one_request(monkeypatch):
    _, sent = run([{"text": "a"}, {"text": "b"}], monkeypatch)
    assert sent == [["T", "T"]]
