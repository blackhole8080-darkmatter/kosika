"""A record literal names its record when only one record has those fields."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kosika.checker import CheckError, check
from kosika.parser import parse
from kosika.testing import check_tests

POINT = """
record Point { x: Number  y: Number }
"""

TWO_ALIKE = """
record Point { x: Number  y: Number }
record Spot { x: Number  y: Number }
"""

INVOICE = """
record Invoice { text: Text  title: Text }
"""

TWO_NEAR = """
record Invoice { text: Text  title: Text }
record Statement { text: Text  title: Text }
"""

ONE_FIELD_OFF = (
    "the closest record, 'Invoice', has no field 'titel'. Did you mean 'title'?"
)


def checked(source: str) -> str:
    """The refusal a program meets, or "" when it checks."""

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "program.kos"
        path.write_text(source, encoding="utf-8")
        program = parse(path.read_text(encoding="utf-8"))
        try:
            check(program)
            # A test body is checked like a function of its own, which is
            # where an unannotated literal in a test is typed.
            check_tests(program)
        except CheckError as fault:
            return str(fault)
    return ""


class LiteralInferenceTests(unittest.TestCase):
    def test_a_literal_with_one_matching_record_needs_no_annotation(self) -> None:
        source = POINT + """
test "an inferred point" {
  start = {x: 0, y: 2}
  expect start.y == 2
}
"""
        self.assertEqual(checked(source), "")

    def test_the_fields_are_still_checked_against_that_record(self) -> None:
        source = POINT + """
test "a wrong field" {
  start = {x: "no", y: 2}
  expect start.x == "no"
}
"""
        self.assertIn("record field 'x' expects 'Number', got 'Text'", checked(source))

    def test_two_records_alike_are_ambiguous_and_refused(self) -> None:
        source = TWO_ALIKE + """
test "which one" {
  start = {x: 0, y: 2}
  expect start.y == 2
}
"""
        self.assertIn("cannot infer the type of a record literal", checked(source))

    def test_fields_no_record_has_are_refused(self) -> None:
        source = POINT + """
test "no such fields" {
  start = {x: 0, z: 2}
  expect start.x == 0
}
"""
        self.assertIn("cannot infer the type of a record literal", checked(source))

    def test_a_literal_one_name_off_names_the_record_and_the_field(self) -> None:
        source = INVOICE + """
test "a misspelled field" {
  made = {text: "hi", titel: "there"}
  expect made.text == "hi"
}
"""
        self.assertIn(ONE_FIELD_OFF, checked(source))

    def test_a_literal_with_every_field_and_a_misspelled_one_names_it(self) -> None:
        source = INVOICE + """
test "an extra field, misspelled" {
  made = {text: "hi", title: "there", titel: "you"}
  expect made.text == "hi"
}
"""
        self.assertIn(ONE_FIELD_OFF, checked(source))

    def test_two_records_one_name_off_name_nothing(self) -> None:
        source = TWO_NEAR + """
test "either could be meant" {
  made = {text: "hi", titel: "there"}
  expect made.text == "hi"
}
"""
        message = checked(source)
        self.assertIn("annotate the binding with a record type", message)
        self.assertNotIn("the closest record", message)

    def test_an_array_of_literals_infers_the_record_it_holds(self) -> None:
        source = POINT + """
test "two points" {
  path = [{x: 0, y: 0}, {x: 1, y: 1}]
  expect path.length() == 2
  expect path[1].x == 1
}
"""
        self.assertEqual(checked(source), "")

    def test_a_field_inside_a_nested_literal_is_checked(self) -> None:
        source = """
record Card { rank: Text  suit: Text }
record Hand { cards: Card[]  owner: Text }

test "a nested wrong field" {
  hand = {owner: "Ada", cards: [{rank: 1, suit: "spades"}]}
  expect hand.cards.length() == 1
}
"""
        self.assertIn("record field 'rank' expects 'Text', got 'Number'", checked(source))


if __name__ == "__main__":
    unittest.main()
