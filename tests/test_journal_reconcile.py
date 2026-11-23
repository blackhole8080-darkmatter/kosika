from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from typing import Any, Sequence
from unittest.mock import patch

from kosika.agent import ApprovalRecord, action_hash
from kosika.approval_ledger import ApprovalLedger
from kosika.cli import main
from kosika.controls import ExecutionError
from kosika.durable import ApprovalPending, ExecutionSession, reconcile_journal
from kosika.parser import parse
from kosika.runtime import run

SCOPE = ("main", "write")
ARGUMENTS = {"text": "approved"}
TOOL = "save"

INTERRUPTED = """
record Result { value: Number }
tool save { source mcp "host" operation: "write" access: execute output: Result }
agent writer { can: [save] }
workflow main() -> Result {
  require approval
  step write { let result = execute writer.save() return result }
}
"""


def step_state(journal: Path, scope: Sequence[str]) -> str:
    db = sqlite3.connect(journal)
    try:
        row = db.execute(
            "SELECT state FROM steps WHERE name=?", (json.dumps(list(scope)),)
        ).fetchone()
    finally:
        db.close()
    return "" if row is None else row[0]


def ledger_state(journal: Path, action: str) -> str | None:
    return ApprovalLedger(str(journal) + ".approvals.sqlite").state(action)


class ReconcileJournalTest(unittest.TestCase):
    def started(self, directory: str) -> tuple[Path, str]:
        journal = Path(directory) / "journal.sqlite"
        session = ExecutionSession(journal, binding_id="test")
        session.bind({"workflow": "main"})
        action = action_hash(session.plan_hash, json.dumps([*SCOPE, TOOL]), ARGUMENTS)
        session.approvals = (
            ApprovalRecord(session.plan_hash, "tester", action_hash=action),
        )
        session.start(SCOPE, TOOL, ARGUMENTS)
        return journal, action

    def test_reconcile_voids_the_claim_and_the_step_can_run_again(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            journal, action = self.started(directory)
            self.assertEqual(ledger_state(journal, action), "claimed")
            self.assertEqual(reconcile_journal(journal, SCOPE), TOOL)
            self.assertEqual(step_state(journal, SCOPE), "pending")
            self.assertEqual(ledger_state(journal, action), "void")
            # A reconciled step is not reconciled twice.
            with self.assertRaises(ExecutionError) as stopped:
                reconcile_journal(journal, SCOPE)
            self.assertIn("not started", str(stopped.exception))
            # The voided approval was never used, so the same one may be
            # claimed again by the retried step.
            resumed = ExecutionSession(journal, binding_id="test")
            resumed.bind({"workflow": "main"})
            resumed.approvals = (
                ApprovalRecord(resumed.plan_hash, "tester", action_hash=action),
            )
            claimed = resumed.start(SCOPE, TOOL, ARGUMENTS)
            self.assertIsNotNone(claimed)
            self.assertEqual(claimed.action if claimed else "", action)
            self.assertEqual(ledger_state(journal, action), "claimed")

    def test_reconcile_refuses_a_step_whose_claim_succeeded(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            journal, action = self.started(directory)
            ApprovalLedger(str(journal) + ".approvals.sqlite").finish(
                action, result={"value": 3}
            )
            with self.assertRaises(ExecutionError) as stopped:
                reconcile_journal(journal, SCOPE)
            self.assertEqual(stopped.exception.code, "reconcile")
            self.assertIn("already succeeded", str(stopped.exception))
            self.assertEqual(step_state(journal, SCOPE), "started")
            self.assertEqual(ledger_state(journal, action), "succeeded")

    def test_reconcile_voids_a_claim_recorded_as_failed(self) -> None:
        # The native engine voids only a claim still marked claimed. A claim
        # recorded as failed is voided here too: the call raised, so it never
        # succeeded, and a step left pending with a failed claim could never
        # be claimed again.
        with tempfile.TemporaryDirectory() as directory:
            journal, action = self.started(directory)
            ApprovalLedger(str(journal) + ".approvals.sqlite").finish(
                action, error=RuntimeError("the write raised")
            )
            self.assertEqual(ledger_state(journal, action), "failed")
            self.assertEqual(reconcile_journal(journal, SCOPE), TOOL)
            self.assertEqual(step_state(journal, SCOPE), "pending")
            self.assertEqual(ledger_state(journal, action), "void")
            resumed = ExecutionSession(journal, binding_id="test")
            resumed.bind({"workflow": "main"})
            resumed.approvals = (
                ApprovalRecord(resumed.plan_hash, "tester", action_hash=action),
            )
            claimed = resumed.start(SCOPE, TOOL, ARGUMENTS)
            self.assertIsNotNone(claimed)
            self.assertEqual(ledger_state(journal, action), "claimed")

    def test_reconcile_finds_the_claim_of_an_older_journal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            journal, action = self.started(directory)
            # A journal kept before steps saved the action they claimed.
            db = sqlite3.connect(journal)
            try:
                db.execute(
                    "UPDATE steps SET payload=? WHERE name=?",
                    (
                        json.dumps({"arguments": ARGUMENTS}),
                        json.dumps(list(SCOPE)),
                    ),
                )
                db.commit()
            finally:
                db.close()
            self.assertEqual(reconcile_journal(journal, SCOPE), TOOL)
            self.assertEqual(step_state(journal, SCOPE), "pending")
            self.assertEqual(ledger_state(journal, action), "void")

    def test_reconcile_refuses_an_old_step_whose_plan_has_other_claims(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            journal, action = self.started(directory)
            session = ExecutionSession(journal, binding_id="test")
            session.bind({"workflow": "main"})
            other = ("main", "greet")
            session.start(other, None, {})
            with self.assertRaises(ExecutionError) as stopped:
                reconcile_journal(journal, other)
            self.assertIn("no claim", str(stopped.exception))
            self.assertEqual(step_state(journal, other), "started")
            self.assertEqual(ledger_state(journal, action), "claimed")

    def test_an_interrupted_run_finishes_after_the_reconcile_command(self) -> None:
        program = parse(INTERRUPTED)
        calls: list[str] = []

        def interrupted(*_: Any) -> Any:
            calls.append("interrupted")
            raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.sqlite"
            with self.assertRaises(ApprovalPending) as paused:
                run(
                    program,
                    "main",
                    None,
                    session=ExecutionSession(journal, binding_id="test"),
                    tool_bindings={"save": interrupted},
                )
            request = paused.exception.request
            approval = ApprovalRecord(
                request["plan_hash"], "tester", action_hash=request["action_hash"]
            )
            # The call is claimed and the machine stops before the step is
            # finished: the journal keeps it started and the ledger claimed.
            with self.assertRaises(ExecutionError) as stopped:
                run(
                    program,
                    "main",
                    None,
                    session=ExecutionSession(
                        journal, binding_id="test", approvals=[approval]
                    ),
                    tool_bindings={"save": interrupted},
                )
            self.assertEqual(stopped.exception.code, "cancelled")
            self.assertEqual(step_state(journal, SCOPE), "started")
            self.assertEqual(ledger_state(journal, request["action_hash"]), "claimed")
            # Until a person reconciles, the resumed run refuses to repeat an
            # outcome it cannot know.
            with self.assertRaises(ExecutionError) as uncertain:
                run(
                    program,
                    "main",
                    None,
                    session=ExecutionSession(
                        journal, binding_id="test", approvals=[approval]
                    ),
                    tool_bindings={"save": interrupted},
                )
            self.assertEqual(uncertain.exception.code, "uncertain_outcome")
            self.assertEqual(calls, ["interrupted"])
            out, err = StringIO(), StringIO()
            with (
                patch.object(
                    sys,
                    "argv",
                    ["kosika", "reconcile", str(journal), "--step", "main/write"],
                ),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                code = main()
            self.assertEqual(code, 0, err.getvalue())
            self.assertIn("Reconciled main/write", out.getvalue())

            def saved(*_: Any) -> Any:
                calls.append("saved")
                return {"value": 9}

            self.assertEqual(
                run(
                    program,
                    "main",
                    None,
                    session=ExecutionSession(
                        journal, binding_id="test", approvals=[approval]
                    ),
                    tool_bindings={"save": saved},
                ),
                {"value": 9},
            )
            self.assertEqual(calls, ["interrupted", "saved"])
            self.assertEqual(step_state(journal, SCOPE), "completed")
            self.assertEqual(ledger_state(journal, request["action_hash"]), "succeeded")

    def test_the_reconcile_command_makes_a_step_runnable_again(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            journal, action = self.started(directory)
            out, err = StringIO(), StringIO()
            with (
                patch.object(
                    sys,
                    "argv",
                    ["kosika", "reconcile", str(journal), "--step", "main/write"],
                ),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                code = main()
            self.assertEqual(code, 0, err.getvalue())
            self.assertIn("Reconciled main/write", out.getvalue())
            self.assertIn("Voided its approval claim for save", out.getvalue())
            self.assertEqual(step_state(journal, SCOPE), "pending")
            self.assertEqual(ledger_state(journal, action), "void")

    def test_the_reconcile_command_reports_a_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            journal, action = self.started(directory)
            ApprovalLedger(str(journal) + ".approvals.sqlite").finish(
                action, result={"value": 3}
            )
            out, err = StringIO(), StringIO()
            with (
                patch.object(
                    sys,
                    "argv",
                    ["kosika", "reconcile", str(journal), "--step", "main/write"],
                ),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                code = main()
            self.assertEqual(code, 2)
            self.assertIn("Reconcile failed", err.getvalue())
            self.assertIn("already succeeded", err.getvalue())
            self.assertEqual(step_state(journal, SCOPE), "started")


if __name__ == "__main__":
    unittest.main()
