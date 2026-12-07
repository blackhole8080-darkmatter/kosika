"""Errors a small model keeps repeating now say what to do."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

THEN = """record Pair { a: Number b: Number }
record Big { n: Number }
fn larger(p: Pair) -> Big {
  if p.a > p.b then {
    return {n: p.a}
  }
  return {n: p.b}
}
"""

UNUSED_ANSWER = """record Num { n: Number }
fn twice(x: Num) -> Num {
  return {n: x.n * 2}
}
workflow double(x: Num) -> Num {
  r = twice(x)
}
model helper {
  input: Num
  output: Num
}
test "t" {
  answers helper: [{n: 1}]
  r = double({n: 2})
  expect r.n == 4
}
"""


DOUBLE_PLUS = """record Name { text: Text }
record Line { text: Text }
fn shout(x: Name) -> Line {
  return {text: "HEY " + + x.text}
}
"""


PLUS_PLUS = DOUBLE_PLUS.replace('"HEY " + + x.text', '"HEY " ++ x.text')


NO_FINAL_RETURN = """record Pair { a: Number b: Number }
record Big { n: Number }
fn larger(p: Pair) -> Big {
  if p.a > p.b {
    return {n: p.a}
  } else {
    return {n: p.b}
  }
}
"""

FIXED_RETURN = """record Pair { a: Number b: Number }
record Big { n: Number }
fn larger(p: Pair) -> Big {
  let m = if p.a > p.b { p.a } else { p.b }
  return {n: m}
}
"""


def kosika(source: str, *arguments: str) -> str:
    with tempfile.TemporaryDirectory() as scratch:
        (Path(scratch) / "main.kos").write_text(source, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, "-m", "kosika.cli", *arguments, "main.kos"],
            cwd=scratch,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"},
        )
        return done.stdout + done.stderr


class FixHintTests(unittest.TestCase):
    def test_if_then_is_told_to_use_braces(self) -> None:
        said = kosika(THEN, "check")
        self.assertIn("Expected '{'", said)
        self.assertIn("Kosika has no `then`", said)

    def test_an_answer_never_asked_for_says_to_delete_the_line(self) -> None:
        said = kosika(UNUSED_ANSWER, "test")
        self.assertIn("were never asked for", said)
        self.assertIn("delete that `answers` line", said)

    def test_a_plus_with_nothing_after_it_points_to_the_text_template(self) -> None:
        said = kosika(DOUBLE_PLUS, "check")
        self.assertIn("Expected expression", said)
        self.assertIn("A + needs a value on both sides", said)
        self.assertIn('f"HEY {x.text}!"', said)

    def test_a_double_plus_is_told_kosika_has_no_plus_plus(self) -> None:
        said = kosika(PLUS_PLUS, "check")
        self.assertIn("Kosika has no ++", said)
        self.assertIn('f"HEY {x.text}!"', said)

    def test_a_fn_that_returns_only_inside_an_if_is_told_how_to_end(self) -> None:
        said = kosika(NO_FINAL_RETURN, "check")
        self.assertIn("Expected 'return'", said)
        self.assertIn("A fn must end with a `return` line", said)

    def test_the_suggested_form_really_checks(self) -> None:
        self.assertIn("OK", kosika(FIXED_RETURN, "check"))
