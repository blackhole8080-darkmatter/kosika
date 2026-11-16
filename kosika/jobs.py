"""A run that outlives the thing that asked for it.

The coder and every other agent run today inside a window: a thread in the
app, or a loop in a benchmark, both of which end when the client does. That
is fine on a desk and useless for the thing this project is for -- an agent
working for hours, or on another machine, while nobody holds a connection
open.

So a job is a record, a process, and a small store:

1. ``start`` writes a record and starts a worker with no controlling
   terminal, so killing the client, closing the laptop lid or losing the
   network does not stop the run.
2. The worker is an ordinary Kosika app run: it builds ``App``, starts the
   agent, and answers each approval the run reaches from the policy the
   record carries. A policy is authority written down before the run, not
   a yes given during it -- which is exactly what a run nobody is watching
   needs, and exactly what makes it dangerous enough to keep small.
3. Every state change is written to sqlite as it happens, so ``status`` can
   be asked from any process, ``result`` can be read afterwards, and a
   worker that dies leaves a record that says so rather than a silence.

What a policy may say, and nothing more:

    "*"              everything the run asks for
    "write_file"     that tool, by name
    "files:write"    any tool whose source is ``system "files"`` and whose
                     operation is ``write``
    "shell:python"   the same for a program the run may start

An empty policy answers no to everything, which is the default. A planner's
whole list of changes is one question, and it is answered yes only when
every step in it is allowed: a plan is not a way to smuggle in a step the
policy never named.

The record is deliberately not a remote-execution protocol yet. It is the
shape one would carry: what to run, in which folder, with which grants,
under which policy, against which model. Two machines that agree on this
record can run the same job; agreeing on it is the next piece of work.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

#: The folder of Kosika itself, put on a worker's path so it can start.
REPO = Path(__file__).resolve().parent.parent
#: Where jobs are kept unless the caller names a store.
DEFAULT_STORE = Path(".kosika") / "jobs.sqlite"
#: A job that ended in one of these will never move again.
FINISHED = ("done", "failed", "refused", "cancelled")
#: Seconds a caller waits between looks at a job.
POLL_SECONDS = 0.2


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class JobRecord:
    """One run, as it is written down.

    Everything needed to run it again is here, and nothing that cannot be
    written down: a model key is found in the worker's environment, never
    stored beside the job.
    """

    id: str
    agent: str
    root: str
    body: dict[str, Any]
    model: str = ""
    model_url: str = ""
    protocol: str = "openai"
    allow_folder: str = ""
    allow_shell: bool = False
    policy: tuple[str, ...] = ()
    state: str = "queued"
    seconds: float = 0.0
    result: Any = None
    text: str = ""
    error: str = ""
    trace: str = ""
    pid: int = 0
    created: str = field(default_factory=_now)
    updated: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "agent": self.agent,
            "root": self.root,
            "body": self.body,
            "model": self.model,
            "model_url": self.model_url,
            "protocol": self.protocol,
            "allow_folder": self.allow_folder,
            "allow_shell": self.allow_shell,
            "policy": list(self.policy),
            "state": self.state,
            "seconds": self.seconds,
            "result": self.result,
            "text": self.text,
            "error": self.error,
            "trace": self.trace,
            "pid": self.pid,
            "created": self.created,
            "updated": self.updated,
        }


def policy_allows(policy: Sequence[str], request: Mapping[str, Any]) -> bool:
    """Whether a written policy answers yes to one approval request.

    A request for a planner's whole list is answered yes only when every
    step of it is allowed, so a policy cannot be widened by asking once for
    many things.
    """

    if request.get("tool") == "plan":
        steps = request.get("plan") or []
        return bool(steps) and all(policy_allows(policy, step) for step in steps)
    rules = [rule.strip() for rule in policy if str(rule).strip()]
    if "*" in rules:
        return True
    tool = str(request.get("tool") or "")
    kind = str(request.get("kind") or "")
    operation = str(request.get("operation") or "")
    short_kind = kind.split(":")[-1] if kind else ""
    for rule in rules:
        if rule == tool or (short_kind and rule == short_kind):
            return True
        if ":" in rule:
            want_kind, _, want_operation = rule.partition(":")
            if want_kind.strip() != short_kind:
                continue
            if not want_operation.strip() or want_operation.strip() == operation:
                return True
    return False


class JobStore:
    """A sqlite file holding jobs, written by whoever runs them.

    Each operation opens its own connection: a worker, a person asking for
    the status, and a second worker may all touch the file at once, and
    sqlite's own locking is the whole concurrency story here on purpose.
    """

    _COLUMNS = (
        "agent",
        "root",
        "body",
        "model",
        "model_url",
        "protocol",
        "allow_folder",
        "allow_shell",
        "policy",
        "state",
        "seconds",
        "result",
        "text",
        "error",
        "trace",
        "pid",
        "updated",
        "answer",
    )

    def __init__(self, path: Path | str = DEFAULT_STORE) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    created TEXT NOT NULL,
                    updated TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    root TEXT NOT NULL,
                    body TEXT NOT NULL,
                    model TEXT NOT NULL DEFAULT '',
                    model_url TEXT NOT NULL DEFAULT '',
                    protocol TEXT NOT NULL DEFAULT 'openai',
                    allow_folder TEXT NOT NULL DEFAULT '',
                    allow_shell INTEGER NOT NULL DEFAULT 0,
                    policy TEXT NOT NULL DEFAULT '[]',
                    state TEXT NOT NULL,
                    seconds REAL NOT NULL DEFAULT 0,
                    result TEXT,
                    text TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    trace TEXT NOT NULL DEFAULT '',
                    pid INTEGER NOT NULL DEFAULT 0,
                    answer INTEGER
                )
                """
            )

    def _db(self) -> Any:
        import contextlib

        @contextlib.contextmanager
        def opened() -> Any:
            db = sqlite3.connect(self.path, timeout=30)
            try:
                yield db
                db.commit()
            finally:
                db.close()

        return opened()

    def add(self, record: JobRecord) -> None:
        with self._db() as db:
            db.execute(
                "INSERT INTO jobs (id, created, updated, agent, root, body, model,"
                " model_url, protocol, allow_folder, allow_shell, policy, state)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.created,
                    record.updated,
                    record.agent,
                    record.root,
                    json.dumps(record.body),
                    record.model,
                    record.model_url,
                    record.protocol,
                    record.allow_folder,
                    int(record.allow_shell),
                    json.dumps(list(record.policy)),
                    record.state,
                ),
            )

    def get(self, job_id: str) -> JobRecord | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            names = [item[0] for item in db.execute("SELECT * FROM jobs").description]
        if row is None:
            return None
        return _record(dict(zip(names, row, strict=False)))

    def recent(self, limit: int = 20) -> list[JobRecord]:
        with self._db() as db:
            rows = db.execute(
                "SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)
            ).fetchall()
            names = [item[0] for item in db.execute("SELECT * FROM jobs").description]
        return [_record(dict(zip(names, row, strict=False))) for row in rows]

    def update(self, job_id: str, **fields: Any) -> None:
        wanted = {key: value for key, value in fields.items() if key in self._COLUMNS}
        if not wanted:
            return
        for key in ("body", "policy", "result"):
            if key in wanted:
                wanted[key] = json.dumps(wanted[key])
        if "allow_shell" in wanted:
            wanted["allow_shell"] = int(bool(wanted["allow_shell"]))
        wanted["updated"] = _now()
        columns = ", ".join(f"{key} = ?" for key in wanted)
        with self._db() as db:
            db.execute(
                f"UPDATE jobs SET {columns} WHERE id = ?",  # noqa: S608 - fixed names
                (*wanted.values(), job_id),
            )

    def answer(self, job_id: str, allow: bool) -> bool:
        """Answer the question a running job is waiting on, from anywhere."""

        with self._db() as db:
            changed = db.execute(
                "UPDATE jobs SET answer = ? WHERE id = ? AND state = 'waiting'"
                " AND answer IS NULL",
                (int(bool(allow)), job_id),
            ).rowcount
        return bool(changed)

    def take_answer(self, job_id: str) -> bool | None:
        """Read an answer given from elsewhere once, and clear it."""

        with self._db() as db:
            row = db.execute("SELECT answer FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None or row[0] is None:
                return None
            db.execute("UPDATE jobs SET answer = NULL WHERE id = ?", (job_id,))
        return bool(row[0])

    def request_cancel(self, job_id: str) -> bool:
        record = self.get(job_id)
        if record is None:
            return False
        if record.state in FINISHED:
            return False
        self.update(job_id, state="cancelling")
        return True

    def cancelled(self, job_id: str) -> bool:
        record = self.get(job_id)
        return record is not None and record.state == "cancelling"

    def finish(
        self,
        job_id: str,
        state: str,
        *,
        seconds: float = 0.0,
        result: Any = None,
        text: str = "",
        error: str = "",
        trace: str = "",
    ) -> None:
        self.update(
            job_id,
            state=state,
            seconds=seconds,
            result=result,
            text=text,
            error=error,
            trace=trace,
        )


def _record(row: Mapping[str, Any]) -> JobRecord:
    """A database row as a record: JSON columns read back into Python."""

    def decoded(value: Any, default: Any) -> Any:
        if value is None or value == "":
            return default
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return default

    return JobRecord(
        id=str(row["id"]),
        agent=str(row["agent"]),
        root=str(row["root"]),
        body=decoded(row["body"], {}),
        model=str(row["model"] or ""),
        model_url=str(row["model_url"] or ""),
        protocol=str(row["protocol"] or "openai"),
        allow_folder=str(row["allow_folder"] or ""),
        allow_shell=bool(row["allow_shell"]),
        policy=tuple(decoded(row["policy"], [])),
        state=str(row["state"]),
        seconds=float(row["seconds"] or 0.0),
        result=decoded(row["result"], None),
        text=str(row["text"] or ""),
        error=str(row["error"] or ""),
        trace=str(row["trace"] or ""),
        pid=int(row["pid"] or 0),
        created=str(row["created"]),
        updated=str(row["updated"]),
    )


def binder_for(record: JobRecord) -> Callable[[Any], dict[str, Any]]:
    """How a worker gives the program its models, from the record alone.

    With no model named the program may still run, if it needs none; naming
    one puts every declared model on the endpoint the record names. The key
    is read from the worker's own environment, so a job file handed to a
    person does not hand over the key with it.
    """

    def binder(program: Any) -> dict[str, Any]:
        if not record.model:
            return {}
        from .model import OpenAICompatibleProvider

        url = record.model_url or "http://localhost:11434"
        key = os.environ.get("KOSIKA_MODEL_API_KEY")
        return {
            model.name: OpenAICompatibleProvider(
                url,
                record.model,
                api_key=key,
                protocol=record.protocol,
                timeout=3600.0,
            )
            for model in program.models
            if model.provider is None
        }

    return binder


def run_record(
    store: JobStore,
    record: JobRecord,
    *,
    binder: Callable[[Any], dict[str, Any]] | None = None,
    poll: float = POLL_SECONDS,
) -> JobRecord:
    """Run one job to its end, answering its approvals from its policy.

    This is the worker's whole body, kept separate from the process that
    starts it so a test can run a job without detaching anything.
    """

    from .app import App

    app = App(
        Path(record.root),
        bind_models=binder or binder_for(record),
        model_label=record.model,
        allow_folder=Path(record.allow_folder) if record.allow_folder else None,
        allow_shell=record.allow_shell,
        approved_by=f"job:{record.id}",
    )
    store.update(record.id, state="running", pid=os.getpid())
    job = app.start(record.agent, record.body)
    while job.state in ("running", "waiting"):
        if store.cancelled(record.id):
            if job.state == "waiting":
                app.decide(job.id, False)
            store.finish(
                record.id,
                "cancelled",
                seconds=job.seconds,
                text="Cancelled before it finished.",
                trace=str(job.trace),
            )
            return replace(record, state="cancelled")
        if job.state == "waiting":
            answered = store.take_answer(record.id)
            allow = (
                answered
                if answered is not None
                else policy_allows(record.policy, job.request or {})
            )
            app.decide(job.id, allow)
        time.sleep(poll)
    state = job.state if job.state in FINISHED else "failed"
    store.finish(
        record.id,
        state,
        seconds=job.seconds,
        result=job.result,
        text=job.text,
        error=job.error,
        trace=str(job.trace),
    )
    return replace(
        record,
        state=state,
        seconds=job.seconds,
        result=job.result,
        text=job.text,
        error=job.error,
        trace=str(job.trace),
    )


def _detached() -> dict[str, Any]:
    """How to start a process that does not end when its caller does."""

    if os.name == "nt":
        return {
            "creationflags": getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        }
    return {"start_new_session": True}


def start(
    store: JobStore,
    *,
    root: Path,
    agent: str,
    text: str | None = None,
    inputs: Mapping[str, Any] | None = None,
    allow_folder: Path | None = None,
    allow_shell: bool = False,
    policy: Sequence[str] = (),
    model: str = "",
    model_url: str = "",
    protocol: str = "openai",
    python: str | None = None,
) -> JobRecord:
    """Write a job down and start the worker that will run it, then return.

    It returns before the run has done anything: what comes back is the
    record's id and the state it is in, which is the point.
    """

    if (text is None) == (inputs is None):
        raise ValueError("Give the run either text or inputs, not both or neither")
    body: dict[str, Any] = {"text": text} if text is not None else dict(inputs or {})
    record = JobRecord(
        id=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-")
        + secrets.token_hex(3),
        agent=agent,
        root=str(Path(root).resolve()),
        body=body,
        model=model,
        model_url=model_url,
        protocol=protocol,
        allow_folder=str(Path(allow_folder).resolve()) if allow_folder else "",
        allow_shell=allow_shell,
        policy=tuple(policy),
    )
    store.add(record)
    logs = store.path.parent / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f"{record.id}.log"
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(REPO), environment.get("PYTHONPATH", "")]
    ).strip(os.pathsep)
    command = [
        python or sys.executable,
        "-m",
        "kosika.jobs",
        "_work",
        record.id,
        "--store",
        str(store.path),
    ]
    with log.open("ab") as out:
        process = subprocess.Popen(  # noqa: S603 - an argv this module built
            command,
            cwd=record.root,
            stdout=out,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            env=environment,
            **_detached(),
        )
    store.update(record.id, pid=process.pid, updated=_now())
    return replace(record, pid=process.pid)


def wait(
    store: JobStore, job_id: str, *, timeout: float = 300.0, poll: float = POLL_SECONDS
) -> JobRecord:
    """Wait for a job to end, or give back the record as it stands."""

    deadline = time.monotonic() + timeout
    while True:
        record = store.get(job_id)
        if record is None:
            raise ValueError(f"No job {job_id!r} in {store.path}")
        if record.state in FINISHED or time.monotonic() >= deadline:
            return record
        time.sleep(poll)


def _work(args: argparse.Namespace) -> int:
    """The worker: load the record and run it. Never prints a secret."""

    store = JobStore(Path(args.store))
    record = store.get(args.job)
    if record is None:
        print(f"no job {args.job!r}", file=sys.stderr)
        return 2
    finished = run_record(store, record)
    print(f"{finished.state}: {finished.id}")
    return 0 if finished.state == "done" else 1


def _describe(record: JobRecord) -> str:
    """One job as a few lines a person reads."""

    lines = [
        f"{record.id}  {record.state}  {record.agent}",
        f"  model   : {record.model or 'none'}",
        f"  folder  : {record.allow_folder or record.root}",
        f"  policy  : {', '.join(record.policy) or 'nothing (every action refused)'}",
        f"  created : {record.created}",
    ]
    if record.state in FINISHED:
        lines.append(f"  seconds : {record.seconds}")
    if record.trace:
        lines.append(f"  trace   : {record.trace}")
    if record.error:
        lines.append(f"  error   : {record.error}")
    if record.text:
        lines.append("  said    : " + record.text.strip().splitlines()[0][:200])
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kosika-jobs",
        description="Runs that outlive the thing that asked for them.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    started = commands.add_parser("start", help="Start a job and return at once.")
    started.add_argument("root", type=Path, help="The folder of agents.")
    started.add_argument("--agent", required=True, help="The agent, such as coder/main.kos.")
    started.add_argument("--text", help="What it is asked, as one message.")
    started.add_argument("--input", type=Path, help="A JSON file of inputs instead.")
    started.add_argument("--model", default="", help="The model the run asks.")
    started.add_argument("--model-url", default="", help="Its endpoint.")
    started.add_argument(
        "--protocol", choices=("openai", "ollama"), default="openai"
    )
    started.add_argument("--allow-folder", type=Path, help="The folder it may work in.")
    started.add_argument(
        "--allow-shell", action="store_true", help="Let it start programs."
    )
    started.add_argument(
        "--allow",
        action="append",
        default=[],
        help="A policy rule: a tool name, files:write, shell:python, or *. Repeatable.",
    )
    started.add_argument("--store", type=Path, default=DEFAULT_STORE)
    started.add_argument("--json", action="store_true", help="Machine-readable job.")

    listed = commands.add_parser("list", help="The jobs this store holds.")
    listed.add_argument("--store", type=Path, default=DEFAULT_STORE)
    listed.add_argument("--limit", type=int, default=20)
    listed.add_argument("--json", action="store_true")

    status = commands.add_parser("status", help="Where one job stands.")
    status.add_argument("job")
    status.add_argument("--store", type=Path, default=DEFAULT_STORE)
    status.add_argument("--json", action="store_true")

    result = commands.add_parser("result", help="What a job produced.")
    result.add_argument("job")
    result.add_argument("--store", type=Path, default=DEFAULT_STORE)
    result.add_argument("--json", action="store_true")

    answered = commands.add_parser(
        "answer", help="Answer the action a waiting job asked about."
    )
    answered.add_argument("job")
    answered.add_argument("--store", type=Path, default=DEFAULT_STORE)
    group = answered.add_mutually_exclusive_group(required=True)
    group.add_argument("--yes", action="store_true")
    group.add_argument("--no", action="store_true")

    cancelled = commands.add_parser(
        "cancel", help="Ask a job to stop at its next step."
    )
    cancelled.add_argument("job")
    cancelled.add_argument("--store", type=Path, default=DEFAULT_STORE)

    worker = commands.add_parser("_work", help=argparse.SUPPRESS)
    worker.add_argument("job")
    worker.add_argument("--store", type=Path, required=True)

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "_work":
        return _work(args)
    store = JobStore(args.store)
    if args.command == "start":
        inputs = None
        if args.input is not None:
            inputs = json.loads(args.input.read_text(encoding="utf-8"))
        try:
            record = start(
                store,
                root=args.root,
                agent=args.agent,
                text=args.text,
                inputs=inputs,
                allow_folder=args.allow_folder,
                allow_shell=args.allow_shell,
                policy=args.allow,
                model=args.model,
                model_url=args.model_url,
                protocol=args.protocol,
            )
        except ValueError as exc:
            print(f"Not started: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(record.to_dict(), indent=2) if args.json else _describe(record))
        return 0
    if args.command == "list":
        records = store.recent(args.limit)
        if args.json:
            print(json.dumps([item.to_dict() for item in records], indent=2))
        else:
            print(
                "\n".join(
                    f"{item.id}  {item.state:10} {item.agent}" for item in records
                )
                or "No jobs."
            )
        return 0
    record = store.get(args.job)
    if record is None:
        print(f"No job {args.job!r} in {store.path}", file=sys.stderr)
        return 2
    if args.command == "status":
        print(json.dumps(record.to_dict(), indent=2) if args.json else _describe(record))
        return 0
    if args.command == "result":
        if record.state not in FINISHED:
            print(
                f"{record.id} is {record.state}, so it has no result yet.",
                file=sys.stderr,
            )
            return 2
        payload = {
            "id": record.id,
            "state": record.state,
            "result": record.result,
            "text": record.text,
            "error": record.error,
            "trace": record.trace,
            "seconds": record.seconds,
        }
        print(json.dumps(payload, indent=2) if args.json else record.text or record.error)
        return 0 if record.state == "done" else 1
    if args.command == "answer":
        changed = store.answer(record.id, allow=args.yes)
        if not changed:
            print(
                f"{record.id} is not waiting for an answer.", file=sys.stderr
            )
            return 2
        print(f"{record.id}: {'yes' if args.yes else 'no'}")
        return 0
    if args.command == "cancel":
        if not store.request_cancel(record.id):
            print(f"{record.id} is {record.state} and cannot be cancelled.", file=sys.stderr)
            return 2
        print(f"{record.id}: asked to stop")
        return 0
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    sys.exit(main())
