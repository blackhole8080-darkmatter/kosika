"""A set holds each value once, in one order, and says so cheaply."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kosika.builtin_methods import call, resolve_for_value
from kosika.checker import CheckError, check
from kosika.parser import parse
from kosika.runtime import run as run_workflow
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


def passing(body: str, extra: str = "") -> str:
    return f"""
{extra}
test "sets" {{
{body}
}}
"""


class SetTests(unittest.TestCase):
    def test_a_set_holds_each_value_once_in_one_order(self) -> None:
        source = passing(
            '  expect #{3, 1, 2, 1}.items() == [1, 2, 3]\n'
            '  expect #{"b", "a", "b"}.items() == ["a", "b"]\n'
            "  expect #{true, false, true}.items() == [false, true]"
        )
        self.assertEqual(checked(source), "")
        self.assertEqual(run(source), "PASS  sets\n1 passed, 0 failed")

    def test_has_add_remove_union_and_intersect(self) -> None:
        source = passing(
            '  expect #{"a"}.has("a")\n'
            '  expect not #{"a"}.has("b")\n'
            '  expect #{"a"}.add("b").items() == ["a", "b"]\n'
            '  expect #{"a", "b"}.remove("a").items() == ["b"]\n'
            '  expect #{"a"}.add("a").length() == 1\n'
            '  expect #{"a", "b"}.union(#{"b", "c"}).items() == ["a", "b", "c"]\n'
            '  expect #{"a", "b"}.intersect(#{"b", "c"}).items() == ["b"]'
        )
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_a_set_can_be_a_record_field_and_a_result(self) -> None:
        source = passing(
            '  expect #{"a"}.length() == 1\n'
            '  expect tag("x", ["b", "a", "b"]).tags.items() == ["a", "b"]\n'
            '  expect tag("x", []).tags.length() == 0\n'
            '  expect all_tags("new").has("new")',
            extra="""
record Tagged {
  name: Text
  tags: Text#
}

fn tag(name: Text, tags: Text[]) -> Tagged {
  var kept: Text# = #{}
  for tag in tags { kept = kept.add(tag) }
  return {name: name, tags: kept}
}

fn all_tags(name: Text) -> Text# ensures result.has(name) {
  return #{name}
}
""",
        )
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_membership_is_right_for_a_set_that_arrived_out_of_order(self) -> None:
        # A set from a workflow input is only checked as an array, so its
        # elements are in whatever order the input gave.
        source = """
record Request {
  tags: Text#
}

record Answer {
  has_alpha: Bool
  has_gamma: Bool
  has_omega: Bool
}

fn report(tags: Text#) -> Answer {
  return {
    has_alpha: tags.has("alpha")
    has_gamma: tags.has("gamma")
    has_omega: tags.has("omega")
  }
}

workflow main(request: Request) -> Answer {
  answer = report(request.tags)
}
"""
        program = parse(source)
        check(program)
        result = run_workflow(
            program,
            "main",
            None,
            inputs={"request": {"tags": ["gamma", "alpha", "beta", "alpha"]}},
        )
        self.assertEqual(
            result,
            {"has_alpha": True, "has_gamma": True, "has_omega": False},
        )

    def test_membership_ignores_the_order_at_the_method_level(self) -> None:
        arrived = ["gamma", "alpha", "beta", "alpha"]
        has = resolve_for_value(arrived, "has")
        self.assertTrue(call(has, arrived, {"item": "alpha"}))
        self.assertTrue(call(has, arrived, {"item": "gamma"}))
        self.assertFalse(call(has, arrived, {"item": "omega"}))

    def test_a_set_of_numbers_orders_by_value_not_by_text(self) -> None:
        source = passing("  expect #{10, 2, 1}.items() == [1, 2, 10]")
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_a_set_of_records_is_refused(self) -> None:
        source = """
record Point {
  x: Number
}

fn points(p: Point) -> Point# {
  return #{p}
}
"""
        self.assertEqual(
            checked(source),
            "A set holds Text, Number, or Bool values, not 'Point'",
        )

    def test_items_of_different_types_are_refused(self) -> None:
        source = 'fn mixed() -> Text# { return #{"a", 1} }'
        self.assertIn(
            "Step 'function mixed' set item expects 'Text', got 'Number'",
            checked(source),
        )

    def test_an_empty_set_needs_a_type_from_around_it(self) -> None:
        source = passing("  expect #{}.length() == 0")
        self.assertIn(
            "Step 'test sets' cannot infer the type of a set literal",
            checked(source),
        )

    def test_a_set_is_not_compared_with_an_array(self) -> None:
        source = """
fn one() -> Text# { return #{"a"} }
fn items() -> Text[] { return ["a"] }

test "sets" {
  expect one() == items()
}
"""
        self.assertIn(
            "operator '==' requires matching types, got 'Text#' and 'Text[]'",
            checked(source),
        )


if __name__ == "__main__":
    unittest.main()
