import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import thumbnail  # noqa: E402


class T(unittest.TestCase):
    def test_title(self):
        self.assertEqual(thumbnail.split_title("Railway Science Hindi - भाग 2"), ("विज्ञान", 2))
        self.assertEqual(thumbnail.split_title("GK"), ("GK", 1))

    def test_long_name(self):
        self.assertEqual(thumbnail.split_title("8 Railway current affairs Jeet Rana - भाग 5"), ("करंट अफेयर्स", 5))

    def test_one_design_per_book(self):
        wide = [True, False, True]
        picks = {thumbnail.pick(thumbnail.book_name(f"Railway Science Hindi - भाग {n}"), wide) for n in range(1, 9)}
        self.assertEqual(len(picks), 1)
        designs = {thumbnail.pick(f"book {n}", wide)[0] for n in range(40)}
        self.assertEqual(designs, {1, 2, 3, 4})
        self.assertEqual(thumbnail.pick("x", [], 2), (4, None))

if __name__ == "__main__":
    unittest.main()
