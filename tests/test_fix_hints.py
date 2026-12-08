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


USES_MAX = DOUBLE_PLUS.replace('"HEY " + + x.text', 'max(1, 2)').replace("Line {", "Line {").replace("-> Line", "-> Line")


TEST_WITHOUT_BINDING = """record Score { points: Number }
record Verdict { text: Text }
fn grade(s: Score) -> Verdict {
  let m = if s.points >= 50 { "pass" } else { "fail" }
  return {text: m}
}
workflow judge(s: Score) -> Verdict {
  r = grade(s)
}
test "judge correctly" {
  expect r.text == "pass"
}
"""


THREE_WAY = """record Limits { value: Number low: Number high: Number }
record Clamped { n: Number }
fn clamp(c: Limits) -> Clamped {
  let m = if c.value < c.low { c.low } else if c.value > c.high { c.high } else { c.value }
  return {n: m}
}
workflow clamp_it(c: Limits) -> Clamped {
  r = clamp(c)
}
test "high" {
  r = clamp_it({value: 50, low: 0, high: 10})
  expect r.n == 10
}
"""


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

    def test_max_is_told_to_use_an_if_in_a_value(self) -> None:
        said = kosika(USES_MAX, "check")
        self.assertIn("unknown names", said)
        self.assertIn("Kosika has no max or min", said)

    def test_then_hint_shows_the_three_way_value_and_it_really_runs(self) -> None:
        said = kosika(THEN, "check")
        self.assertIn("else if x > hi { hi } else { x }", said)
        self.assertIn("1 passed", kosika(THREE_WAY, "test"))

    def test_a_test_that_uses_an_unbound_name_is_told_to_bind_the_result(self) -> None:
        said = kosika(TEST_WITHOUT_BINDING, "check")
        self.assertIn("unknown variable 'r'", said)
        self.assertIn("bind its result", said)
        self.assertIn("one test for each input", said)

    def test_a_fn_that_returns_only_inside_an_if_is_told_how_to_end(self) -> None:
        said = kosika(NO_FINAL_RETURN, "check")
        self.assertIn("Expected 'return'", said)
        self.assertIn("A fn must end with a `return` line", said)

    def test_the_suggested_form_really_checks(self) -> None:
        self.assertIn("OK", kosika(FIXED_RETURN, "check"))


GH_ASSIGN = """record N { n: Number }
fn f(x: N) -> N {
  total = 0
  return {n: total}
}
"""
GH_OPTIONAL = """record L { xs: Number[] }
record N { n: Number }
fn f(x: L) -> N {
  let b = x.xs.first()
  return {n: b}
}
"""
GH_OPTIONAL_FIXED = """record L { xs: Number[] }
record N { n: Number }
fn f(x: L) -> N {
  let b = x.xs.first()
  return {n: b.or(default: 0)}
}
test "t" {
  r = f({xs: [4, 5]})
  expect r.n == 4
}
"""
GH_TOSTRING = """record N { n: Number }
fn f(x: N) -> Text {
  return x.n.toString()
}
"""
GH_LANGUAGE = "kotlin\nrecord N { n: Number }\n"
GH_COLON = """record N { n: Number }
fn f(x: N) -> N {
  total: Number = 0
  return {n: total}
}
"""
GH_NAMES = """record N { n: Number }
fn f(x: N) -> N {
  return {n: len(x) + abs(x.n) + sum(x)}
}
"""


class GeneralHintTests(unittest.TestCase):
    def test_assigning_to_an_undeclared_variable_says_to_declare_it_with_var(self) -> None:
        said = kosika(GH_ASSIGN, "check")
        self.assertIn("assigns to unknown variable 'total'", said)
        self.assertIn("var total = 0", said)

    def test_an_optional_number_is_told_to_use_or_and_it_really_runs(self) -> None:
        said = kosika(GH_OPTIONAL, "check")
        self.assertIn("A Number? may be empty", said)
        self.assertIn("x.or(default: 0)", said)
        self.assertIn("1 passed", kosika(GH_OPTIONAL_FIXED, "test"))

    def test_to_string_is_told_to_use_to_text(self) -> None:
        said = kosika(GH_TOSTRING, "check")
        self.assertIn("no method 'toString'", said)
        self.assertIn("x.to_text()", said)

    def test_another_language_is_told_to_answer_in_kosika_only(self) -> None:
        said = kosika(GH_LANGUAGE, "check")
        self.assertIn("Unexpected declaration 'kotlin'", said)
        self.assertIn("Reply in Kosika only", said)

    def test_a_typed_colon_statement_is_told_to_use_let_or_var(self) -> None:
        said = kosika(GH_COLON, "check")
        self.assertIn("Expected '='", said)
        self.assertIn("let total: Number = 0", said)

    def test_foreign_function_names_get_the_kosika_form(self) -> None:
        said = kosika(GH_NAMES, "check")
        self.assertIn("xs.length()", said)
        self.assertIn("x.abs()", said)
        self.assertIn("var s = 0", said)

    def test_the_max_hint_also_shows_the_method_form(self) -> None:
        said = kosika(USES_MAX, "check")
        self.assertIn("a.max(b)", said)
        self.assertIn("x.clamp(lo, hi)", said)


def _bad(body: str) -> str:
    return "record B { values: Number[] a: Number }\nrecord N { n: Number }\n" + body


SECOND_ROUND = {
    "comprehension": (_bad("fn f(x: B) -> N {\n  let m = [v for v in x.values]\n  return {n: 1}\n}\n"), "no list comprehension"),
    "named argument": (_bad("fn f(x: B) -> N {\n  let m = x.a.max(b = 3)\n  return {n: 1}\n}\n"), "not `name = value`"),
    "record comma": (_bad("fn f(x: B) -> N {\n  return {n: 1 x.a}\n}\n"), "Put a comma between"),
    "tuple": (_bad("fn f(x: B) -> N {\n  let t = (1, 2)\n  return {n: 1}\n}\n"), "no tuples"),
    "colon arrow": (_bad("fn f(x: B): N {\n  return {n: 1}\n}\n"), "after an arrow"),
    "field without colon": ("record S {\n  points Number\n}\n", "name: Type"),
    "semicolon": (_bad("fn f(x: B) -> N {\n  let s = 1;\n  return {n: 1}\n}\n"), "no semicolons"),
    "single quote": (_bad("fn f(x: B) -> N {\n  let s = 'hi'\n  return {n: 1}\n}\n"), "double quotes"),
    "hash comment": (_bad("fn f(x: B) -> N {\n  # note\n  return {n: 1}\n}\n"), "starts with //"),
    "bang": (_bad("fn f(x: B) -> N {\n  let s = !true\n  return {n: 1}\n}\n"), "`not x`"),
    "and and": (_bad("fn f(x: B) -> N {\n  let s = x.a > 1 && x.a < 3\n  return {n: 1}\n}\n"), "not &&"),
    "records header": ("records\nrecord N { n: Number }\n", "singular"),
}


class SecondRoundHintTests(unittest.TestCase):
    def test_each_habit_is_told_the_kosika_way(self) -> None:
        for name, (source, said_part) in SECOND_ROUND.items():
            with self.subTest(name):
                self.assertIn(said_part, kosika(source, "check"))

    def test_the_min_chain_the_tuple_hint_shows_really_runs(self) -> None:
        chain = (
            "record T { a: Number b: Number c: Number }\nrecord N { n: Number }\n"
            "fn f(x: T) -> N {\n  return {n: x.a.min(x.b).min(x.c)}\n}\n"
            'test "t" {\n  r = f({a: 5, b: 2, c: 9})\n  expect r.n == 2\n}\n'
        )
        self.assertIn("1 passed", kosika(chain, "test"))


class TestBudgetTests(unittest.TestCase):
    def test_a_test_may_make_more_than_ten_thousand_function_calls(self) -> None:
        source = (
            "record N { n: Number }\n"
            "fn count(n: Number) -> Number {\n  var s = 0\n  for i in 0.until(n) { s = s + step(i) }\n  return s\n}\n"
            "fn step(i: Number) -> Number { return 1 }\n"
            'test "many calls" {\n  expect count(20000) == 20000\n}\n'
        )
        self.assertIn("1 passed", kosika(source, "test"))
