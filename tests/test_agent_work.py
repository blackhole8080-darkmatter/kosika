"""An agent whose declared work is a workflow runs it, and asks a model only
when a step of that work fails."""

from __future__ import annotations

import unittest

from kosika.checker import CheckError, check
from kosika.parser import parse
from kosika.testing import check_tests, run_tests, to_text

SETUP = """
record Claim { text: Text }
record Verdict { ok: Bool note: Text }

model judge { input: Claim output: Verdict }

fn inspect(claim: Claim) -> Verdict ensures claim.text.length() > 0 {
  return {ok: true note: "checked by code"}
}

workflow look(claim: Claim) -> Verdict {
  verdict = inspect(claim)
}
"""


def refusal(source: str) -> str:
    """The refusal a program meets, or "" when it checks."""

    try:
        check(parse(source))
        check_tests(parse(source))
    except CheckError as fault:
        return str(fault)
    return ""


def run(source: str) -> str:
    return to_text(run_tests(parse(source)))


class AgentWorkTests(unittest.TestCase):
    def test_an_agent_declares_the_workflow_it_runs(self) -> None:
        agent = parse(SETUP + "\nagent verifier {\n  work: look\n}\n").agents[0]
        self.assertEqual(agent.work, "look")
        self.assertIsNone(agent.model)

    def test_the_work_answers_with_no_model_asked(self) -> None:
        source = (
            SETUP
            + """
agent verifier {
  work: look
}

workflow main(claim: Claim) -> Verdict {
  answer = ask verifier(claim.text)
}

test "the work answers" {
  answers judge: []
  r = main({text: "fine"})
  expect r.note == "checked by code"
  expect r.ok
}
"""
        )
        self.assertEqual(refusal(source), "")
        self.assertEqual(run(source), "PASS  the work answers\n1 passed, 0 failed")

    def test_a_failing_work_asks_the_model_the_agent_names(self) -> None:
        source = (
            SETUP
            + """
agent verifier {
  work: look
  model: judge
}

workflow main(claim: Claim) -> Verdict {
  answer = ask verifier(claim.text)
}

test "the model answers instead" {
  answers judge: [{ok: true note: "the model answered"}]
  r = main({text: ""})
  expect r.note == "the model answered"
}
"""
        )
        self.assertEqual(refusal(source), "")
        self.assertEqual(
            run(source), "PASS  the model answers instead\n1 passed, 0 failed"
        )

    def test_a_failing_work_with_no_model_fails_the_run(self) -> None:
        source = (
            SETUP
            + """
agent verifier {
  work: look
}

workflow main(claim: Claim) -> Verdict {
  answer = ask verifier(claim.text)
}

test "nothing answers" {
  r = main({text: ""})
  expect r.ok
}
"""
        )
        self.assertEqual(refusal(source), "")
        self.assertIn("ensures failed: claim.text.length() > 0", run(source))

    def test_the_step_asks_with_the_works_input_fields(self) -> None:
        program = parse(
            SETUP
            + """
agent verifier {
  work: look
}

workflow main(claim: Claim) -> Verdict {
  answer = ask verifier(claim.text)
}
"""
        )
        main = {item.name: item for item in program.workflows}["main"]
        # `claim.text` is named for the work's one input record, exactly as
        # an agent with a model is asked by its model's input record.
        self.assertEqual(
            [
                (name, expression.field_name)
                for name, expression in main.steps[0].call.arguments
            ],
            [("text", "text")],
        )

    def test_a_workflow_that_is_not_declared_is_refused(self) -> None:
        message = refusal(SETUP + "\nagent verifier {\n  work: nowhere\n}\n")
        self.assertEqual(message, "Agent 'verifier' works by unknown workflow 'nowhere'")

    def test_work_that_takes_two_records_is_refused(self) -> None:
        message = refusal(
            SETUP
            + """
workflow pair(first: Claim, second: Claim) -> Verdict {
  out = inspect(first)
}

agent verifier {
  work: pair
}
"""
        )
        self.assertEqual(
            message, "Agent 'verifier' work 'pair' must take one record, and it takes 2"
        )

    def test_an_agent_that_works_cannot_use_tools(self) -> None:
        message = refusal(
            SETUP
            + """
tool notes {
  source mcp "notes"
  operation: "search"
  access: observe
  input: Claim
  output: Verdict
}

agent verifier {
  work: look
  can: [notes]
}
"""
        )
        self.assertEqual(
            message,
            "Agent 'verifier' works by 'look', so it cannot use tools: the work "
            "runs its own steps",
        )

    def test_work_and_model_must_answer_in_the_same_record(self) -> None:
        source = """
record Claim { text: Text }
record Verdict { ok: Bool note: Text }
record Other { note: Text }

model judge { input: Claim output: Other }

fn inspect(claim: Claim) -> Verdict {
  return {ok: true note: "checked by code"}
}

workflow look(claim: Claim) -> Verdict {
  verdict = inspect(claim)
}

agent verifier {
  work: look
  model: judge
}
"""
        self.assertEqual(
            refusal(source),
            "Agent 'verifier' work gives 'Verdict', but its model 'judge' gives 'Other'",
        )

    def test_work_that_requires_approval_is_asked_from_one(self) -> None:
        source = SETUP + """
agent verifier {
  work: look
}

workflow main(claim: Claim) -> Verdict {
  answer = ask verifier(claim.text)
}
"""
        source = source.replace(
            "workflow look(claim: Claim) -> Verdict {\n  verdict = inspect(claim)\n}",
            "workflow look(claim: Claim) -> Verdict {\n  require approval\n"
            "  verdict = inspect(claim)\n}",
        )
        self.assertEqual(
            refusal(source), "Workflow 'main' must require approval for 'look'"
        )

    def test_a_work_agent_cannot_plan_first(self) -> None:
        message = refusal(
            SETUP
            + """
agent verifier {
  work: look
  model: judge
  plan: first
}
"""
        )
        self.assertEqual(
            message,
            "Agent 'verifier' works by 'look', so it cannot plan first: there is "
            "no turn for it to plan",
        )
