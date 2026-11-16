"""A swarm of Kosika agents improving Kosika in the background.

`kosika selfdev` does one change at a time in one tree: it surveys the work the
tree itself names, asks a model for a patch, runs the gate, and keeps the patch
only if everything passes. That is the right shape and the wrong number: one
agent, one tree, one change at a time.

This puts several of those side by side without letting them collide:

* **one board** — every task the tree names, with who is on it and how it
  ended. A task is claimed on the board before any model is asked, so two
  agents cannot spend the night doing the same work twice.
* **one tree each** — every worker acts in its own git worktree, so a bad patch
  in one cannot touch the files another is reading, and the real tree is never
  half-changed while you use it.
* **one gate each** — the check is the same one selfdev already runs; a worker
  that fails leaves nothing behind but a line on the board.
* **patches, not commits** — work that passes is kept as a patch file beside
  the board. Landing it in the real tree is a separate, deliberate act; a swarm
  working all night must not be able to commit its own mistakes.

Agents are given *kinds* of work rather than individual tasks, so the split
needs no negotiation: worker one takes the roadmap, worker two the markers, and
so on, and a worker whose kind runs dry borrows the next kind with work left.

The model is Kosika's own: run the virtual model router and point every worker
at it (`--base-url`), and each patch is proposed by the model Kosika ships.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

#: Where the board and the patches live, inside the tree being developed.
STATE = Path(".cache") / "develop"
#: How long one worker's attempt may take before it is counted as failed.
ATTEMPT_TIMEOUT = 1800.0


class DevelopError(RuntimeError):
    """Something the swarm cannot do, said plainly enough to act on."""


def _name(task_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", task_id)[:120] or "task"


class Board:
    """What the tree has asked for, and what the agents did about it.

    Kept as JSON so a run that is stopped can be read by eye, picked up again
    tomorrow, and shown in Studio without anyone parsing a log.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self.tasks: list[dict[str, Any]] = []
        self.load()

    # -- reading and writing -------------------------------------------------
    def load(self) -> None:
        if not self.path.is_file():
            return
        try:
            said = json.loads(self.path.read_text(encoding="utf-8"))
            self.tasks = list(said.get("tasks") or [])
        except (OSError, ValueError):
            # A half-written board is not worth dying for: the survey will
            # name the work again.
            self.tasks = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        said = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "tasks": self.tasks}
        writing = self.path.with_suffix(".writing")
        writing.write_text(json.dumps(said, indent=1), encoding="utf-8")
        writing.replace(self.path)

    def refresh(self, found: list[Any]) -> int:
        """Add the work the tree names now; leave what is already settled."""

        with self._lock:
            known = {task["id"] for task in self.tasks}
            fresh = 0
            for task in found:
                if task.id in known:
                    continue
                self.tasks.append(
                    {
                        "id": task.id,
                        "kind": task.kind,
                        "title": task.title,
                        "path": task.path,
                        "line": task.line,
                        "status": "open",
                        "worker": "",
                        "at": "",
                        "patch": "",
                        "note": "",
                    }
                )
                fresh += 1
            self.save()
            return fresh

    # -- the queue -----------------------------------------------------------
    def open_by_kind(self) -> dict[str, list[dict[str, Any]]]:
        with self._lock:
            kinds: dict[str, list[dict[str, Any]]] = {}
            for task in self.tasks:
                if task["status"] == "open":
                    kinds.setdefault(task["kind"], []).append(task)
            return kinds

    def claim(self, worker: str, kinds: list[str]) -> dict[str, Any] | None:
        """Take the next task of the first kind this worker may do.

        Claiming happens here, under a lock, before any model is asked: that
        is what stops two workers doing the same task twice.
        """

        with self._lock:
            for kind in kinds:
                for task in self.tasks:
                    if task["kind"] != kind or task["status"] != "open":
                        continue
                    task["status"] = "working"
                    task["worker"] = worker
                    task["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    self.save()
                    return dict(task)
            return None

    def settle(
        self,
        task_id: str,
        status: str,
        *,
        patch: str = "",
        note: str = "",
        worker: str = "",
    ) -> None:
        with self._lock:
            for task in self.tasks:
                if task["id"] != task_id:
                    continue
                task["status"] = status
                task["patch"] = patch
                task["note"] = note
                task["worker"] = worker or task.get("worker", "")
                task["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self.save()

    def summary(self) -> dict[str, Any]:
        with self._lock:
            counted: dict[str, int] = {}
            for task in self.tasks:
                counted[task["status"]] = counted.get(task["status"], 0) + 1
            return {"board": str(self.path), "tasks": len(self.tasks), "by_status": counted}

    def kinds(self) -> list[str]:
        return sorted({task["kind"] for task in self.tasks})


class Runner(Protocol):
    """What the swarm needs from the machine: git, and the self-dev loop."""

    def git(self, arguments: list[str], where: Path) -> tuple[int, str, str]: ...

    def selfdev(
        self, tree: Path, options: dict[str, Any]
    ) -> tuple[int, str, str]: ...


class LocalRunner:
    """The real git and the real self-dev loop, as ordinary processes."""

    def __init__(self, timeout: float = ATTEMPT_TIMEOUT) -> None:
        self.timeout = timeout

    def git(self, arguments: list[str], where: Path) -> tuple[int, str, str]:
        done = subprocess.run(
            ["git", *arguments],
            cwd=str(where),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        return done.returncode, done.stdout or "", done.stderr or ""

    def selfdev(self, tree: Path, options: dict[str, Any]) -> tuple[int, str, str]:
        command = [
            sys.executable,
            "-m",
            "kosika.cli",
            "selfdev",
            "run",
            "--root",
            str(tree),
            "--cycles",
            "1",
            "--kind",
            str(options["kind"]),
            "--format",
            "json",
            "--state",
            str(Path(tree) / STATE / "ledger.json"),
        ]
        if options.get("model"):
            command += ["--model", str(options["model"])]
        if options.get("base_url"):
            command += [
                "--base-url",
                str(options["base_url"]),
                "--protocol",
                str(options.get("protocol") or "openai"),
            ]
        for gate in options.get("gates") or ():
            command += ["--gate", str(gate)]
        environment = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
        done = subprocess.run(
            command,
            cwd=str(tree),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self.timeout,
            env=environment,
        )
        return done.returncode, done.stdout or "", done.stderr or ""


def _why(said: str, error: str) -> str:
    """Why an attempt came to nothing, in the self-dev loop's own words.

    Its summary is JSON, so the last line of output is a brace and says
    nothing; the reason is one of the fields, or the last thing it printed.
    """

    start = said.find("{")
    if start >= 0:
        try:
            summary = json.loads(said[start:])
        except ValueError:
            summary = {}
        for key in ("stopped", "reason", "error", "refused"):
            if summary.get(key):
                return str(summary[key])[:300]
    lines = [line.strip() for line in (error or said).splitlines() if line.strip()]
    return (lines[-1] if lines else "nothing was kept")[:300]


def _kept(said: str) -> int:
    """How many changes the self-dev loop kept, from its own JSON summary."""

    start = said.find("{")
    if start < 0:
        return 0
    try:
        summary = json.loads(said[start:])
    except ValueError:
        return 0
    return int(summary.get("kept") or 0)


@dataclass
class Attempt:
    worker: str
    task: dict[str, Any]
    status: str
    note: str = ""
    patch: str = ""


@dataclass
class Swarm:
    """Several workers, one board, one tree each."""

    root: Path
    board: Board
    runner: Runner
    model: str = "kosika-virtual"
    base_url: str = ""
    protocol: str = "openai"
    gates: list[str] = field(default_factory=list)
    say: Callable[[str], None] = print
    done: list[Attempt] = field(default_factory=list)

    def work_once(self, worker: str, kinds: list[str]) -> Attempt | None:
        task = self.board.claim(worker, kinds)
        if task is None:
            return None
        tree = self.root / STATE / "workers" / _name(worker)
        patches = self.board.path.parent / "patches"
        patches.mkdir(parents=True, exist_ok=True)
        self.say(f"  {worker} takes {task['id']} ({task['kind']})")
        try:
            code, _, error = self.runner.git(["rev-parse", "--show-toplevel"], self.root)
            if code != 0:
                raise DevelopError(f"{self.root} is not a git tree: {error.strip()[:200]}")
            if tree.exists():
                self.runner.git(["worktree", "remove", "--force", str(tree)], self.root)
            code, _, error = self.runner.git(
                ["worktree", "add", "--detach", str(tree), "HEAD"], self.root
            )
            if code != 0:
                raise DevelopError(f"no worktree for {worker}: {error.strip()[:200]}")
            code, said, error = self.runner.selfdev(
                tree,
                {
                    "kind": task["kind"],
                    "model": self.model,
                    "base_url": self.base_url,
                    "protocol": self.protocol,
                    "gates": self.gates,
                },
            )
            _, diff, _ = self.runner.git(["diff", "--binary", "HEAD"], tree)
            kept = _kept(said)
            if code == 0 and kept > 0 and diff.strip():
                name = _name(str(task["id"])) + ".patch"
                (patches / name).write_text(diff, encoding="utf-8")
                self.board.settle(
                    task["id"], "green", patch=str(patches / name), note=f"kept {kept}", worker=worker
                )
                attempt = Attempt(worker, task, "green", f"kept {kept}", str(patches / name))
            else:
                why = _why(said, error)
                self.board.settle(task["id"], "red", note=why, worker=worker)
                attempt = Attempt(worker, task, "red", why)
        except (DevelopError, OSError, subprocess.SubprocessError) as trouble:
            self.board.settle(task["id"], "red", note=str(trouble)[:300], worker=worker)
            attempt = Attempt(worker, task, "red", str(trouble)[:300])
        finally:
            if tree.exists():
                self.runner.git(["worktree", "remove", "--force", str(tree)], self.root)
        self.done.append(attempt)
        return attempt

    def run(
        self,
        *,
        agents: int = 2,
        limit: int | None = None,
        seconds: float | None = None,
        only_kinds: list[str] | None = None,
    ) -> dict[str, Any]:
        """Work through the board with this many agents, then say what happened."""

        # A worker's tree has no submodule content, so what is inside one
        # cannot reach its patch and is not worth stopping for.
        code, dirty, error = self.runner.git(
            ["status", "--porcelain", "--ignore-submodules=all"], self.root
        )
        if code != 0:
            raise DevelopError(f"{self.root} cannot be read by git: {error.strip()[:200]}")
        # Files git is not tracking cannot change a patch taken against HEAD,
        # so only edits to tracked files are refused.
        changed = [
            line
            for line in dirty.splitlines()
            if line.strip()
            and not line.startswith("??")
            # " m name" is a submodule with changes inside it, and " ? name"
            # is untracked content there: neither is a change to this tree.
            and line[1:2] not in ("m", "?")
        ]
        if changed:
            # A worker's patch is taken against HEAD. Left-over changes would
            # either be lost or refuse to apply later, so the swarm says so
            # instead of producing patches nobody can use.
            # "XY path": strip the two status letters and the space after them.
            examples = ", ".join(line[3:].strip() for line in changed[:3])
            raise DevelopError(
                "The tree has unsaved changes, and agents work from a clean HEAD so "
                f"their patches apply: commit or stash first ({len(changed)} file(s), "
                f"such as {examples})."
            )
        kinds = [kind for kind in self.board.kinds() if not only_kinds or kind in only_kinds]
        if not kinds:
            return {
                **self.board.summary(),
                "attempts": 0,
                "stopped": "there is no work of that kind on the board",
            }
        deadline = time.monotonic() + seconds if seconds else None
        # Each kind belongs to exactly one worker, so the split needs no talk.
        share = {index: [kinds[position] for position in range(index, len(kinds), agents)] for index in range(agents)}
        finished = [0]
        lock = threading.Lock()

        def worker(index: int) -> None:
            while True:
                if deadline is not None and time.monotonic() > deadline:
                    return
                with lock:
                    # The count is taken before the claim, so three workers
                    # racing cannot each be the one that goes over the limit.
                    if limit is not None and finished[0] >= limit:
                        return
                    finished[0] += 1
                attempt = self.work_once(f"worker-{index + 1}", share[index] or kinds)
                if attempt is None:
                    with lock:
                        finished[0] -= 1  # nothing was attempted, so nothing counts
                    return

        with ThreadPoolExecutor(max_workers=max(1, agents)) as pool:
            for future in [pool.submit(worker, index) for index in range(max(1, agents))]:
                future.result()
        summary = {
            **self.board.summary(),
            "attempts": len(self.done),
            "green": [attempt.task["id"] for attempt in self.done if attempt.status == "green"],
            "red": [attempt.task["id"] for attempt in self.done if attempt.status == "red"],
        }
        return summary


def develop(
    root: Path,
    *,
    agents: int = 2,
    limit: int | None = None,
    seconds: float | None = None,
    model: str = "kosika-virtual",
    base_url: str = "",
    protocol: str = "openai",
    gates: list[str] | None = None,
    kinds: list[str] | None = None,
    board_path: Path | None = None,
    runner: Runner | None = None,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Put a swarm on the work this tree names, and report from the board."""

    from . import selfdev

    # Absolute: worker paths are built from this and then handed to processes
    # that run elsewhere, where a relative root would be read twice.
    root = Path(root).resolve()
    board = Board(Path(board_path).resolve() if board_path else root / STATE / "board.json")
    fresh = board.refresh(selfdev.survey(root))
    if fresh:
        say(f"{fresh} new task(s) on the board")
    swarm = Swarm(
        root=root,
        board=board,
        runner=runner or LocalRunner(),
        model=model,
        base_url=base_url,
        protocol=protocol,
        gates=list(gates or []),
        say=say,
    )
    return swarm.run(agents=agents, limit=limit, seconds=seconds, only_kinds=kinds)


def plan(root: Path, board_path: Path | None = None) -> dict[str, Any]:
    """What the board holds now, without asking a model or touching a tree."""

    from . import selfdev

    root = Path(root).resolve()
    board = Board(Path(board_path).resolve() if board_path else root / STATE / "board.json")
    board.refresh(selfdev.survey(root))
    open_by_kind = board.open_by_kind()
    return {
        **board.summary(),
        "open_by_kind": {kind: len(tasks) for kind, tasks in sorted(open_by_kind.items())},
        "next": [
            {"id": tasks[0]["id"], "kind": kind, "title": tasks[0]["title"]}
            for kind, tasks in sorted(open_by_kind.items())
            if tasks
        ],
    }


def quoted(command: str) -> list[str]:
    """A gate or command written the way the shell would read it."""

    return shlex.split(command)
