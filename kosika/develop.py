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
#: How often a working agent says so, against a light that is fresh for 50 s.
HEARTBEAT = 2.0
#: How long a worker waits after the board itself goes wrong.
WAITING = 5.0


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
            return {
                "board": str(self.path),
                "tasks": len(self.tasks),
                "by_status": counted,
            }

    def kinds(self) -> list[str]:
        return sorted({task["kind"] for task in self.tasks})


class Runner(Protocol):
    """What the swarm needs from the machine: git, and the self-dev loop."""

    def git(self, arguments: list[str], where: Path) -> tuple[int, str, str]: ...

    def selfdev(self, tree: Path, options: dict[str, Any]) -> tuple[int, str, str]: ...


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
        for task in options.get("task_ids") or ():
            command += ["--task", str(task)]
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
        environment = {
            **os.environ,
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        }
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


def pointers_folder() -> Path:
    """Where pointer.py looks for the spot each agent's pointer should glide to."""

    return Path(
        os.environ.get("KOSIKA_POINTERS") or (Path.home() / ".kosika" / "pointers")
    )


def _point(name: str, at: float | None = None) -> None:
    """Tell this agent's pointer where to glide.

    The look of the pointer is designed in Kosika (examples/agents/hands/
    cursor.kos); this only says where it belongs right now, which is the same
    place the light gives it.
    """

    import ctypes

    from . import glow

    try:
        screen = ctypes.windll.user32  # noqa: F821 - Windows, where pointers are
        width, height = screen.GetSystemMetrics(0), screen.GetSystemMetrics(1)
    except (AttributeError, OSError):
        return
    tail = name.rsplit("-", 1)[-1]
    lane = int(tail) - 1 if tail.isdigit() else 0
    x, y = glow.pointer_spot(
        name, at or time.time(), width, height, lane=max(0, lane), lanes=3
    )
    place = pointers_folder() / f"{glow.name_of(name)}.json"
    try:
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(json.dumps({"x": x, "y": y}), encoding="utf-8")
    except OSError:  # a screen that cannot be pointed at is not a reason to stop
        return


_viewers: dict[str, subprocess.Popen] = {}
_viewers_lock = threading.Lock()
_watcher: threading.Thread | None = None


def _pointer_tool(root: Path) -> Path:
    return root / "examples" / "agents" / "hands" / "pointer.py"


def ensure_pointers(root: Path, agents: int) -> None:
    """Start a pointer.py for every worker that has not got one running."""

    tool = _pointer_tool(root)
    if not tool.is_file():
        return
    with _viewers_lock:
        for index in range(max(1, agents)):
            name = f"worker-{index + 1}"
            alive = _viewers.get(name)
            if alive is not None and alive.poll() is None:
                continue
            try:
                _viewers[name] = subprocess.Popen(
                    [sys.executable, str(tool), "--name", name],
                    cwd=str(tool.parent),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:  # no pointers is not a reason to stop developing
                continue


def start_pointers(root: Path, agents: int, every: float = 2.0) -> threading.Thread:
    """Watch the viewers for the life of the process, starting them once."""

    global _watcher
    if _watcher is not None and _watcher.is_alive():
        return _watcher

    def watch() -> None:
        while True:
            try:
                ensure_pointers(root, agents)
            except Exception:  # a screen is not worth stopping the swarm for
                pass
            time.sleep(every)

    _watcher = threading.Thread(target=watch, name="pointers", daemon=True)
    _watcher.start()
    return _watcher


def _headline(title: str) -> str:
    """The part of a task's title worth a pointer's label.

    The roadmap's titles carry their whole phase in front of the work ("4.
    Multi-Agent Consensus and Coordination (Phase 3): Implement supervisor
    patterns"), which no label on a screen can hold.
    """

    short = title.rsplit(": ", 1)[-1].strip() or title.strip()
    return short[:60]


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
    #: Land each kept patch at once, so a night of work is in the tree by
    #: morning without anyone clicking. The gate decides; the lock keeps two
    #: workers from committing on top of each other.
    land_kept: bool = False
    gate: str = ""
    landing_lock: threading.Lock = field(default_factory=threading.Lock)

    def _light(self, worker: str, doing: str = "") -> Callable[[], None]:
        """Keep this worker's light on for as long as it is working.

        The glow on the screen is fed by heartbeats, so a worker that says
        nothing looks idle in the middle of an attempt. Returns the stopping
        handle for the caller's `finally`.
        """

        from . import glow

        done = threading.Event()

        def shine() -> bool:
            """True while the screen takes the light, False once it will not."""

            try:
                glow.heartbeat(worker, doing=doing)
                _point(worker)
            except OSError:  # a screen that cannot be lit is not a reason to stop
                return False
            return True

        def beat() -> None:
            while not done.is_set():
                if not shine():
                    return
                done.wait(HEARTBEAT)

        # A home directory this machine will not let us write to must not cost
        # the attempt: the light is decoration, the work is the point.
        shine()
        thread = threading.Thread(target=beat, name=f"light-{worker}", daemon=True)
        thread.start()

        def stop() -> None:
            done.set()
            thread.join(timeout=2)
            try:
                glow.stopped(worker)
            except OSError:
                return

        return stop

    def watch_pointers(self, agents: int) -> None:
        """Keep one pointer.py alive for each worker, for the whole run.

        A round of work ends long before the run does, so the viewers are
        watched rather than started and stopped with it. pointer.py shows the
        pointer designed in cursor.kos and hides it when its worker is quiet.
        """

        start_pointers(self.root, agents)

    def _land(self, task: dict[str, Any], worker: str) -> str:
        """Put a kept patch in the tree, or say why it stayed out."""

        with self.landing_lock:
            try:
                land(
                    self.root,
                    str(task["id"]),
                    gate=self.gate or None,
                    runner=self.runner,
                )
            except (DevelopError, OSError, subprocess.SubprocessError) as trouble:
                why = str(trouble)[:300]
                self.say(f"  {worker} kept {task['id']} but could not land it: {why}")
                self.board.settle(
                    task["id"], "green", note=f"waiting: {why}", worker=worker
                )
                return why
            self.say(f"  {worker} landed {task['id']}")
            return ""

    def work_once(self, worker: str, kinds: list[str]) -> Attempt | None:
        """One task, start to finish, with the light on until it ends.

        A worker that dies takes a night's worth of runs with it, so anything
        the attempt can throw is the attempt's own business: the task goes red
        with what happened, and the worker goes back to the board.
        """

        task = self.board.claim(worker, kinds)
        if task is None:
            return None
        # The pointer beside the light says what this agent has taken.
        lit = self._light(worker, doing=_headline(str(task.get("title") or "")))
        try:
            attempt = self._attempt(task, worker)
        except Exception as trouble:  # noqa: BLE001 - one task must not end a night
            why = f"the worker stopped on it: {str(trouble)[:200]}"
            self.board.settle(task["id"], "red", note=why, worker=worker)
            attempt = Attempt(worker, task, "red", why)
        finally:
            lit()
        self.done.append(attempt)
        return attempt

    def _attempt(self, task: dict[str, Any], worker: str) -> Attempt:
        patches = self.board.path.parent / "patches"
        tree = self.root / STATE / "workers" / _name(worker)
        patches.mkdir(parents=True, exist_ok=True)
        self.say(f"  {worker} takes {task['id']} ({task['kind']})")
        try:
            code, _, error = self.runner.git(
                ["rev-parse", "--show-toplevel"], self.root
            )
            if code != 0:
                raise DevelopError(
                    f"{self.root} is not a git tree: {error.strip()[:200]}"
                )
            if tree.exists():
                self.runner.git(["worktree", "remove", "--force", str(tree)], self.root)
            # A tree deleted from under git stays registered, and then refuses
            # to be made again -- every attempt failing in a second. Prune, and
            # ask for the tree to be made regardless.
            self.runner.git(["worktree", "prune"], self.root)
            code, _, error = self.runner.git(
                ["worktree", "add", "--force", "--detach", str(tree), "HEAD"], self.root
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
                    # The task this worker claimed, so two workers never do
                    # the same one: the claim and the work are the same thing.
                    "task_ids": [str(task["id"])],
                },
            )
            _, diff, _ = self.runner.git(["diff", "--binary", "HEAD"], tree)
            kept = _kept(said)
            if code == 0 and kept > 0 and diff.strip():
                name = _name(str(task["id"])) + ".patch"
                # A worker's tree has Windows line endings, a patch that is
                # going to be applied elsewhere must not carry them, or every
                # context line fails to match and the change cannot land.
                (patches / name).write_text(
                    diff.replace("\r\n", "\n"), encoding="utf-8", newline="\n"
                )
                self.board.settle(
                    task["id"],
                    "green",
                    patch=str(patches / name),
                    note=f"kept {kept}",
                    worker=worker,
                )
                attempt = Attempt(
                    worker, task, "green", f"kept {kept}", str(patches / name)
                )
                if self.land_kept:
                    why = self._land(task, worker)
                    attempt.note = (
                        f"kept {kept}" if not why else f"kept, not landed: {why}"
                    )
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
            raise DevelopError(
                f"{self.root} cannot be read by git: {error.strip()[:200]}"
            )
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
        kinds = [
            kind for kind in self.board.kinds() if not only_kinds or kind in only_kinds
        ]
        if not kinds:
            return {
                **self.board.summary(),
                "attempts": 0,
                "stopped": "there is no work of that kind on the board",
            }
        deadline = time.monotonic() + seconds if seconds else None
        # Each kind belongs to exactly one worker, so the split needs no talk.
        share = {
            index: [kinds[position] for position in range(index, len(kinds), agents)]
            for index in range(agents)
        }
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
                try:
                    attempt = self.work_once(
                        f"worker-{index + 1}", share[index] or kinds
                    )
                except Exception as trouble:  # noqa: BLE001 - a night outlasts one mistake
                    # A worker that dies takes a share of the night with it, and
                    # silently: say what happened and go back to the board.
                    self.say(
                        f"  worker-{index + 1} tripped over the board: {str(trouble)[:200]}"
                    )
                    with lock:
                        finished[0] -= 1
                    time.sleep(WAITING)
                    continue
                if attempt is None:
                    with lock:
                        finished[0] -= 1  # nothing was attempted, so nothing counts
                    return

        self.watch_pointers(max(1, agents))
        with ThreadPoolExecutor(max_workers=max(1, agents)) as pool:
            for future in [
                pool.submit(worker, index) for index in range(max(1, agents))
            ]:
                future.result()
        summary = {
            **self.board.summary(),
            "attempts": len(self.done),
            "green": [
                attempt.task["id"] for attempt in self.done if attempt.status == "green"
            ],
            "red": [
                attempt.task["id"] for attempt in self.done if attempt.status == "red"
            ],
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
    land_kept: bool = False,
    gate: str = "",
    board_path: Path | None = None,
    runner: Runner | None = None,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Put a swarm on the work this tree names, and report from the board."""

    from . import selfdev

    # Absolute: worker paths are built from this and then handed to processes
    # that run elsewhere, where a relative root would be read twice.
    root = Path(root).resolve()
    board = Board(
        Path(board_path).resolve() if board_path else root / STATE / "board.json"
    )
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
        land_kept=land_kept,
        gate=gate,
    )
    return swarm.run(agents=agents, limit=limit, seconds=seconds, only_kinds=kinds)


def plan(root: Path, board_path: Path | None = None) -> dict[str, Any]:
    """What the board holds now, without asking a model or touching a tree."""

    from . import selfdev

    root = Path(root).resolve()
    board = Board(
        Path(board_path).resolve() if board_path else root / STATE / "board.json"
    )
    board.refresh(selfdev.survey(root))
    open_by_kind = board.open_by_kind()
    return {
        **board.summary(),
        "open_by_kind": {
            kind: len(tasks) for kind, tasks in sorted(open_by_kind.items())
        },
        "next": [
            {"id": tasks[0]["id"], "kind": kind, "title": tasks[0]["title"]}
            for kind, tasks in sorted(open_by_kind.items())
            if tasks
        ],
    }


def quoted(command: str) -> list[str]:
    """A gate or command written the way the shell would read it."""

    return shlex.split(command)


def view(root: Path, limit: int = 200) -> dict[str, Any]:
    """The board as it stands, for a page to show. Nothing is surveyed here:
    a page that asks twice a second must not read the whole tree twice a
    second."""

    root = Path(root).resolve()
    board = Board(root / STATE / "board.json")
    patches = board.path.parent / "patches"
    landed = [
        task for task in board.tasks if task["status"] == "green" and task["patch"]
    ]
    summary = board.summary()
    return {
        **{key: value for key, value in summary.items() if key != "tasks"},
        "total": summary["tasks"],
        "root": str(root),
        "tasks": board.tasks[:limit],
        "waiting": len(landed),
        "patches": len(list(patches.glob("*.patch"))) if patches.is_dir() else 0,
    }


def land(
    root: Path,
    task_id: str,
    *,
    gate: str | None = None,
    message: str = "",
    runner: Runner | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    """Put a kept patch into the real tree, check it, and commit it.

    This is the one act the swarm is not allowed to take by itself. The patch
    is applied only if it applies cleanly; the gate is run with the change in
    place; a gate that says no puts the patch back out again, so a landing
    either leaves the tree better or leaves it exactly as it was.
    """

    root = Path(root).resolve()
    board = Board(root / STATE / "board.json")
    task = next((item for item in board.tasks if item["id"] == task_id), None)
    if task is None:
        raise DevelopError(f"no task {task_id!r} on the board")
    if task["status"] != "green" or not task["patch"]:
        raise DevelopError("that task has no kept patch to land")
    patch = Path(task["patch"])
    if not patch.is_absolute():
        patch = root / patch
    if not patch.is_file():
        raise DevelopError(f"the patch is gone: {patch}")
    # A patch kept by a worker on Windows carries its line endings; giving git
    # the same change with plain newlines is what makes it apply anywhere.
    apply_from = patch
    written = patch.read_bytes()
    if b"\r\n" in written:
        apply_from = patch.with_name(patch.name + ".unix")
        apply_from.write_bytes(written.replace(b"\r\n", b"\n"))
    runner = runner or LocalRunner()
    code, dirty, error = runner.git(
        ["status", "--porcelain", "--ignore-submodules=all"], root
    )
    changed = [
        line
        for line in dirty.splitlines()
        if line.strip() and not line.startswith("??") and line[1:2] not in ("m", "?")
    ]
    if code != 0:
        raise DevelopError(f"{root} cannot be read by git: {error.strip()[:200]}")
    if changed:
        raise DevelopError(
            "The tree has unsaved changes, and a patch cannot be given back cleanly "
            f"on top of them ({len(changed)} file(s), such as {changed[0][3:].strip()})."
        )
    code, _, error = runner.git(["apply", "--check", str(apply_from)], root)
    if code != 0:
        raise DevelopError(f"the patch does not apply: {error.strip()[:300]}")
    # --index stages exactly the files the patch names, so the commit that
    # follows carries the change and nothing else that happened to be lying
    # in the tree.
    code, _, error = runner.git(["apply", "--index", str(apply_from)], root)
    if code != 0:
        raise DevelopError(f"the patch could not be applied: {error.strip()[:300]}")
    if gate:
        done = subprocess.run(
            quoted(gate),
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=ATTEMPT_TIMEOUT,
        )
        if done.returncode != 0:
            runner.git(["apply", "--reverse", "--index", str(apply_from)], root)
            said = ((done.stdout or "") + (done.stderr or "")).strip().splitlines()
            raise DevelopError(
                "The gate failed, so the patch was put back: "
                + ((said[-1] if said else f"exit {done.returncode}")[:300])
            )
    if commit:
        code, _, error = runner.git(
            [
                "commit",
                "-q",
                "-m",
                message
                or f"{task['title']}\n\nTask {task_id}, kept by kosika develop.",
            ],
            root,
        )
        if code != 0:
            raise DevelopError(
                f"the change is applied but not committed: {error.strip()[:300]}"
            )
    board.settle(
        task_id,
        "landed",
        patch=str(patch),
        note="landed",
        worker=task.get("worker", ""),
    )
    return {
        "task": task_id,
        "patch": str(patch),
        "gate": bool(gate),
        "committed": commit,
    }
