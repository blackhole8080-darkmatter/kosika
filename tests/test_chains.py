"""A chain is the workflow it names: each step runs the next on its result."""

from __future__ import annotations

import unittest

from kosika.ast import VariableExpr, WorkflowCall
from kosika.checker import CheckError, check
from kosika.parser import ParseError, parse
from kosika.testing import check_tests, run_tests, to_text

SETUP = """
record Seed { n: Number }
record Doubled { n: Number }
record Shown { n: Number text: Text }

fn doubling(seed: Seed) -> Doubled {
  return {n: seed.n * 2}
}

fn showing(doubled: Doubled) -> Shown {
  return {n: doubled.n, text: if doubled.n > 3 { "big" } else { "small" }}
}

fn widening(doubled: Doubled) -> Doubled {
  return {n: doubled.n + 1}
}

workflow double(seed: Seed) -> Doubled {
  out = doubling(seed)
}

workflow show(doubled: Doubled) -> Shown {
  out = showing(doubled)
}

workflow widen(doubled: Doubled) -> Doubled {
  out = widening(doubled)
}
"""


def refusal(source: str) -> str:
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


class ChainTests(unittest.TestCase):
    def test_a_chain_is_the_workflow_it_names(self) -> None:
        program = parse(SETUP + "\nchain grow(seed: Seed) -> Shown {\n  double\n  show\n}\n")
        grow = {item.name: item for item in program.workflows}["grow"]
        self.assertEqual(grow.output_type, "Shown")
        self.assertEqual(
            [(parameter.name, parameter.type_name) for parameter in grow.parameters],
            [("seed", "Seed")],
        )
        self.assertEqual([step.name for step in grow.steps], ["double", "show"])
        first, second = grow.steps
        # `kosika.sugar` names each unnamed argument from the callee's one
        # parameter, as it does for a workflow written by hand.
        self.assertEqual(
            first.call, WorkflowCall("double", (("seed", VariableExpr("seed")),))
        )
        self.assertEqual(
            second.call, WorkflowCall("show", (("doubled", VariableExpr("double")),))
        )
        # A step binds and returns the name of the workflow it runs.
        self.assertEqual(
            [(step.binding_name, step.return_name) for step in grow.steps],
            [("double", "double"), ("show", "show")],
        )
        self.assertEqual(refusal(SETUP + "\nchain grow(seed: Seed) -> Shown {\n  double\n  show\n}\n"), "")

    def test_a_chain_runs_each_step_on_the_one_before_it(self) -> None:
        source = SETUP + """
chain grow(seed: Seed) -> Shown {
  double -> show
}

test "grow" {
  r = grow({n: 2})
  expect r.n == 4
  expect r.text == "big"
}
"""
        self.assertEqual(refusal(source), "")
        self.assertEqual(run(source), "PASS  grow\n1 passed, 0 failed")

    def test_a_step_named_twice_runs_twice_under_its_own_name(self) -> None:
        source = SETUP + """
chain again(doubled: Doubled) -> Doubled {
  widen widen
}

test "again" {
  r = again({n: 3})
  expect r.n == 5
}
"""
        again = {
            item.name: item for item in parse(source).workflows
        }["again"]
        self.assertEqual([step.name for step in again.steps], ["widen", "widen2"])
        self.assertEqual(
            again.steps[1].call,
            WorkflowCall("widen", (("doubled", VariableExpr("widen")),)),
        )
        self.assertEqual(refusal(source), "")
        self.assertEqual(run(source), "PASS  again\n1 passed, 0 failed")

    def test_a_chain_can_require_approval_and_hold_a_budget(self) -> None:
        chain = parse(
            SETUP
            + "\nchain grow(seed: Seed) -> Shown {\n  require approval\n  budget 2 model calls, 5 seconds\n  double\n  show\n}\n"
        ).workflows[-1]
        self.assertTrue(chain.approval_required)
        self.assertEqual(
            chain.budget, (("model_calls", 2), ("seconds", 5))
        )
        self.assertEqual([step.name for step in chain.steps], ["double", "show"])

    def test_a_hand_off_that_does_not_fit_is_refused(self) -> None:
        message = refusal(
            SETUP + "\nchain twice(seed: Seed) -> Doubled {\n  double\n  double\n}\n"
        )
        self.assertEqual(
            message, "Step 'double2' argument 'seed' expects 'Seed', got 'Doubled'"
        )

    def test_a_chain_step_that_names_no_workflow_is_refused(self) -> None:
        message = refusal(SETUP + "\nchain grow(seed: Seed) -> Shown {\n  double\n  nowhere\n}\n")
        self.assertEqual(message, "Unknown workflow 'nowhere'")

    def test_a_chain_may_not_shadow_a_workflow(self) -> None:
        message = refusal(SETUP + "\nchain double(seed: Seed) -> Shown {\n  double\n  show\n}\n")
        self.assertIn("Duplicate workflow declaration", message)
        self.assertIn("'double'", message)

    def test_a_chain_with_no_steps_is_a_parse_error(self) -> None:
        with self.assertRaises(ParseError) as caught:
            parse("record Seed { n: Number }\n\nchain grow(seed: Seed) -> Seed {\n}\n")
        self.assertIn("has no steps", str(caught.exception))

    def test_a_chain_needs_one_named_input(self) -> None:
        with self.assertRaises(ParseError):
            parse("record Seed { n: Number }\n\nchain grow(seed: Seed, other: Seed) -> Seed {\n  double\n}\n")
