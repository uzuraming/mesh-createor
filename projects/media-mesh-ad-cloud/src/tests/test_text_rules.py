import unittest

from mmcloud.domain import text_rules


class TextRulesTest(unittest.TestCase):
    def test_counts_full_and_half_width_as_one(self):
        self.assertEqual(text_rules.length("ABC全角"), 5)

    def test_normalizes_decomposed_dakuten(self):
        self.assertEqual(text_rules.length("ガ"), 1)  # ガ（分解形）

    def test_limits(self):
        self.assertEqual(text_rules.check_lines("六文字の行だ", "七文字ある二行", "札幌"), {})
        errors = text_rules.check_lines("七文字の一行目", "八文字ある二行目", "")
        self.assertEqual(set(errors), {"line1", "line2", "band"})

    def test_line2_optional(self):
        self.assertEqual(text_rules.check_lines("祝", "", "札幌"), {})

    def test_color(self):
        self.assertTrue(text_rules.check_color("#a0B1c2"))
        self.assertFalse(text_rules.check_color("red"))


if __name__ == "__main__":
    unittest.main()
