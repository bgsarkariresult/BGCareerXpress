import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import book_series  # noqa: E402
import upload_buffer  # noqa: E402
from common import ROOT, load_config, load_json, save_json  # noqa: E402
from parse_quiz import parse  # noqa: E402
import thumbnail  # noqa: E402


class T(unittest.TestCase):
    def test_extract(self):
        text = "खंड 1 योजनाएँ\n1. वाहन ों पर कौन-सी\nयोजना?\n(a) क (b) ख\n(c) ग\n(d) घ\n✔ उत्तर: (b) ख\nतथ्य: कारण।\n"
        qs = book_series.extract(text)
        self.assertEqual((qs[0]["q"], qs[0]["ans"], qs[0]["exp"]), ("वाहनों पर कौन-सी योजना?", 1, "कारण।"))
        title, back, _ = parse(book_series.to_txt("X | Part 3", qs))
        self.assertEqual((title, back[0]["opts"], back[0]["ans"]), ("X | Part 3", ["क", "ख", "ग", "घ"], 1))

    def test_thumbnail_number(self):
        s = thumbnail.thumb_html(load_config(), "RRB NTPC 2026 | Current Affairs Marathon | Part 7", 50)
        self.assertIn(">7</span>", s)

    def test_buffer_no_youtube(self):
        posted = []

        def gql(q, v=None):
            if "account" in q:
                return {"account": {"organizations": [{"id": "o"}]}}
            if "channels" in q:
                return {"channels": [{"id": s, "name": "n", "service": s} for s in ("youtube", "instagram", "facebook")]}
            posted.append(v["input"]["channelId"])
            return {"createPost": {"post": {"id": "p"}}}

        with tempfile.TemporaryDirectory() as d, mock.patch.object(upload_buffer, "gql", gql), \
                mock.patch.object(upload_buffer, "upload", lambda *a: "asset"), \
                mock.patch.object(upload_buffer.yt_schedule, "mark_used"), mock.patch.object(upload_buffer.notify, "send"), \
                mock.patch.dict(os.environ, {"YT_SCHEDULE_TIMES": "12:00"}):
            save_json(Path(d) / "meta.json", {"title": "t #Shorts", "description": "d", "file": "x"})
            upload_buffer.run(d)
            self.assertEqual(posted, ["instagram", "facebook"])
            self.assertTrue(load_json(Path(d) / "uploaded.json")["video_id"])


if __name__ == "__main__":
    unittest.main()
