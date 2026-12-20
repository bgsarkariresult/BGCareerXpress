import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import upload  # noqa: E402
import youtube_meta  # noqa: E402

CFG = {"thumb_exam": "RRB NTPC", "tags": ["GK", "Quiz"], "hashtags": ["#GK"]}


class T(unittest.TestCase):
    def test_title_a(self):
        m = youtube_meta.build(CFG, "Railway Science Hindi - भाग 3", 8, False)
        self.assertEqual(m["title"], "RRB NTPC विज्ञान के महत्वपूर्ण प्रश्न | Railway Science GK in Hindi | भाग 3")
        self.assertEqual(m["playlist"], "Railway Science Hindi | RRB NTPC प्रश्न")
        self.assertIn("#Science", m["hashtags"])

    def test_limits_and_no_part(self):
        m = youtube_meta.build(CFG, "बहुत लंबा नाम " * 20, 8, True)
        self.assertLessEqual(len(m["title"]), 100)
        self.assertEqual(m["playlist"], "")
        self.assertLessEqual(sum(len(t) + 3 for t in m["tags"]), 500)

    def test_playlist_reused(self):
        yt = MagicMock()
        yt.playlists().list().execute.return_value = {"items": [{"id": "P1", "snippet": {"title": "x"}}]}
        self.assertEqual(upload.find_or_create_playlist(yt, "x", "unlisted"), "P1")
        yt.playlists().insert.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class CustomTitleTest(unittest.TestCase):
    def test_custom_title_kept(self):
        t = "RRB General Knowledge Hindi | Railway Foundation Course | part 3"
        self.assertEqual(youtube_meta.build(CFG, t, 10, True)["title"], t)
