"""Nur im isolierten Testworker oder für das geprüfte Repository-Beispiel."""

import unittest

from main import tools


class WordCountTests(unittest.TestCase):
    def test_examples(self) -> None:
        self.assertEqual(tools.call("count_words", {"text": "eins zwei drei"}), 3)
        self.assertEqual(tools.call("count_words", {"text": "  "}), 0)

    def test_invalid_input(self) -> None:
        with self.assertRaises(ValueError):
            tools.call("count_words", {"text": 1})
