"""kosika coder: a coding assistant in the terminal, for one folder.

    kosika coder                 work in this folder, one line at a time
    kosika coder -p "add a test for add"    one task, then exit
    kosika coder ../project --model qwen2.5-coder:7b

This is the shape a coding agent has when the language is doing the work,
not a chat window with file access bolted on:

* The assistant is a **Kosika program** (``source()`` below), parsed and
  checked before anything runs. Its tools are declared, its steps are
  bounded, and the runtime is what refuses an action that was not approved.
* Every action that changes something stops and asks, with the exact tool
  and arguments -- one action, or the whole plan the model asked for, and
  exactly what would run.
* Every action is written to ``.kosika/coder/session.jsonl``, so what the
  assistant did can be read afterwards without trusting its own account.
* It reads the folder through ``kosika.coder_context`` -- a deterministic
  index and a brief of where a task lives -- rather than by dumping files
  into the prompt.

The pieces it uses already existed for other commands: ``coder_context``
(what to show a coder), ``coder_gate`` (the ladder a change climbs) and
``system_tools`` (approved access). This module is the loop that puts them
in front of a person.

A read-only session declares only the tools that look, so there is nothing
to approve and nothing to refuse: the reachable set is what was granted.
"""

from __future__ import annotations

import json
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from . import coder_context
from .agent import AgentAnswerError, AgentLoopError, ApprovalRecord
from .ast import Program
from .checker import check
from .durable import ApprovalPending, ExecutionSession
from .edit import apply_edit, plan_body_edit, plan_edit
from .file_journal import FileJournal
from .model import ModelProvider
from .parser import parse
from .runtime import run

#: Asked before each action that changes something. It is shown the exact
#: tool and arguments and answers whether that one action may run.
Approver = Callable[[dict[str, Any]], bool]

QUIT = ("/quit", "/exit", "/q", "quit", "exit", "bye")

#: The most characters of a tool argument shown when asking, and kept in the
#: session log. A whole file is not printed twice.
SHOWN = 1200
#: How much of one file `/read` prints.
READ_CHARS = 6000
#: Characters of earlier turns carried into the next task. Enough for "now
#: add a test for it" to mean something, small enough not to crowd the work.
HISTORY_CHARS = 1200

#: Said when a turn ended without a single tool call. A model that answers
#: without looking has not done the task, whatever its words say: a 3B model
#: on a laptop says "the changes have been applied" after changing nothing.
NOTHING_RAN = (
    "Nothing was done: the model called no tool, so nothing in this folder "
    "was read, written or run, whatever its words above say."
)

#: Said when a turn's tool calls happened but the model ended without a reply
#: that could be read as its answer. qwen2.5-coder:1.5b writes a file and then
#: answers with nothing at all; the calls are still the record of the work.
NO_CLOSING_WORDS = (
    "The model gave no closing answer that could be read. What happened is "
    "taken from the tool calls themselves, not from what it said."
)

#: Said when a turn's writes left every file exactly as it was. A write of the
#: bytes already there is not a change, and calling it one is the same false
#: claim as a model that says it wrote a file it never touched: a live run
#: wrote calc.py back unchanged and reported the task complete.
NOTHING_CHANGED = (
    "Nothing was changed: {calls} left the file exactly as it was, so this "
    "folder is no different after this turn."
)

#: Said when every call a turn made failed. The errors are in the log, and
#: neither the answer nor this folder shows any work: a turn in which nothing
#: worked is not a turn that did something.
NOTHING_WORKED = (
    "Nothing was done: none of the {count} calls the model made worked, so "
    "nothing in this folder was read, written or run."
)

#: How many times one turn may repeat the same failing call before it is
#: stopped. A small model given a path that is not there asks for it again and
#: again -- 25 identical failures in one live run of qwen2.5-coder:1.5b -- and
#: every one of them costs a model step, which is where the minutes go.
REPEATS = 3

#: Said when a turn was stopped that way: the calls below are what it tried.
STUCK = (
    "The turn was stopped: the model asked {count} times for a call that "
    "failed the same way ({call})."
)

HELP = """\
One line is one task. The assistant reads this folder, changes files and runs
tests, and asks you before anything is written or run.

  /files            what this folder holds, as the index sees it
  /read PATH        one file, whole (up to 6000 characters)
  /brief TASK       what the assistant would be shown for a task, and why
  /diff             what has changed here, from git
  /gate             compile, import, lint and test what changed
  /help             this
  /quit             leave

Anything that is not a slash command is a task, such as:
  add a function is_even to calc.py, with a test
  the test for add fails; find the bug and fix it
  write a README for this folder
"""

#: The records and the model every session declares, whether it may change
#: anything or not.
RECORDS = """
record Ask { text: Text }
record Answer { text: Text }
record Where { path: Text }
record Listing { names: Text[] }
record FileText { text: Text }
record Query { path: Text query: Text }
record Hits { matches: Text[] }
record NewFile { path: Text text: Text }
record Written { bytes: Number }
record SpliceBody { path: Text declaration: Text text: Text }
record SpliceLines { path: Text start: Number end: Number text: Text }
record Spliced { path: Text lines: Number diff: Text }
record Command { args: Text[] }
record Ran { exit_code: Number stdout: Text stderr: Text }

model worker {
  input: Ask
  output: Answer
  parameters: {
    temperature: 0.1
  }
}
"""

#: The tools a session may be given. A session gets only the ones granted to
#: it, and the program declares only those: a reachable set, not a list of
#: refusals.
TOOLS: dict[str, str] = {
    "list_folder": """
tool list_folder {
  source system "files"
  operation: "list"
  access: observe
  input: Where
  output: Listing
}
""",
    "read_file": """
tool read_file {
  source system "files"
  operation: "read"
  access: observe
  input: Where
  output: FileText
}
""",
    "peek_file": """
tool peek_file {
  source system "files"
  operation: "peek"
  access: observe
  input: Where
  output: FileText
}
""",
    "find_text": """
tool find_text {
  source system "files"
  operation: "search"
  access: observe
  input: Query
  output: Hits
}
""",
    "write_file": """
tool write_file {
  source system "files"
  operation: "write"
  access: execute
  input: NewFile
  output: Written
}
""",
    "splice_body": """
tool splice_body {
  source mcp "coder"
  operation: "splice"
  input: SpliceBody
  output: Spliced
  access: execute
}
""",
    "splice_lines": """
tool splice_lines {
  source mcp "coder"
  operation: "splice"
  input: SpliceLines
  output: Spliced
  access: execute
}
""",
    "run_tests": """
tool run_tests {
  source system "shell"
  operation: "python"
  access: execute
  input: Command
  output: Ran
}
""",
}

#: In this order, so a program's text is the same every time.
ALL_TOOLS = tuple(TOOLS)
#: The tools that can change a file, and so need approval and a write record.
WRITE_TOOLS = frozenset({"write_file", "splice_body", "splice_lines"})
#: What a session may have when it is not allowed to change anything.
READ_ONLY_TOOLS = tuple(
    name for name in ALL_TOOLS if name not in WRITE_TOOLS and name != "run_tests"
)

#: What the assistant is told it may do, written for the tools it has.
#: Instructions that name a tool it was not given are an invitation to fail.
WRITING = (
    "You are a careful programmer working in one folder. You cannot see "
    'anything until you use a tool. First list the folder with path ".", '
    "then read every file you will change, and its test file if one exists. "
    "For an existing Kosika file, prefer splice_body with path, declaration "
    "and text: it replaces the body of a top-level declaration and checks the "
    "whole program before writing. For an exact span use splice_lines with "
    "path, start, end and text. For a new file or a non-Kosika file call "
    "write_file once with its complete new text: every line that should stay, "
    "plus what you add, never only your change. Put tests in a test file, "
    "import what they test, and run them with run_tests "
    'using args ["-m", "pytest", "-q"]. Change nothing the task does not '
    "need. Every path is relative to the folder you were granted: write "
    '"calc.py", never a folder name in front of it. When the work is done, '
    "answer in text with one or two sentences saying what you changed."
)

LOOKING = (
    "You are a careful programmer reading one folder. You cannot see anything "
    'until you use a tool. First list the folder with path ".", then read the '
    "files the task needs, their test file if one exists, and the code they "
    "import. Change nothing and run nothing: you have no tool that writes or "
    "executes. Answer in text: what you found, and exactly what you would "
    "change, file by file, so a person can do it or grant it."
)


def source(names: tuple[str, ...] = ALL_TOOLS) -> str:
    """The assistant's program, declaring exactly the tools it is given."""

    chosen = [name for name in ALL_TOOLS if name in names]
    if not chosen:
        raise ValueError("a coder session needs at least one tool")
    instructions = WRITING if WRITE_TOOLS.intersection(chosen) else LOOKING
    # The text is written into a Kosika string literal: a quote in it, such
    # as the one in ["-m", "pytest"], must be escaped for that literal.
    literal = instructions.replace("\\", "\\\\").replace('"', '\\"')
    agent = f"""
agent coder {{
  model: worker
  can: [{", ".join(chosen)}]
  max_steps: 40
  max_tool_calls: 80
  instructions: "{literal}"
}}

workflow main(ask: Ask) -> Answer {{
  answer = ask coder(ask.text)
}}
"""
    return RECORDS + "".join(TOOLS[name] for name in chosen) + agent


_PROGRAMS: dict[tuple[str, ...], Program] = {}


def program(names: tuple[str, ...] = ALL_TOOLS) -> Program:
    """The assistant's program for one grant, parsed and checked once."""

    key = tuple(name for name in ALL_TOOLS if name in names)
    if key not in _PROGRAMS:
        built = parse(source(key))
        check(built)
        _PROGRAMS[key] = built
    return _PROGRAMS[key]


def model_name() -> str:
    """The one model the program declares, for a fixture or a route."""

    return "worker"


def index_of(folder: Path) -> coder_context.Index:
    return coder_context.build(Path(folder))


def brief_for(folder: Path, task: str, *, budget: int = 6000) -> str:
    """What the assistant is told about where a task lives, without a model."""

    return coder_context.brief(index_of(folder), task, budget=budget).text


def log_path(folder: Path) -> Path:
    return Path(folder) / ".kosika" / "coder" / "session.jsonl"


def _shown(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= SHOWN else text[:SHOWN] + "\n[... cut]"


def _action_lines(tool: str, arguments: Mapping[str, Any]) -> list[str]:
    """One action as the person asked about it reads it."""

    lines = [f"  action : {tool}"]
    for name, value in arguments.items():
        shown = (
            value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        )
        rows = shown.splitlines() or [""]
        lines.append(f"  {name:<7}: {rows[0]}")
        for more in rows[1:12]:
            lines.append(f"           {more}")
        if len(rows) > 12:
            lines.append(f"           ... {len(rows) - 12} more line(s)")
    return lines


def show_plan(request: Mapping[str, Any]) -> list[str]:
    """The lines a person reads before saying yes, plan or single action.

    The runtime may ask about one action or about a whole plan: the list of
    every change the model asked for, approved once, in that order. A plan
    arrives as `$plan` with its calls under `arguments["actions"]`, which is
    what this reads -- a plan shown as "0 change(s)" is a person being asked
    to approve nothing. Either way what is shown is exactly what would run.
    """

    if request.get("tool") != "$plan":
        return [
            "Approval needed before this action runs:",
            *_action_lines(
                str(request.get("tool", "?")), request.get("arguments") or {}
            ),
        ]
    arguments = request.get("arguments") or {}
    actions = arguments.get("actions") or []
    agent = arguments.get("agent") or "The assistant"
    lines = [f"{agent} wants to carry out this plan, in this order, and nothing else:"]
    for index, action in enumerate(actions, 1):
        shown = json.dumps(action.get("arguments") or {}, ensure_ascii=False)
        lines.append(f"  {index}. {action.get('tool', '?')}  {shown}")
    for warning in arguments.get("warnings") or []:
        lines.append(f"  ! checked and found wrong: {warning}")
    return lines


def what_ran(name: str, arguments: Mapping[str, Any]) -> str:
    """One tool call as one line of a summary: `read_file calc.py`."""

    where = arguments.get("path", arguments.get("args"))
    if isinstance(where, str):
        return f"{name} {where}"
    if isinstance(where, (list, tuple)):
        return f"{name} {' '.join(str(part) for part in where)}"
    return name


def _inside(folder: Path, relative: str) -> Path:
    """A path the person named, kept inside the folder they named."""

    root = Path(folder).resolve()
    wanted = (root / relative).resolve()
    if wanted != root and root not in wanted.parents:
        raise CoderError(f"{relative!r} is outside {root}")
    return wanted


def _line_number(value: Any, name: str) -> int:
    if type(value) is not int or value < 1:
        raise CoderError(f"splice_lines {name} must be a positive whole number")
    return value


def splice_tool(
    folder: Path, name: str, journal: FileJournal | None = None
) -> Callable[[Any, dict[str, Any]], dict[str, Any]]:
    """Host-bound typed splice, validated by kosika.edit before it writes."""

    root = Path(folder).resolve()

    def call(_tool: Any, arguments: dict[str, Any]) -> dict[str, Any]:
        path = arguments.get("path")
        text = arguments.get("text")
        if not isinstance(path, str) or not path:
            raise CoderError("splice needs a relative path")
        if not isinstance(text, str):
            raise CoderError("splice needs replacement text")
        target = _inside(root, path)
        if name == "splice_body":
            declaration = arguments.get("declaration")
            if not isinstance(declaration, str) or not declaration:
                raise CoderError("splice_body needs a declaration name")
            preview = plan_body_edit(target, declaration, text, root=root)
        elif name == "splice_lines":
            start = _line_number(arguments.get("start"), "start")
            end = _line_number(arguments.get("end"), "end")
            preview = plan_edit(target, start, end, text, root=root)
        else:  # pragma: no cover - only the two declarations are bound
            raise CoderError(f"unknown splice tool {name!r}")
        if journal is not None:
            journal.record(preview)
        apply_edit(preview)
        return {
            "path": path,
            "lines": preview.end - preview.start + 1,
            "diff": preview.diff,
        }

    return call


@dataclass
class Coder:
    """One session: the folder, the model, the tools and what was done."""

    folder: Path
    provider: ModelProvider | None
    tools: Mapping[str, Any]
    approve: Approver
    write: Callable[[str], None]
    declared: tuple[str, ...] = ALL_TOOLS
    log: Path | None = None
    #: The write-ahead journal for splices in this session. A turn that fails
    #: leaves its entries pending, so `kosika edit recover` can put every file
    #: back before the next plan is approved.
    journal: FileJournal | None = None
    index: coder_context.Index | None = None
    history: list[tuple[str, str]] = field(default_factory=list)
    #: Every tool call of the session, in order.
    done: list[str] = field(default_factory=list)
    actions: int = 0
    #: Tool calls made by the last turn alone, which is how a turn that did
    #: nothing is told apart from one that worked.
    last_actions: int = 0
    #: What the last turn actually did, in order, for a person to compare
    #: with what the model says it did: a 3B model says "the changes have
    #: been made to calc.py and test_calc.py" after writing one of them.
    last_done: list[str] = field(default_factory=list)
    #: What the last turn was stopped for, when it was stopped for looping.
    last_stuck: str | None = None
    #: Writes of the last turn that left their file exactly as it was.
    last_unchanged: list[str] = field(default_factory=list)
    #: Every such write of the session, in order.
    unchanged: list[str] = field(default_factory=list)
    #: Failures of the turn in progress, by the call that failed.
    failures: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.folder = Path(self.folder).resolve()
        if not self.folder.is_dir():
            raise CoderError(f"{self.folder} is not a folder")
        if self.index is None:
            self.index = index_of(self.folder)
        if self.journal is None and WRITE_TOOLS.intersection(self.declared):
            self.journal = FileJournal(
                self.folder / ".kosika" / "edit" / "journal.json",
                root=self.folder,
            )
        self.built = program(self.declared)
        self.tools = dict(self.tools)
        if self.journal is not None and "write_file" in self.tools:
            self.tools["write_file"] = self._journaled_write(self.tools["write_file"])
        for name in ("splice_body", "splice_lines"):
            if name in self.declared and name not in self.tools:
                self.tools[name] = splice_tool(self.folder, name, self.journal)
        self.tools = {
            name: self._logged(name, call) for name, call in self.tools.items()
        }

    # -- what happened -------------------------------------------------

    def _journaled_write(self, call: Any) -> Any:
        """Record a whole-file write before the system tool makes it."""

        def wrapped(tool: Any, arguments: dict[str, Any]) -> Any:
            path = arguments.get("path")
            text = arguments.get("text")
            if (
                self.journal is None
                or not isinstance(path, str)
                or not isinstance(text, str)
            ):
                return call(tool, arguments)
            target = _inside(self.folder, path)
            try:
                before = target.read_bytes().decode("utf-8")
            except FileNotFoundError:
                before = None
            except (OSError, UnicodeDecodeError) as exc:
                raise CoderError(f"cannot journal {path}: {exc}") from exc
            self.journal.record_text(target, before, text)
            return call(tool, arguments)

        return wrapped

    def _record(self, entry: dict[str, Any]) -> None:
        if self.log is None:
            return
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with self.log.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            # A folder that cannot be written to is still usable; losing the
            # log must not lose the work.
            pass

    def _logged(self, name: str, call: Any) -> Any:
        """Wrap one tool so every call, allowed or not, is written down."""

        def wrapped(tool: Any, arguments: dict[str, Any]) -> Any:
            started = time.time()
            described = what_ran(name, arguments)
            # Only a write can be told apart from a change by comparing the
            # file on both sides of it. A read of the same bytes changed
            # nothing either, but it was never asked to.
            writes = name in WRITE_TOOLS
            before = self._bytes(arguments.get("path")) if writes else None
            entry: dict[str, Any] = {
                "at": round(started, 3),
                "tool": name,
                "arguments": _shown(arguments),
            }
            self.actions += 1
            try:
                result = call(tool, arguments)
            except Exception as exc:  # noqa: BLE001 - recorded, then raised
                # The whole call, not only its path: a retry with different
                # text is a different call, and only an identical one is the
                # repeat this stops.
                key = json.dumps([name, arguments], sort_keys=True, default=str)
                count = self.failures.get(key, 0) + 1
                self.failures[key] = count
                self._record({**entry, "ok": False, "error": str(exc)[:400]})
                if count >= REPEATS:
                    raise Stuck(STUCK.format(count=count, call=described)) from exc
                raise
            if writes and self._bytes(arguments.get("path")) == before:
                self.unchanged.append(described)
                self._record({**entry, "ok": True, "unchanged": True})
                return result
            self.done.append(described)
            self._record({**entry, "ok": True})
            return result

        return wrapped

    def _bytes(self, path: Any) -> bytes | None:
        """A file's bytes now, or None when there is nothing readable there."""

        try:
            return _inside(self.folder, str(path)).read_bytes()
        except (OSError, ValueError):
            return None

    # -- one turn ------------------------------------------------------

    def _text_for(self, task: str) -> str:
        """The task, with the brief and, after the first turn, what we said."""

        parts: list[str] = []
        if self.index is not None:
            parts.append(coder_context.brief(self.index, task, budget=6000).text)
        if self.history:
            said = []
            for asked, answered in self.history[-3:]:
                said.append("you: " + asked[:300])
                said.append("assistant: " + answered[:300])
            before = "\n".join(said)
            if len(before) > HISTORY_CHARS:
                before = before[-HISTORY_CHARS:]
            parts.append("What was said earlier in this session:\n" + before)
        parts.append(task)
        return "\n\n".join(parts)

    def ask(self, task: str) -> str:
        """Run one task and return what the assistant said it did."""

        before, done_before = self.actions, len(self.done)
        unchanged_before = len(self.unchanged)
        self.failures.clear()
        self.last_stuck = None
        try:
            answer = self._turn(self._text_for(task))
        except Stuck as stop:
            self.last_stuck = str(stop)
            answer = self.last_stuck
        except AgentAnswerError:
            # The run stopped only because the closing sentence could not be
            # read as the record. If tools had already run, they are the
            # record: report them rather than call the task a failure.
            if not (self.done[done_before:] or self.unchanged[unchanged_before:]):
                raise
            answer = NO_CLOSING_WORDS
        self.last_actions = self.actions - before
        self.last_done = self.done[done_before:]
        self.last_unchanged = self.unchanged[unchanged_before:]
        self.history.append((task, answer))
        return answer

    def _turn(self, text: str) -> str:
        if self.provider is None:
            raise CoderError(
                "no model is granted: start me with --model NAME (and "
                "--model-url), or --model-fixture FILE. The commands still work."
            )
        if self.journal is not None:
            waiting = self.journal.pending()
            if waiting:
                shown = ", ".join(str(path) for path in waiting)
                raise CoderError(
                    "An earlier change was interrupted, so it is still in the "
                    f"journal: {shown}. Run `kosika edit recover` before starting "
                    "another change."
                )
        inputs = {"ask": {"text": text}}
        with tempfile.TemporaryDirectory(prefix="kosika-coder-") as scratch:
            journal = Path(scratch) / "turn.sqlite"
            approvals: list[ApprovalRecord] = []
            while True:
                session = ExecutionSession(
                    journal, binding_id="coder", approvals=approvals
                )
                try:
                    result = run(
                        self.built,
                        "main",
                        None,
                        inputs=inputs,
                        model_bindings={model_name(): self.provider},
                        tool_bindings=dict(self.tools),
                        session=session,
                    )
                    answer = _answer_text(result)
                    if self.journal is not None:
                        self.journal.finish_all()
                    return answer
                except ApprovalPending as pending:
                    request = dict(pending.request)
                    if not self.approve(request):
                        self._record(
                            {
                                "at": time.time(),
                                "tool": request.get("tool"),
                                "arguments": _shown(request.get("arguments", {})),
                                "ok": False,
                                "refused": True,
                            }
                        )
                        raise Refused from None
                    approvals.append(
                        ApprovalRecord(
                            plan_hash=request["plan_hash"],
                            action_hash=request["action_hash"],
                            approved_by="coder-cli",
                            reason="approved at the terminal",
                        )
                    )


class Refused(Exception):
    """The person said no to an action, so the task ended with nothing done."""


class Stuck(AgentLoopError):
    """The same failing call was asked for too many times, so the turn stopped.

    Raised from inside a tool call, which the agent does not read as a tool
    failure but as a reason the run cannot go on -- otherwise the model is
    shown the same error again and asks for the same thing again.
    """


class CoderError(ValueError):
    """The coder cannot start, said plainly enough to act on."""


def _answer_text(result: Any) -> str:
    if isinstance(result, dict) and isinstance(result.get("text"), str):
        return result["text"]
    return json.dumps(result, ensure_ascii=False)


# -- the commands ------------------------------------------------------

#: Folders whose files are the assistant's own record rather than the
#: project: a listing that leads with them is a listing nobody reads.
NOT_PROJECT = {
    ".git",
    ".kosika",
    "runs",
    "memory",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
}


def _files(coder: Coder) -> str:
    index = coder.index
    assert index is not None

    def project_file(name: str) -> bool:
        first = name.split("/", 1)[0]
        return first not in NOT_PROJECT and not name.startswith(".")

    names = sorted(name for name in index.files if project_file(name))
    hidden = len(index.files) - len(names)
    lines = [f"{len(names)} project file(s) under {coder.folder}"]
    for name in names[:40]:
        info = index.files[name]
        mark = ", a test" if info.is_test else ""
        lines.append(f"  {info.lines:>5} lines  {name}{mark}")
    if len(names) > 40:
        lines.append(f"  ... and {len(names) - 40} more")
    if hidden:
        lines.append(f"({hidden} file(s) of runs, memory and tool stores not listed)")
    return "\n".join(lines)


def _read(coder: Coder, relative: str) -> str:
    if not relative:
        return "Which file? /read PATH"
    path = _inside(coder.folder, relative)
    if not path.is_file():
        return f"{relative} is not a file here."
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return f"{relative} could not be read: {exc}"
    if len(text) > READ_CHARS:
        return text[:READ_CHARS] + f"\n[... {len(text) - READ_CHARS} more characters]"
    return text or "(empty)"


def repo_root(folder: Path) -> Path | None:
    """The repository a folder belongs to, or None when it is not in one."""

    import subprocess

    try:
        done = subprocess.run(
            ["git", "-C", str(folder), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return Path(done.stdout.strip()).resolve()


def _elsewhere(coder: Coder, root: Path | None) -> str | None:
    """What to say when changes cannot be measured from this folder.

    `git` answers for the whole repository, with paths from its root. Started
    in a folder inside one, those paths name nothing here, and an empty
    answer would read as "nothing changed" when it means "not asked right".
    """

    if root is None:
        return (
            "This folder is not in a git repository, so there is nothing to "
            "compare against."
        )
    if root != coder.folder:
        return (
            f"This folder is inside the repository {root}. Start me there to "
            "see and check what changed: a repository's changes are measured "
            "from its root."
        )
    return None


def _diff(coder: Coder) -> str:
    from .coder_gate import changed_paths

    root = repo_root(coder.folder)
    said = _elsewhere(coder, root)
    if said is not None:
        return said
    names = changed_paths(coder.folder)
    if not names:
        return "Nothing has changed here since the last commit."
    return "Changed:\n" + "\n".join("  " + name for name in names)


def _gate(coder: Coder) -> str:
    from .coder_gate import changed_paths, gate

    root = repo_root(coder.folder)
    said = _elsewhere(coder, root)
    if said is not None:
        return said
    names = changed_paths(coder.folder)
    if not names:
        return "Nothing has changed, so there is nothing to check."
    verdict = gate(coder.folder, names)
    lines = [("ok" if verdict.ok else "not ok") + f": {len(verdict.stages)} check(s)"]
    for stage in verdict.stages:
        lines.append(f"  {'PASS' if stage.ok else 'FAIL'}  {stage.name}")
        if not stage.ok and stage.detail:
            tail = stage.detail.strip().splitlines()[-8:]
            lines.extend("        " + row for row in tail)
    return "\n".join(lines)


def command(coder: Coder, line: str) -> str | None:
    """Answer a slash command, or None when the line is not one."""

    name, _, rest = line.partition(" ")
    rest = rest.strip()
    if name == "/help":
        return HELP
    if name == "/files":
        return _files(coder)
    if name == "/read":
        return _read(coder, rest)
    if name == "/brief":
        if not rest:
            return "A brief for what? /brief add a function to calc.py"
        return brief_for(coder.folder, rest)
    if name == "/diff":
        return _diff(coder)
    if name == "/gate":
        return _gate(coder)
    return None


def repl(
    coder: Coder,
    *,
    read: Callable[[], str | None],
    write: Callable[[str], None],
    banner: str = "",
) -> int:
    """One line at a time. Returns how many tasks were answered."""

    if banner:
        write(banner)
    answered = 0
    while True:
        line = read()
        if line is None:
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in QUIT:
            break
        if text.startswith("/"):
            said = command(coder, text)
            write(said if said is not None else f"No such command: {text}. Try /help")
            continue
        started = time.monotonic()
        try:
            answer = coder.ask(text)
        except Refused:
            write("Refused. Nothing was changed.")
            continue
        except (RuntimeError, ValueError, PermissionError, OSError) as exc:
            # One failed task should not end the session.
            write(f"(that did not work: {exc})")
            continue
        answered += 1
        write(f"{answer}  [{time.monotonic() - started:.1f} s]")
        if coder.last_done:
            write("what happened: " + ", ".join(coder.last_done))
        nothing = nothing_done(coder)
        if nothing is not None:
            write(nothing)
    return answered


def nothing_done(coder: Coder) -> str | None:
    """What to say when a turn in a session that could change things did not.

    None when the turn did something, and None in a read-only session: there
    nothing is expected to run, so the answer is the whole of the work.
    """

    if not WRITE_TOOLS.intersection(coder.declared) or coder.last_done:
        return None
    if coder.last_unchanged:
        return NOTHING_CHANGED.format(calls=", ".join(coder.last_unchanged))
    if coder.last_actions == 0:
        return NOTHING_RAN
    return NOTHING_WORKED.format(count=coder.last_actions)


def run_prompt(coder: Coder, task: str) -> tuple[bool, str]:
    """One task without a session. True when it finished, and what was said."""

    try:
        answer = coder.ask(task)
    except Refused:
        return False, "Refused. Nothing was changed."
    except (RuntimeError, ValueError, PermissionError, OSError) as exc:
        return False, f"that did not work: {exc}"
    if coder.last_done:
        answer = f"{answer}\n\nwhat happened: {', '.join(coder.last_done)}"
    if coder.last_stuck:
        # The turn did not finish, whether or not some calls did.
        return False, answer
    nothing = nothing_done(coder)
    if nothing is not None:
        return False, f"{answer}\n\n{nothing}"
    return True, answer
