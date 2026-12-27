"""Run only in an isolated test worker or against the reviewed repository example."""

import unittest

from main import tools


class WordCountTests(unittest.TestCase):
    def test_examples(self) -> None:
        self.assertEqual(tools.call("count_words", {"text": "one two three"}), 3)
        self.assertEqual(tools.call("count_words", {"text": "  "}), 0)

    def test_invalid_input(self) -> None:
        with self.assertRaises(ValueError):
            tools.call("count_words", {"text": 1})
