"""An agent whose declared work is a workflow runs it, and asks a model only
when a step of that work fails — and then tells it why."""

from __future__ import annotations

import json
import unittest

from kosika.checker import CheckError, check
from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.parser import parse
from kosika.runtime import run as run_workflow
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

    program = parse(source)
    try:
        check(program)
        check_tests(program)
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

    def test_the_model_is_told_why_the_work_failed(self) -> None:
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
"""
        )
        provider = ScriptedModelProvider(
            [ModelResponse(content=json.dumps({"ok": True, "note": "answered"}))]
        )
        result = run_workflow(
            parse(source),
            "main",
            None,
            inputs={"claim": {"text": ""}},
            model_bindings={"judge": provider},
        )
        self.assertEqual(result["note"], "answered")
        # What the model was asked: its declared task, then the failure the
        # code itself reported, so it answers the question the work could not.
        asked = provider.requests[0].messages[0].content
        self.assertIn(
            "The program's own work failed: "
            "ensures failed: claim.text.length() > 0. "
            "Answer the question the work was asked.",
            asked,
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

    def test_work_that_requires_approval_is_asked_from_one(self) -> None:
        message = refusal(
            """
record Claim { text: Text }
record Verdict { ok: Bool note: Text }

fn inspect(claim: Claim) -> Verdict {
  return {ok: true note: "checked by code"}
}

workflow look(claim: Claim) -> Verdict {
  require approval
  verdict = inspect(claim)
}

agent verifier {
  work: look
}

workflow main(claim: Claim) -> Verdict {
  answer = ask verifier(claim.text)
}
"""
        )
        self.assertEqual(
            message, "Workflow 'main' must require approval for 'look'"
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
