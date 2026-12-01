"""A private field is read and written only by its record's own functions."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kosika.checker import CheckError, check
from kosika.parser import parse

ACCOUNT = """
record Account {
  owner: Text
  private balance: Number
  fn balance_of(self) -> Number { return self.balance }
  fn deposit(self, amount: Number) -> Account {
    return {owner: self.owner, balance: self.balance + amount}
  }
}
"""


def checked(source: str) -> str:
    """The refusal a program meets, or "" when it checks."""

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "program.kos"
        path.write_text(source, encoding="utf-8")
        try:
            check(parse(path.read_text(encoding="utf-8")))
        except CheckError as fault:
            return str(fault)
    return ""


class PrivateFieldTests(unittest.TestCase):
    def test_a_field_is_private_only_when_it_says_so(self) -> None:
        program = parse(ACCOUNT)
        fields = {field.name: field.private for field in program.records[0].fields}
        self.assertEqual(fields, {"owner": False, "balance": True})

    def test_the_record_s_own_functions_read_it(self) -> None:
        self.assertEqual(checked(ACCOUNT), "")

    def test_reading_it_from_outside_is_refused(self) -> None:
        refused = checked(ACCOUNT + "\nfn peek(a: Account) -> Number { return a.balance }\n")
        self.assertIn("Field 'balance' of 'Account' is private", refused)
        self.assertIn("only the functions of 'Account' may read or write it", refused)
        self.assertIn("`self.balance`", refused)

    def test_reading_another_record_s_public_field_of_the_same_name_is_allowed(
        self,
    ) -> None:
        # Only the record that keeps the field private hides it.
        source = ACCOUNT + """
record Tally { balance: Number }

fn peek(tally: Tally) -> Number { return tally.balance }
"""
        self.assertEqual(checked(source), "")

    def test_making_a_record_still_names_every_field(self) -> None:
        # Private hides reading, not the shape: the record is made as before.
        source = ACCOUNT + """
fn open(owner: Text) -> Account { return {owner: owner, balance: 0} }
"""
        self.assertEqual(checked(source), "")


if __name__ == "__main__":
    unittest.main()
