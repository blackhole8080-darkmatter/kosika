"""A function's `ensures` claim is checked on every call."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kosika.checker import CheckError, check
from kosika.parser import parse
from kosika.testing import check_tests, run_tests, to_text


def checked(source: str) -> str:
    """The refusal a program meets, or "" when it checks."""

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "program.kos"
        path.write_text(source, encoding="utf-8")
        program = parse(path.read_text(encoding="utf-8"))
        try:
            check(program)
            check_tests(program)
        except CheckError as fault:
            return str(fault)
    return ""


def run(source: str) -> str:
    return to_text(run_tests(parse(source)))


class EnsuresTests(unittest.TestCase):
    def test_a_held_postcondition_lets_the_call_through(self) -> None:
        source = """
fn absolute(x: Number) -> Number ensures result >= 0 {
  if x < 0 { return -x }
  return x
}

test "kept" {
  expect absolute(-4) == 4
}
"""
        self.assertEqual(checked(source), "")
        self.assertEqual(run(source), "PASS  kept\n1 passed, 0 failed")

    def test_a_broken_postcondition_fails_the_test_that_called_it(self) -> None:
        source = """
fn share(part: Number, whole: Number) -> Number ensures result <= 1 {
  return part / whole
}

test "broken" {
  expect share(3, 2) == 1.5
}
"""
        self.assertEqual(
            run(source),
            "FAIL  broken\n      line 7: ensures failed: result <= 1\n"
            "0 passed, 1 failed",
        )

    def test_an_early_return_is_held_to_the_same_promise(self) -> None:
        source = """
fn positive(x: Number) -> Number ensures result > 0 {
  if x > 0 { return x }
  return 0
}

test "an early return breaks it" {
  expect positive(-1) == 0
}
"""
        self.assertEqual(checked(source), "")
        self.assertIn("ensures failed: result > 0", run(source))

    def test_a_postcondition_may_name_a_local(self) -> None:
        source = """
fn total(xs: Number[]) -> Number ensures result == running {
  var running = 0
  for x in xs { running += x }
  return running
}

test "locals are visible" {
  expect total([2, 3]) == 5
}
"""
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_a_postcondition_that_is_not_a_bool_is_refused(self) -> None:
        source = """
fn half(x: Number) -> Number ensures result / 2 {
  return x / 2
}
"""
        self.assertEqual(
            checked(source),
            "Ensures of function 'half' must be a Bool, got 'Number'",
        )

    def test_result_cannot_also_be_a_parameter_when_a_promise_is_made(self) -> None:
        source = """
fn double(result: Number) -> Number ensures result > 0 {
  return result * 2
}
"""
        self.assertIn(
            "cannot name a parameter or local 'result' when it has an ensures "
            "postcondition",
            checked(source),
        )

    def test_a_parameter_called_result_is_fine_without_a_promise(self) -> None:
        source = """
fn double(result: Number) -> Number {
  return result * 2
}
"""
        self.assertEqual(checked(source), "")


if __name__ == "__main__":
    unittest.main()
