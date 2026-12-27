"""Unit tests for fail-closed session ID validation."""

from __future__ import annotations

import unittest

from bloodclaw.core.turn import validate_session_id


class SessionIdTests(unittest.TestCase):
    def test_valid_id_is_trimmed(self) -> None:
        self.assertEqual(validate_session_id("  session-1  "), "session-1")

    def test_maximum_length_is_accepted(self) -> None:
        value = "x" * 128
        self.assertEqual(validate_session_id(value), value)

    def test_empty_and_blank_ids_are_rejected(self) -> None:
        for value in ("", " ", "   "):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "invalid_session_id"):
                    validate_session_id(value)

    def test_too_long_id_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid_session_id"):
            validate_session_id("x" * 129)

    def test_control_characters_are_rejected(self) -> None:
        for value in ("bad\nid", "bad\x00id", "\tleading", "trailing\x1f"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "invalid_session_id"):
                    validate_session_id(value)

    def test_non_string_id_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid_session_id"):
            validate_session_id(None)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
