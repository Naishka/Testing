import unittest

from app.services.text_validation.spelling import LocalSpellingChecker


class LocalSpellingCheckerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = LocalSpellingChecker()

    def test_accepts_known_russian_words_and_inflected_forms(self):
        result = self.checker.check_spelling("Берёза и сосна растут в лесу. Сосна — хвойное дерево.")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["data"]["errors"], [])

    def test_flags_unrecognized_words_for_review(self):
        result = self.checker.check_spelling("Хвввойное дерево.")
        self.assertEqual(result["status"], "WARNING")
        self.assertEqual([item["word"] for item in result["data"]["errors"]], ["хвввойное"])

    def test_skips_empty_text(self):
        self.assertEqual(self.checker.check_spelling("  ")["status"], "SKIPPED")
