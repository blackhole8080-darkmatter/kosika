"""`budget N tokens`: a ceiling on what the models may use in one run."""

from __future__ import annotations

import json
import unittest
from typing import Any

from kosika.checker import CheckError, check
from kosika.controls import ExecutionError
from kosika.execution import ExecutionLimits, within_budget
from kosika.model import ModelResponse, ModelUsage, ScriptedModelProvider
from kosika.parser import parse
from kosika.runtime import run

SOURCE = """
record Ticket { text: Text }

model assistant

workflow main(ticket: Ticket) -> Summary {
  budget 100 tokens
  first = classify ticket.text into ["billing", "other"]
  brief = summarize ticket.text
}
"""

INPUTS = {"ticket": {"text": "My card was charged twice."}}
LABEL = {"label": "billing", "confidence": 0.9}
BRIEF = {"text": "Charged twice."}


def answer(content: Any, tokens: int | None) -> ModelResponse:
    usage = None if tokens is None else ModelUsage(total_tokens=tokens)
    return ModelResponse(content=json.dumps(content), usage=usage)


def outcome(*answers: ModelResponse, source: str = SOURCE) -> Any:
    program = parse(source)
    check(program)
    return run(
        program,
        "main",
        None,
        inputs=INPUTS,
        model_bindings={"assistant": ScriptedModelProvider(list(answers))},
    )


class TokenBudgetTests(unittest.TestCase):
    def test_a_run_inside_its_tokens_finishes(self) -> None:
        result = outcome(answer(LABEL, 30), answer(BRIEF, 40))
        self.assertEqual(result["text"], "Charged twice.")

    def test_a_run_that_passes_its_tokens_stops_with_a_budget_error(self) -> None:
        with self.assertRaises(ExecutionError) as caught:
            outcome(answer(LABEL, 60), answer(BRIEF, 60))
        self.assertEqual(caught.exception.code, "budget")
        self.assertIn("token budget of 100", str(caught.exception))

    def test_the_answer_that_crosses_the_limit_is_the_last_one(self) -> None:
        # One answer may take the run past the limit; no further one is asked.
        source = SOURCE.replace(
            "brief = summarize ticket.text",
            "brief = summarize ticket.text\n  more = summarize ticket.text",
        )
        with self.assertRaises(ExecutionError) as caught:
            outcome(answer(LABEL, 150), answer(BRIEF, 1), answer(BRIEF, 1), source=source)
        self.assertEqual(caught.exception.code, "budget")

    def test_an_answer_that_does_not_say_its_tokens_stops_the_run(self) -> None:
        with self.assertRaises(ExecutionError) as caught:
            outcome(answer(LABEL, None), answer(BRIEF, 10))
        self.assertEqual(caught.exception.code, "usage_unknown")

    def test_prompt_and_completion_tokens_add_up_when_there_is_no_total(self) -> None:
        split = ModelResponse(
            content=json.dumps(LABEL),
            usage=ModelUsage(prompt_tokens=70, completion_tokens=40),
        )
        with self.assertRaises(ExecutionError) as caught:
            outcome(split, answer(BRIEF, 1))
        self.assertEqual(caught.exception.code, "budget")

    def test_a_program_without_the_budget_does_not_need_usage(self) -> None:
        source = SOURCE.replace("  budget 100 tokens\n", "")
        result = outcome(answer(LABEL, None), answer(BRIEF, None), source=source)
        self.assertEqual(result["text"], "Charged twice.")

    def test_a_budget_only_tightens(self) -> None:
        loose = within_budget(ExecutionLimits(), (("tokens", 500),))
        self.assertEqual(loose.max_tokens, 500)
        tight = within_budget(ExecutionLimits(max_tokens=200), (("tokens", 500),))
        self.assertEqual(tight.max_tokens, 200)

    def test_the_trace_of_a_run_without_the_budget_is_unchanged(self) -> None:
        from kosika.execution import ExecutionControl

        self.assertNotIn("max_tokens", ExecutionControl(ExecutionLimits()).snapshot()["limits"])
        limited = ExecutionControl(ExecutionLimits(max_tokens=9)).snapshot()["limits"]
        self.assertEqual(limited["max_tokens"], 9)

    def test_the_checker_refuses_a_bad_amount_or_a_repeat(self) -> None:
        for budget in ("0 tokens", "5 tokens, 6 tokens"):
            program = parse(SOURCE.replace("100 tokens", budget))
            with self.assertRaises(CheckError):
                check(program)


if __name__ == "__main__":
    unittest.main()
