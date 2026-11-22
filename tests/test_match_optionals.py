"""A `T?` is matched with `case null` as one of its values."""

from __future__ import annotations

import unittest

from kosika.checker import CheckError, check
from kosika.parser import parse
from kosika.testing import check_tests, run_tests, to_text


def checked(source: str) -> str:
    """The refusal a program meets, or "" when it checks."""

    program = parse(source)
    try:
        check(program)
        check_tests(program)
    except CheckError as fault:
        return str(fault)
    return ""


def run(source: str) -> str:
    return to_text(run_tests(parse(source)))


class MatchOptionalTests(unittest.TestCase):
    def test_an_optional_text_is_matched_with_null_and_a_wildcard(self) -> None:
        source = """
fn describe(name: Text?) -> Text {
  return match name {
    case null { "nobody" }
    case _ { "somebody" }
  }
}

test "optional text" {
  expect describe(null) == "nobody"
  expect describe("ada") == "somebody"
}
"""
        self.assertEqual(checked(source), "")
        self.assertEqual(run(source), "PASS  optional text\n1 passed, 0 failed")

    def test_an_optional_bool_needs_null_and_both_values(self) -> None:
        source = """
fn flag(value: Bool?) -> Text {
  return match value {
    case null { "absent" }
    case true { "yes" }
    case false { "no" }
  }
}

test "optional bool" {
  expect flag(null) == "absent"
  expect flag(true) == "yes"
  expect flag(false) == "no"
}
"""
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_forgetting_null_is_refused_by_name(self) -> None:
        source = """
fn flag(value: Bool?) -> Text {
  return match value {
    case true { "yes" }
    case false { "no" }
  }
}
"""
        self.assertEqual(
            checked(source), "Non-exhaustive match: add case null"
        )

    def test_an_optional_choice_must_name_null_too(self) -> None:
        source = """
choice Filing {
  filed(id: Text)
  pending
}

fn describe(filing: Filing?) -> Text {
  return match filing {
    case filed(id) { id }
    case pending { "waiting" }
  }
}
"""
        self.assertEqual(
            checked(source), "Non-exhaustive match: add case null"
        )

    def test_an_optional_text_still_needs_a_wildcard_for_the_rest(self) -> None:
        source = """
fn describe(name: Text?) -> Text {
  return match name {
    case null { "nobody" }
  }
}
"""
        self.assertEqual(
            checked(source), "Non-exhaustive match: add a final case _"
        )

    def test_null_on_a_value_that_is_not_optional_is_refused(self) -> None:
        source = """
fn describe(name: Text) -> Text {
  return match name {
    case null { "nobody" }
    case _ { "somebody" }
  }
}
"""
        self.assertEqual(
            checked(source), "Match pattern type differs from subject"
        )

    def test_an_arm_after_a_complete_optional_match_is_unreachable(self) -> None:
        source = """
fn flag(value: Bool?) -> Text {
  return match value {
    case null { "absent" }
    case true { "yes" }
    case false { "no" }
    case _ { "never" }
  }
}
"""
        self.assertEqual(checked(source), "Unreachable match arm")


if __name__ == "__main__":
    unittest.main()
