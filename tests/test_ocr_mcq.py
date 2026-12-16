import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from ocr_mcq import (clean_question, crop_letter, dedupe, hindi_only, read_block, set_answers,  # noqa: E402
                     split_blocks, stray_latin, to_text)
from parse_quiz import parse  # noqa: E402

SCIENCE = """L. आधार राशियों के मात्रकों को क्या कहा जाता है?
_RRB NTPC ८87-7, 24/06/2025 (Shift-03)
(a) मूल स्थिरांक
(०) व्युत्पन्न मूल मात्रक
(०) मौलिक या मूल मात्रक
(७) मानक मूल मात्रक

व्याख्या- वे मात्रक जो मौलिक राशियों को मापते हैं। Ans. (c)
2. आवृत्ति का मात्रक क्या है?
(a) जूल (b) न्यूटन
(c) हर्ट्ज (d) वाट
व्याख्या- हर्ट्ज आवृत्ति की इकाई है। Ans. (७)
"""


class T(unittest.TestCase):
    def blocks(self):
        return [read_block(*b) for b in split_blocks([(5, SCIENCE)])]

    def test_garbled_option_letters_read_by_order(self):
        q = self.blocks()[0]
        self.assertEqual(q["num"], 1)
        self.assertEqual(q["opts"][2], "मौलिक या मूल मात्रक")
        self.assertEqual(q["ans"], 2)
        self.assertEqual(q["doubt"], "")
        self.assertNotIn("RRB", q["q"])

    def test_garbled_answer_is_doubt_not_guess(self):
        q = self.blocks()[1]
        self.assertIsNone(q["ans"])
        self.assertTrue(q["doubt"])
        self.assertEqual(to_text(q), "")

    def test_answer_then_explanation(self):
        q = read_block(3, 1, "प्रश्न क्या?\n(a) क\n(b) ख\n(c) ग\n(d) घ\nAns. (b) : इसलिए ख।\n")
        self.assertEqual((q["ans"], q["opts"][3], q["exp"]), (1, "घ", "इसलिए ख।"))

    def test_explanation_with_markers_keeps_queue_file_valid(self):
        q = {"q": "प्रश्न?", "opts": ["क", "ख", "ग", "घ"], "ans": 0,
             "exp": "सूची 2. (a) एक (b) दो उत्तर: (d)"}
        got = parse(to_text(q))[1]
        self.assertEqual((len(got), got[0]["ans"], got[0]["opts"][3]), (1, 0, "घ"))

    def test_bilingual_keeps_hindi(self):
        self.assertEqual(hindi_only("Wearing surgical caps/ सर्जिकल कैप पहनना"), "सर्जिकल कैप पहनना")
        self.assertEqual(hindi_only("Which country built the first station?\nकिस देश ने बनाया?"), "किस देश ने बनाया?")

    def test_number_on_own_line(self):
        got = split_blocks([(1, "2.\n\nप्रश्न क्या?\n(a) क (b) ख (c) ग (d) घ\nAns. (a)\n")])
        self.assertEqual([b[0] for b in got], [2])

    def test_crop_letter_and_replace(self):
        self.assertEqual([crop_letter(t) for t in ("Cd)", "(bo) |", "Cc)", "fay")], ["d", "b", "c", "?"])
        self.assertEqual(set_answers("x Ans. Co)\ny Ans. (७)", ["c", "b"]), "x Ans. (c)\ny Ans. (b)")
        self.assertEqual(set_answers("x Ans. Co)", ["c", "b"]), "x Ans. Co)")

    def test_broken_formula_options_are_doubt(self):
        q = read_block(1, 1, "त्वरण का मात्रक?\n(a) ms (b) ms (c) ms? (d) ms?\nAns. (a)\n")
        self.assertTrue(q["doubt"])

    def test_answer_after_next_number_goes_to_previous(self):
        text = ("2.\nपहला प्रश्न यहाँ है?\n(a) क (b) ख (c) ग (d) घ\n3.\n\nAns. (b)\n\n"
                "दूसरा प्रश्न यहाँ है?\n(a) च (b) छ (c) ज (d) झ\nAns. (c)\n")
        got = [read_block(*b) for b in split_blocks([(1, text)])]
        self.assertEqual([(q["ans"], q["opts"][0], q["doubt"]) for q in got], [(1, "क", ""), (2, "च", "")])

    def test_shifted_options_are_doubt(self):
        q = read_block(3, 1, "Ans. (b)\n(a) विमा का मात्रक कौन-सा है?\n(b) जूल (c) एम्पीयर\n(d) किलोग्राम (d) मीटर\nAns. (b)\n")
        self.assertTrue(q["doubt"])

    def test_exam_tag_removed_from_question(self):
        self.assertEqual(clean_question("ऊर्जा का मात्रक क्या है? RRB NTPC CBT-1, 06/06/2025 (Shift-03)"),
                         "ऊर्जा का मात्रक क्या है?")

    def test_duplicates_from_ocr_and_ai_keep_ai(self):
        o = ["केल्विन", "न्यूटन", "जूल", "वाट"]
        ocr = {"q": "ऊर्जा का SI AH क्या है?", "opts": o, "ans": 2, "page": 5}
        ai = {"q": "ऊर्जा का SI मात्रक क्या है?", "opts": o, "ans": 2, "page": 5, "ai": True}
        self.assertEqual(dedupe([ocr, ai]), [ai])
        other = {**ai, "q": "कार्य का SI मात्रक क्या है?"}
        self.assertEqual(len(dedupe([ai, other])), 2)

    def test_broken_english_word_in_hindi_option(self):
        self.assertTrue(stray_latin("fer फ्रेम (stationary frames)"))
        self.assertFalse(stray_latin("स्थिर फ्रेम (stationary frames)"))

    def test_pipeline_imports_and_cleans_book_title(self):
        from pdf_to_queue import book_title
        self.assertEqual(book_title("8. Railway_Science_Hindi_Done"), "Railway Science Hindi")


if __name__ == "__main__":
    unittest.main()
