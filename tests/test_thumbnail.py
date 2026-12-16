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

    def test_rotation(self):
        wide = [True, False, True]
        self.assertEqual([thumbnail.pick(n, wide)[0] for n in range(1, 6)], [1, 2, 3, 4, 1])
        self.assertEqual([thumbnail.pick(n, wide)[1] for n in (1, 2, 3, 5)], [0, 1, 2, 2])
        self.assertEqual(thumbnail.pick(2, []), (4, None))

if __name__ == "__main__":
    unittest.main()
