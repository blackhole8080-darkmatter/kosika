"""G11: `ask agent(x) then EXPR until done, at most N`.

A round that is not done is followed by another, asked with what `then` makes
of the answer before it; the loop stops on the agent's own `done: true` or at
the last round. The checker refuses an agent whose answer cannot say done, a
`then` that gives something the agent does not take, and a round count outside
one to thirty-two.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from kosika.checker import CheckError, check
from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.parser import ParseError, parse
from kosika.runtime import run as run_workflow

SETUP = """
record Goal { text: Text }
record Question { text: Text }
record Round { done: Bool answer: Text }

model planner { input: Question output: Round }

agent worker {
  model: planner
  max_steps: 1
}

fn again(g: Goal, last: Round) -> Text {
  return g.text + " | saw " + last.answer
}

workflow look(g: Goal) -> Round {
  last = ask worker(g.text) then again(g, round) until done, at most 3
}
"""


def refusal(source: str) -> str:
    """The refusal a program meets, or "" when it checks."""

    try:
        check(parse(source))
    except (CheckError, ParseError) as fault:
        return str(fault)
    return ""


class AskLoopChecking(unittest.TestCase):
    def test_a_loop_over_a_done_answer_checks(self) -> None:
        self.assertEqual(refusal(SETUP), "")

    def test_the_call_records_what_the_loop_needs(self) -> None:
        program = parse(SETUP)
        workflow = next(item for item in program.workflows if item.name == "look")
        call = workflow.steps[0].call
        self.assertTrue(call.until_done)
        self.assertEqual(call.max_rounds, 3)
        self.assertIsNotNone(call.next_arguments)

    def test_an_answer_that_cannot_say_done_is_refused(self) -> None:
        said = refusal(SETUP.replace("record Round { done: Bool answer: Text }",
                                     "record Round { answer: Text }"))
        self.assertIn("done: Bool", said)

    def test_done_must_be_a_bool(self) -> None:
        said = refusal(
            SETUP.replace(
                "record Round { done: Bool answer: Text }",
                "record Round { done: Text answer: Text }",
            )
        )
        self.assertIn("done: Bool", said)

    def test_then_must_give_what_the_agent_takes(self) -> None:
        said = refusal(
            SETUP.replace(
                "fn again(g: Goal, last: Round) -> Text {",
                "fn again(g: Goal, last: Round) -> Goal {",
            ).replace(
                'return g.text + " | saw " + last.answer',
                "return g",
            )
        )
        self.assertIn("then gives 'Goal'", said)
        self.assertIn("takes 'Text'", said)

    def test_a_loop_without_then_is_refused(self) -> None:
        said = refusal(SETUP.replace("then again(g, round) ", ""))
        self.assertIn("has no then", said)

    def test_rounds_must_be_one_to_thirty_two(self) -> None:
        self.assertIn("1 to 32", refusal(SETUP.replace("at most 3", "at most 0")))
        self.assertIn("1 to 32", refusal(SETUP.replace("at most 3", "at most 40")))

    def test_round_may_not_be_a_name_already(self) -> None:
        said = refusal(
            SETUP.replace(
                "workflow look(g: Goal) -> Round {",
                "workflow look(g: Goal, round: Goal) -> Round {",
            )
        )
        self.assertIn("already a name", said)

    def test_then_without_until_is_a_parse_error(self) -> None:
        with self.assertRaises(ParseError):
            parse(SETUP.replace(" until done, at most 3", ""))


class AskLoopRunning(unittest.TestCase):
    def test_a_second_round_is_asked_with_the_first_answer(self) -> None:
        program = parse(SETUP)
        check(program)
        provider = ScriptedModelProvider(
            [
                ModelResponse(
                    content=json.dumps({"done": False, "answer": "a page with links"})
                ),
                ModelResponse(content=json.dumps({"done": True, "answer": "X is here"})),
            ]
        )
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / "trace.jsonl"
            result = run_workflow(
                program,
                "look",
                trace,
                inputs={"g": {"text": "find X"}},
                model_bindings={"planner": provider},
            )
        self.assertEqual(result["answer"], "X is here")
        self.assertIs(result["done"], True)
        self.assertEqual(len(provider.requests), 2, "one round per answer")
        second = json.dumps(
            [message.content for message in provider.requests[1].messages]
        )
        self.assertIn("a page with links", second, "round two saw round one")

    def test_the_loop_stops_at_the_last_round(self) -> None:
        program = parse(SETUP)
        check(program)
        provider = ScriptedModelProvider(
            [
                ModelResponse(content=json.dumps({"done": False, "answer": "one"})),
                ModelResponse(content=json.dumps({"done": False, "answer": "two"})),
                ModelResponse(content=json.dumps({"done": False, "answer": "three"})),
            ]
        )
        with tempfile.TemporaryDirectory() as folder:
            result = run_workflow(
                program,
                "look",
                Path(folder) / "trace.jsonl",
                inputs={"g": {"text": "find X"}},
                model_bindings={"planner": provider},
            )
        self.assertEqual(len(provider.requests), 3, "at most three rounds")
        self.assertEqual(result["answer"], "three")

    def test_a_first_round_that_is_done_is_asked_once(self) -> None:
        program = parse(SETUP)
        check(program)
        provider = ScriptedModelProvider(
            [ModelResponse(content=json.dumps({"done": True, "answer": "already"}))]
        )
        with tempfile.TemporaryDirectory() as folder:
            result = run_workflow(
                program,
                "look",
                Path(folder) / "trace.jsonl",
                inputs={"g": {"text": "find X"}},
                model_bindings={"planner": provider},
            )
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(result["answer"], "already")
