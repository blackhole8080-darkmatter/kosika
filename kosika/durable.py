"""Local durable checkpoints and approval pauses; no automatic rollback."""

from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Sequence

from .agent import ApprovalRecord, action_hash
from .approval_ledger import ApprovalLedger
from .controls import ExecutionError
from .trace_replay import replay_events


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


#: The name an approval request carries when it is for a planning agent's
#: whole list of changes. No declared tool can have it: it is not a name.
PLAN_TOOL = "$plan"


@dataclass(frozen=True)
class Claimed:
    """The action a step claimed before it happened, and who had said yes.

    `action` is the hash the ledger holds: it covers the plan, the step the
    call is made in, the tool and the exact arguments. `approved_by` is the
    person whose approval matched it, and `plan_hash` the plan that approval
    was given under -- both of which a trace records, so that a replay can
    put a recorded call back to its approval.
    """

    plan_hash: str
    action: str
    approved_by: str


class ApprovalPending(ExecutionError):
    def __init__(self, request: dict[str, Any]):
        super().__init__(
            "approval_required",
            "Review the pending action and provide a matching approval",
        )
        self.request = request


@contextlib.contextmanager
def _journal_lock(path: Path) -> Iterator[None]:
    """Hold the journal's single-owner lock, or say another run has it."""

    path.parent.mkdir(parents=True, exist_ok=True)
    lock = sqlite3.connect(str(path) + ".lock.sqlite", timeout=0)
    try:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise ExecutionError(
                "run_busy", "Another process owns this run journal"
            ) from exc
        yield
    finally:
        lock.close()


class ExecutionSession:
    """One journal file represents one run, identified by its complete plan.

    binding_id is a host-owned identity for model, adapter and policy configuration.
    Change it when those bindings change. This store is trusted local application
    state, not authenticated evidence against an attacker who can rewrite it.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        binding_id: str,
        approvals: Sequence[ApprovalRecord] = (),
    ):
        if not binding_id.strip():
            raise ValueError("Durable execution requires a host binding identity")
        self.path = Path(path)
        self.binding_id = binding_id
        self.approvals = tuple(approvals)
        self.plan_hash = ""
        self.active = False
        self.owner: int | None = None
        self._held: sqlite3.Connection | None = None
        self.ledger = ApprovalLedger(str(self.path) + ".approvals.sqlite")

    @contextlib.contextmanager
    def lock(self) -> Iterator[None]:
        with _journal_lock(self.path):
            self.active = True
            self.owner = threading.get_ident()
            try:
                yield
            finally:
                self.active = False
                self.owner = None
                held, self._held = self._held, None
                if held is not None:
                    held.close()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA synchronous=FULL")
        db.execute(
            "CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=1), hash TEXT NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS steps (name TEXT PRIMARY KEY, state TEXT NOT NULL, payload TEXT NOT NULL)"
        )
        return db

    @contextlib.contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        # While the run that owns the journal works, one connection serves
        # all its steps: opening one for each step cost more than the step.
        # Every step still commits before the next begins.
        if self.active and self.owner == threading.get_ident():
            if self._held is None:
                self._held = self._connect()
            with self._held:
                yield self._held
            return
        db = self._connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    def bind(self, plan: Any) -> None:
        self.plan_hash = digest({"plan": plan, "binding_id": self.binding_id})
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO plan VALUES (1, ?)", (self.plan_hash,))
            if (
                db.execute("SELECT hash FROM plan WHERE id=1").fetchone()[0]
                != self.plan_hash
            ):
                raise ExecutionError(
                    "plan_mismatch",
                    "Journal belongs to a different program, input or binding configuration",
                )

    def cached(
        self,
        scope: tuple[str, ...],
        arguments: dict[str, Any],
        start: dict[str, Any],
        output_schema: dict[str, Any],
    ) -> list[dict[str, Any]] | None:
        with self._db() as db:
            row = db.execute(
                "SELECT state, payload FROM steps WHERE name=?", (json.dumps(scope),)
            ).fetchone()
        if row is None or row[0] == "pending":
            return None
        if row[0] != "completed":
            raise ExecutionError(
                "uncertain_outcome",
                "An interrupted or failed step requires reconciliation; it will not be repeated",
            )
        saved = json.loads(row[1])
        # The arguments are the ones the step was started with, kept beside its
        # events. They cannot be read off an event: a step's call records the
        # arguments its source wrote, which is not what it was asked here.
        if isinstance(saved, dict):
            events = saved.get("events")
            kept = saved.get("arguments")
        else:
            # A journal kept before the arguments were saved with the events.
            events, kept = saved, None
        if (
            not isinstance(events, list)
            or not events
            or not isinstance(events[0], dict)
        ):
            raise ExecutionError(
                "checkpoint_mismatch", "Cached step events are not a step"
            )
        if kept is not None and digest(kept) != digest(arguments):
            # The step was completed for a different ask: an earlier attempt's
            # `otherwise`, or the same step reached again in one run. It is not
            # this step's answer, so the step runs and keeps its own. Raising
            # here made the step fall back to that earlier answer instead, and
            # a retried draft came back empty for ever.
            return None
        replay_events(
            [
                {**start, "output_schema": output_schema},
                *events,
                {
                    "event": "run_complete",
                    "workflow": start["workflow"],
                    "result": events[-1].get("result"),
                },
            ]
        )
        return events

    def finished(self, scope: tuple[str, ...]) -> bool:
        """Whether this step already completed in an earlier attempt."""

        with self._db() as db:
            row = db.execute(
                "SELECT state FROM steps WHERE name=?", (json.dumps(scope),)
            ).fetchone()
        return row is not None and row[0] == "completed"

    def _save(self, scope: tuple[str, ...], state: str, payload: Any) -> None:
        with self._db() as db:
            db.execute(
                "INSERT OR REPLACE INTO steps VALUES (?, ?, ?)",
                (
                    json.dumps(scope),
                    state,
                    json.dumps(payload, sort_keys=True, allow_nan=False),
                ),
            )

    def start(
        self, scope: tuple[str, ...], tool: str | None, arguments: dict[str, Any]
    ) -> Claimed | None:
        """Claim this step's action, or pause: nothing happens without a yes."""

        claimed = None
        if tool is not None:
            action = action_hash(self.plan_hash, json.dumps([*scope, tool]), arguments)
            approval = next(
                (
                    record
                    for record in self.approvals
                    if record.plan_hash == self.plan_hash
                    and record.action_hash == action
                    and record.approved_by.strip()
                ),
                None,
            )
            if approval is None:
                request = {
                    "plan_hash": self.plan_hash,
                    "action_hash": action,
                    "tool": tool,
                    "arguments": arguments,
                    "step": list(scope),
                }
                self._save(scope, "pending", request)
                raise ApprovalPending(request)
            # The step is written down before its claim is committed: a crash
            # between the two leaves a step the journal knows began, not an
            # approval used for a step it never recorded.
            self._save(
                scope,
                "started",
                {"arguments": arguments, "action": action, "tool": tool},
            )
            self.ledger.claim(action, self.plan_hash, approval.approved_by, tool)
            claimed = Claimed(self.plan_hash, action, approval.approved_by)
        else:
            self._save(scope, "started", {"arguments": arguments})
        return claimed

    def remember(self, scope: tuple[str, ...], payload: Any) -> None:
        """Keep something beside the steps, to be read when a step begins again."""

        self._save(scope, "note", payload)

    def remembered(self, scope: tuple[str, ...]) -> Any:
        with self._db() as db:
            row = db.execute(
                "SELECT state, payload FROM steps WHERE name=?", (json.dumps(scope),)
            ).fetchone()
        return json.loads(row[1]) if row is not None and row[0] == "note" else None

    def recover(self, scope: tuple[str, ...]) -> None:
        """Mark a failed, non-mutating step as not started.

        Used when a step's `otherwise` call takes over. Only steps without a
        claimed action reach here, so nothing uncertain is being forgotten.
        """

        self._save(scope, "pending", {"recovered": True})

    def complete(
        self,
        scope: tuple[str, ...],
        events: list[dict[str, Any]],
        action: str | None,
        arguments: dict[str, Any] | None = None,
    ) -> None:
        kept: dict[str, Any] = {"arguments": arguments, "events": events}
        if action is not None:
            kept["action"] = action
        # The answer is written down before the ledger calls the action done: a
        # crash between the two leaves a step whose result is known, not one
        # whose outcome is uncertain.
        self._save(scope, "completed", kept)
        if action is not None:
            self.ledger.finish(action, result=events[-1]["result"])

    def inspect(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        # Open existing state read-only: inspecting does not initialize a run.
        db = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            return [
                {
                    "step": json.loads(name),
                    "state": state,
                    "payload": json.loads(payload),
                }
                for name, state, payload in db.execute(
                    "SELECT name, state, payload FROM steps ORDER BY rowid"
                )
            ]
        finally:
            db.close()


class AgentExecutionSession:
    """Durable state for one direct-agent conversation.

    A journal is resumable only from a checkpoint known not to contain an
    in-flight model or tool call. An existing journal must be opened with
    ``resume=True``; binding and plan changes are rejected.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        binding_id: str,
        resume: bool = False,
    ):
        if not binding_id.strip():
            raise ValueError("Durable agent execution requires a host binding identity")
        self.path = Path(path)
        self.binding_id = binding_id
        self.resume = resume
        self.active = False
        self.owner: int | None = None

    @contextlib.contextmanager
    def lock(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = sqlite3.connect(str(self.path) + ".lock.sqlite", timeout=0)
        try:
            try:
                lock.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                raise ExecutionError(
                    "run_busy", "Another process owns this agent journal"
                ) from exc
            self.active = True
            self.owner = threading.get_ident()
            yield
        finally:
            self.active = False
            self.owner = None
            lock.close()

    @contextlib.contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_run (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    plan_hash TEXT NOT NULL,
                    binding_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            with db:
                yield db
        finally:
            db.close()

    def bind(self, plan_hash: str, metadata: dict[str, Any]) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute(
                "SELECT plan_hash, binding_id, state, payload FROM agent_run WHERE id=1"
            ).fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO agent_run VALUES (1, ?, ?, ?, ?)",
                    (
                        plan_hash,
                        self.binding_id,
                        "ready",
                        json.dumps(
                            {"metadata": metadata},
                            sort_keys=True,
                            allow_nan=False,
                        ),
                    ),
                )
                return None
            if row[0] != plan_hash or row[1] != self.binding_id:
                raise ExecutionError(
                    "plan_mismatch",
                    "Agent journal belongs to a different plan or host binding",
                )
            if not self.resume:
                raise ExecutionError(
                    "journal_exists",
                    "Agent journal already exists; use resume=True to continue it",
                )
            payload = json.loads(row[3])
            if not isinstance(payload, dict) or payload.get("metadata") != metadata:
                raise ExecutionError(
                    "plan_mismatch",
                    "Agent journal metadata differs from this run",
                )
            if not isinstance(payload, dict):
                raise ExecutionError(
                    "journal_invalid", "Agent journal payload is invalid"
                )
            return {"state": row[2], "payload": payload}

    def checkpoint(self, state: str, payload: dict[str, Any]) -> None:
        if state not in {
            "ready",
            "model_pending",
            "model_response",
            "tool_pending",
            "tool_result",
            "completed",
        }:
            raise ValueError(f"Unknown agent journal state {state!r}")
        with self._db() as db:
            db.execute(
                "UPDATE agent_run SET state=?, payload=? WHERE id=1",
                (state, json.dumps(payload, sort_keys=True, allow_nan=False)),
            )

    def inspect(self) -> dict[str, Any] | None:
        if not self.path.exists():
            return None
        db = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            row = db.execute(
                "SELECT plan_hash, binding_id, state, payload FROM agent_run WHERE id=1"
            ).fetchone()
            if row is None:
                return None
            return {
                "plan_hash": row[0],
                "binding_id": row[1],
                "state": row[2],
                "payload": json.loads(row[3]),
            }
        finally:
            db.close()


def inspect_journal(path: str | Path) -> dict[str, Any]:
    """Return bounded, read-only status for a workflow or agent journal."""
    journal = Path(path)
    if not journal.exists():
        raise FileNotFoundError(journal)
    db = sqlite3.connect(journal.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        tables = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        has_agent = "agent_run" in tables
        has_workflow = "steps" in tables
        if not has_agent and not has_workflow:
            raise ExecutionError(
                "journal_invalid", "Journal contains no Kosika run state"
            )
        result: dict[str, Any] = {
            "path": str(journal),
            "kind": (
                "mixed"
                if has_agent and has_workflow
                else "agent"
                if has_agent
                else "workflow"
            ),
        }
        if has_agent:
            row = db.execute(
                "SELECT plan_hash, binding_id, state, payload FROM agent_run WHERE id=1"
            ).fetchone()
            if row is None:
                raise ExecutionError(
                    "journal_invalid", "Agent journal state is missing"
                )
            try:
                payload = json.loads(row[3])
            except (TypeError, ValueError) as exc:
                raise ExecutionError(
                    "journal_invalid", "Agent journal payload is invalid"
                ) from exc
            if not isinstance(payload, dict):
                raise ExecutionError(
                    "journal_invalid", "Agent journal payload is invalid"
                )
            used = payload.get("used")
            checkpoint = {
                "step": payload.get("step"),
                "tool_index": payload.get("tool_index"),
                "model_steps": payload.get("model_steps"),
                "model_calls": used.get("model_calls")
                if isinstance(used, dict)
                else None,
                "tool_calls": used.get("tool_calls")
                if isinstance(used, dict)
                else None,
                "event_count": (
                    len(payload["trace_events"])
                    if isinstance(payload.get("trace_events"), list)
                    else None
                ),
            }
            result["agent"] = {
                "state": row[2],
                "plan_hash": row[0],
                "binding_id": row[1],
                "checkpoint": checkpoint,
            }
        if has_workflow:
            result["workflow"] = {
                "steps": [
                    {
                        "step": json.loads(name),
                        "state": state,
                    }
                    for name, state in db.execute(
                        "SELECT name, state FROM steps ORDER BY rowid"
                    )
                ]
            }
        return result
    except sqlite3.DatabaseError as exc:
        raise ExecutionError("journal_invalid", "Journal is not readable") from exc
    finally:
        db.close()


def reconcile_journal(path: str | Path, scope: Sequence[str]) -> str | None:
    """Let one interrupted step be done again, when its call did not take effect.

    The journal holds a step as started until the run finishes it, and a
    resumed run will not repeat an outcome it cannot know. This is the
    explicit way for a person to say there was no outcome: the approval
    claim the step used is voided, so the next run claims it again, and the
    step is marked pending, so the next run does it.

    The rules are the native engine's. A claim the ledger recorded as
    succeeded is refused, because its effect happened and only a completed
    step records that; a claim that was never finished is voided. That
    includes one recorded as failed, which the native engine leaves alone:
    the call raised, so it did not succeed, and a step left pending with a
    failed claim could never claim it again.
    A journal kept before steps recorded their action has its claim found
    by the digest its tool, step and arguments make; when the plan has
    claims and none of them matches, the step is left started, since which
    claim it used cannot be told.

    Returns the tool whose claim was voided, or None when there was none.
    """

    parts = list(scope)
    if not parts or any(not part for part in parts):
        raise ExecutionError(
            "reconcile", "A step name needs a name between its slashes"
        )
    journal = Path(path)
    if not journal.exists():
        raise ExecutionError("journal_invalid", f"No run journal at {journal}")
    name = json.dumps(parts)
    ledger = ApprovalLedger(str(journal) + ".approvals.sqlite")
    with _journal_lock(journal):
        db: sqlite3.Connection | None = None
        try:
            db = sqlite3.connect(journal)
            db.execute("PRAGMA synchronous=FULL")
            row = db.execute(
                "SELECT state, payload FROM steps WHERE name=?", (name,)
            ).fetchone()
            if row is None:
                raise ExecutionError(
                    "reconcile",
                    f"Journal {journal} has no step {'/'.join(parts)}",
                )
            state, raw = row
            if state != "started":
                raise ExecutionError(
                    "reconcile",
                    f"Step {'/'.join(parts)} is {state}, not started; "
                    "there is nothing to reconcile",
                )
            plan = db.execute("SELECT hash FROM plan WHERE id=1").fetchone()
            if plan is None:
                raise ExecutionError("journal_invalid", "Journal contains no run plan")
            try:
                payload = json.loads(raw)
            except (TypeError, ValueError) as exc:
                raise ExecutionError(
                    "journal_invalid", "The started step is not readable"
                ) from exc
            if not isinstance(payload, dict):
                payload = {}
            action = payload.get("action")
            tool = payload.get("tool")
            if not isinstance(tool, str):
                tool = ""
            arguments = payload.get("arguments")
            if not isinstance(action, str) or not action:
                # A journal kept before the action was saved with the step
                # leaves only the arguments: find the claim by the digest
                # such a step makes, so the next run does not find its
                # approval already used.
                action, tool = "", ""
                claims = ledger.entries()
                if claims:
                    plan_claims = [
                        claim for claim in claims if claim["plan_hash"] == plan[0]
                    ]
                    matches = (
                        [
                            claim
                            for claim in plan_claims
                            if claim["action_hash"]
                            == action_hash(
                                plan[0],
                                json.dumps([*parts, claim["tool"]]),
                                arguments,
                            )
                        ]
                        if isinstance(arguments, dict)
                        else []
                    )
                    if matches:
                        action = matches[0]["action_hash"]
                        tool = matches[0]["tool"]
                    elif plan_claims:
                        raise ExecutionError(
                            "reconcile",
                            f"Step {'/'.join(parts)} was started by a run that "
                            "did not record its action, and no claim in "
                            f"{ledger.path} matches it; it is left started, "
                            "since which claim it used cannot be told",
                        )
            voided = None
            if action:
                claim_state = ledger.state(action)
                if claim_state == "succeeded":
                    raise ExecutionError(
                        "reconcile",
                        f"The approval for {tool or 'this action'} already "
                        "succeeded; its effect happened, so the step cannot "
                        "be made runnable again",
                    )
                if claim_state in ("claimed", "failed"):
                    ledger.void(action)
                    voided = tool or "the action"
            with db:
                db.execute(
                    "UPDATE steps SET state='pending', payload=? WHERE name=?",
                    (json.dumps({"reconciled": True}), name),
                )
            return voided
        except sqlite3.DatabaseError as exc:
            raise ExecutionError("journal_invalid", "Journal is not readable") from exc
        finally:
            if db is not None:
                db.close()
