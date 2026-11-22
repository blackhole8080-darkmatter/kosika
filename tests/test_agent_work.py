"""An agent whose declared work is a workflow runs it, and asks a model only
when a step of that work fails — and then tells it why."""

from __future__ import annotations

import json
import threading
import time
import unittest

from kosika.agent import ApprovalRequiredError
from kosika.checker import CheckError, check
from kosika.controls import ControlledProvider, ExecutionError, ModelLimits
from kosika.model import ModelProvider, ModelResponse, ScriptedModelProvider
from kosika.parser import parse
from kosika.runtime import _otherwise_takes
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


def answer(note: str) -> ModelResponse:
    return ModelResponse(content=json.dumps({"ok": True, "note": note}))


# The work reaches its model twice, so a spent budget is reached on the second
# call; `guarded` writes the same two calls with `otherwise`, so one program
# proves both sides of the rule.
STOPS = """
record Claim { text: Text }
record Verdict { ok: Bool note: Text }

model writer { input: Claim output: Verdict }
model judge { input: Claim output: Verdict }

fn pass(claim: Claim) -> Verdict {
  return {ok: true note: "by code"}
}

workflow look(claim: Claim) -> Verdict {
  first = use_model writer(text: claim.text)
  second = use_model writer(text: claim.text)
}

agent verifier {
  work: look
  model: judge
}

workflow main(claim: Claim) -> Verdict {
  answer = ask verifier(claim.text)
}

workflow guarded(claim: Claim) -> Verdict {
  first = use_model writer(text: claim.text) otherwise pass(claim)
  second = use_model writer(text: claim.text) otherwise pass(claim)
}
"""

# A missing approval stops the work before any step of it runs, and both the
# escalation and the fallback are never reached.
APPROVAL = """
record Claim { text: Text }
record Verdict { ok: Bool note: Text }

model judge { input: Claim output: Verdict }

tool ledger {
  source mcp "ledger"
  operation: "write"
  access: execute
  input: Claim
  output: Verdict
}

agent clerk {
  can: [ledger]
  cannot: []
}

workflow look(claim: Claim) -> Verdict {
  require approval
  saved = execute clerk.ledger(claim.text)
}

agent verifier {
  work: look
  model: judge
}

workflow main(claim: Claim) -> Verdict {
  require approval
  answer = ask verifier(claim.text)
}
"""


def writer_that(limits: ModelLimits = ModelLimits()) -> ModelProvider:
    return ControlledProvider(
        ScriptedModelProvider([answer("one"), answer("two")]), limits
    )


def overdue() -> ModelProvider:
    """A provider whose deadline has already passed.

    The clock the control reads ticks every 15 ms on Windows, so a deadline of
    a few microseconds would not have passed yet; this starts the clock a
    second ago instead.
    """

    provider = writer_that(ModelLimits(deadline_seconds=0.5))
    provider._start = time.monotonic() - 1.0
    return provider


def cancelled() -> ModelProvider:
    stop = threading.Event()
    stop.set()
    return ControlledProvider(ScriptedModelProvider([answer("one")]), cancel=stop)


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

    def stop_before_answering(
        self,
        source: str,
        entry: str,
        writer: ModelProvider | None,
        error: type[BaseException],
        code: str | None = None,
    ) -> BaseException:
        """Run an entry, and check that the model was never asked."""

        program = parse(source)
        check(program)
        judge = ScriptedModelProvider([answer("from the model")])
        bindings: dict[str, ModelProvider] = {"judge": judge}
        if writer is not None:
            bindings["writer"] = writer
        with self.assertRaises(error) as raised:
            run_workflow(
                program,
                entry,
                None,
                inputs={"claim": {"text": "a claim"}},
                model_bindings=bindings,
            )
        if code is not None:
            self.assertEqual(raised.exception.code, code)
        self.assertEqual(judge.requests, [], "the model was asked anyway")
        return raised.exception

    def test_the_limits_otherwise_refuses_is_not_escalated(self) -> None:
        stops = {
            "budget": lambda: writer_that(ModelLimits(max_requests=1)),
            "deadline": overdue,
            "cancelled": cancelled,
        }
        for code, make in stops.items():
            # `main` asks a work agent, so the stop reaches the escalation;
            # `guarded` writes the same calls with `otherwise`.
            for entry in ("main", "guarded"):
                with self.subTest(stop=code, entry=entry):
                    self.stop_before_answering(
                        STOPS, entry, make(), ExecutionError, code
                    )

    def test_a_missing_approval_is_not_escalated(self) -> None:
        # `otherwise` cannot be written on an execute tool at all ("a failed
        # action may still have happened"), so only the escalation side has a
        # run to check here.
        stopped = self.stop_before_answering(APPROVAL, "main", None, PermissionError)
        self.assertEqual(
            str(stopped), "Workflow tool 'ledger' requires a verified approval record"
        )

    def test_the_rule_refuses_each_limit_by_name(self) -> None:
        for stop in (
            ExecutionError("budget", "spent"),
            ExecutionError("deadline", "late"),
            ExecutionError("cancelled", "stopped"),
            ExecutionError("approval_required", "unapproved"),
            ApprovalRequiredError("unapproved"),
        ):
            self.assertFalse(_otherwise_takes(stop), stop)
        self.assertTrue(_otherwise_takes(ExecutionError("provider", "down")))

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
