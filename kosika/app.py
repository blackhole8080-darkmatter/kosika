"""The Kosika app: look at your agents, test them, run them, read their runs.

    kosika app FOLDER [--model MODEL] [--allow-folder FOLDER]

It opens a page in your browser, served from this machine only. The page
shows every agent found under FOLDER: what it does, which models it asks,
what it remembers, which tools it may use and whether any change the world,
its workflow step by step, its tests, and its past runs told in plain words.

The app has exactly the authority of the command that started it, and no
more. It can only read `.kos` files under FOLDER. It can run an agent only
with the model named on the command line; without `--model` nothing can be
run, only viewed and tested. Tests use saved answers and reach no model. A
run uses the agent's own `memory` folder for its memories, may look inside
`--allow-folder` if one was given, and can never write a file or start a
program: tools that change the world are not bound here.

It listens on 127.0.0.1 only. Every request must carry the random token that
was printed when the app started, and must be addressed to this machine, so
another page in your browser cannot reach it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import traceback
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import parse_qs, urlsplit

from . import kosi_door, kosi_memory
from .agent import ApprovalRecord
from .ambient import AGENT as WORLD_AGENT
from .approval_ledger import ApprovalLedger
from .ast import (
    AgentCall,
    FunctionCall,
    ModelCall,
    Program,
    Step,
    ToolCall,
    WorkflowCall,
)
from .board import AGENT as BOARD_AGENT
from .builtin_methods import METHODS
from .chat import ChatError, answer_text, message_parameter
from .diagnostics import anchors_for, diagnostic_from_exception
from .direct import AGENT as DIRECT_AGENT
from .durable import PLAN_TOOL, ApprovalPending, ExecutionSession
from .grants import native_folder_window, too_wide
from . import agent_room
from . import kosi_chat
from . import kosi_door
from . import kosi_helpers
from . import nexus_mind
from . import kosi_memory
from .identity import program_identity
from .lessons import Lessons
from .lexer import lex
from .mcp_tools import MCPHub, bind_mcp_tools, declaration
from .memory import AGENT as MEMORY_AGENT
from .memory import bind_memory_tools
from .model import ChatMessage, ModelProvider, ModelProviderError, ModelRequest
from .modules import load_program
from .motion import check_scene, to_html, to_svg
from .project_index import project_index
from .project_map import beginner_map, read_note, save_note
from .routing import Candidate, by_words, read_route, route_question
from .runtime import run
from .sessions import Session, SessionError, default_home, system_name
from .sessions import unavailable as sessions_unavailable
from .skills import (
    MAX_SKILL_BYTES,
    SKILLS_FOLDER,
    SkillCatalogError,
    load_skill_note,
    load_skill_notes,
    pick_skills,
    skills_text,
)
from .source_map import SourceMapError, readable_source, scout_sources
from .starter import KINDS, StarterError, create_starter
from .story import StoryError, build_story, read_trace
from .swarm import SwarmApproval, run_swarm, swarm_plan_hash
from .system_tools import (
    bind_agent_tools,
    bind_kosika_tools,
    bind_outside_tools,
    bind_system_tools,
)
from .testing import check_tests, run_tests

PAGE = Path(__file__).parent / "app_assets" / "index.html"
#: Studio's look, "Clear": written by this Kosika program and put into the page.
LOOK = Path(__file__).parent / "app_assets" / "look.kos"
#: The program that describes Studio's own moving mark.
BRAND = Path(__file__).parent / "app_assets" / "brand.kos"
MAX_AGENTS = 200
MAX_BODY = 64 * 1024
# A recording sent to be heard is bigger than any other request; Whisper takes 25 MB.
MAX_AUDIO = 12 * 1024 * 1024
_SKIPPED = {"_trash", "archive", "node_modules", "__pycache__", "runs"}

ModelBinder = Callable[[Program], Mapping[str, ModelProvider]]



# Studio's old routes that started coders or kept their changes. Each now
# runs only through Kosi's approval gate (kosika/kosi_gate.py): POST
# /api/kosi/propose shows the exact action, POST /api/kosi/answer runs it
# once on your yes.
GATED_ROUTES = frozenset({"/api/coders/start", "/api/coders/keep", "/api/coders/keep-all"})
GATED_SAID = ("Kosi asks first: Start, Keep and Keep all run only after you say yes on Kosi's card, "
              "in the Kosi window (or POST /api/kosi/propose, then /api/kosi/answer).")

class AppError(ValueError):
    """A request the app cannot serve, with a message fit to show."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def find_agents(root: Path) -> list[Path]:
    """Every `.kos` file under `root` that can be run: it has `workflow main`
    or `fn main`, or it declares a swarm. Hidden folders and build leftovers are skipped."""

    found: list[Path] = []
    pending = [root]
    while pending and len(found) < MAX_AGENTS:
        folder = pending.pop(0)
        try:
            entries = sorted(folder.iterdir(), key=lambda entry: entry.name.lower())
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or entry.name in _SKIPPED:
                continue
            if entry.is_dir() and not entry.is_symlink():
                pending.append(entry)
            elif entry.suffix == ".kos" and entry.is_file():
                try:
                    text = entry.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                # A program with a swarm can be run as that swarm even when
                # it has no `main`.
                if "workflow main" in text or "fn main" in text or _SWARM.search(text):
                    found.append(entry)
    return found[:MAX_AGENTS]


def _about(source: str, *, first_only: bool = False) -> str:
    """The comment at the top of a file, as the author's own description.
    With `first_only`, only its first paragraph: what the program is for."""

    lines: list[str] = []
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("//"):
            if first_only and lines and not stripped[2:].strip():
                break
            lines.append(stripped[2:].strip())
        elif stripped or lines:
            break
    kept = [line for line in lines if not line.startswith("kosika ")]
    return " ".join(part for part in kept if part).strip()


def _call_view(program: Program, call: Any) -> dict[str, Any]:
    if isinstance(call, FunctionCall):
        return {"kind": "code", "text": call.function_name}
    if isinstance(call, WorkflowCall):
        return {"kind": "workflow", "text": call.workflow_name}
    if isinstance(call, AgentCall):
        return {"kind": "agent", "text": call.agent_name}
    if isinstance(call, ModelCall):
        model = next((m for m in program.models if m.name == call.model_name), None)
        if model is not None and model.verb:
            return {
                "kind": "think",
                "text": model.verb,
                "model": model.provider or model.name,
                "evidence": model.evidence is not None,
            }
        return {"kind": "model", "text": call.model_name, "model": call.model_name}
    if isinstance(call, ToolCall):
        tool = next((t for t in program.tools if t.name == call.tool_name), None)
        source = tool.source if tool else ""
        if source.startswith("memory:"):
            return {
                "kind": "memory",
                "text": f"{tool.operation if tool else ''} {source[7:]}".strip(),
            }
        if source.startswith("world:"):
            return {
                "kind": "code",
                "text": "the clock" if source == "world:clock" else "a random number",
            }
        if source.startswith("board:"):
            author = dict(call.arguments).get("author")
            signed = getattr(author, "value", None)
            return {
                "kind": "board",
                "text": (
                    f"{signed} posts to {source[6:]}"
                    if tool and tool.operation == "post"
                    else f"read {source[6:]}"
                ),
            }
        return {
            "kind": "files"
            if source.startswith("system:files")
            else "web"
            if source == "system:web"
            else "tool",
            "text": call.tool_name,
            "changes": bool(tool and tool.access == "execute"),
        }
    return {"kind": "code", "text": "?"}


def _step_view(program: Program, step: Step) -> dict[str, Any]:
    models = {model.name: model.provider or model.name for model in program.models}
    view: dict[str, Any] = {"name": step.name}
    if step.branches:
        view["options"] = [
            {"when": pattern, **_call_view(program, call)}
            for pattern, call in step.branches
        ]
    else:
        view["options"] = [{"when": None, **_call_view(program, step.call)}]
        view["single"] = True
    if step.retries:
        view["retries"] = step.retries
    if step.votes:
        view["votes"] = step.votes
        view["voters"] = [models.get(name, name) for name in step.voters]
    if step.fallback is not None:
        view["fallback"] = _call_view(program, step.fallback)
    return view


def _first_words(payload: Any) -> str:
    """The first piece of text inside a run's inputs: what it was asked."""

    if isinstance(payload, str):
        return payload.strip()
    if isinstance(payload, dict):
        for value in payload.values():
            found = _first_words(value)
            if found:
                return found
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            found = _first_words(value)
            if found:
                return found
    return ""


def _last_record(path: Path) -> Any:
    """The last line of a trace, read from the end so a long run costs one
    seek rather than a whole file."""

    try:
        with path.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            block = min(size, 16384)
            handle.seek(size - block)
            tail = handle.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return None
    for line in reversed(tail.splitlines()):
        if line.strip():
            try:
                return json.loads(line)
            except ValueError:
                return None
    return None


#: What a run's last event says about how it ended, in a word.
RUN_STATES = {
    "run_complete": "done",
    "run_failed": "failed",
    "run_cancelled": "stopped",
    "run_paused": "paused",
}


def _run_facts(path: Path) -> dict[str, Any]:
    """What a trace says at both ends: the ask it started with, how it ended,
    how long it took and how many steps it used. Each is left out when the
    trace does not record it, so the page never invents a number."""

    facts: dict[str, Any] = {}
    try:
        with path.open("rb") as handle:
            head = handle.readline(65536)
    except OSError:
        return facts
    try:
        started = json.loads(head.decode("utf-8", "replace"))
    except (ValueError, UnicodeDecodeError):
        started = None
    if isinstance(started, dict):
        ask = " ".join(_first_words(started.get("inputs")).split())
        if ask:
            facts["ask"] = ask[:160]
    last = _last_record(path)
    if isinstance(last, dict):
        facts["state"] = RUN_STATES.get(str(last.get("event", "")), "unfinished")
        execution = last.get("execution")
        if isinstance(execution, dict):
            seconds = execution.get("elapsed_seconds")
            if isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
                facts["seconds"] = round(float(seconds), 2)
            used = execution.get("used")
            steps = used.get("steps") if isinstance(used, dict) else None
            if isinstance(steps, int) and not isinstance(steps, bool):
                facts["steps"] = steps
        error = last.get("error")
        if isinstance(error, dict) and facts.get("state") in ("failed", "paused"):
            because = str(error.get("code") or error.get("type") or "").strip()
            if because:
                facts["because"] = because
    return facts


def _traces(folder: Path) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for directory in (folder, folder / "runs"):
        if not directory.is_dir():
            continue
        for path in directory.glob("*.jsonl"):
            try:
                found.append(
                    {
                        "name": path.relative_to(folder).as_posix(),
                        "modified": path.stat().st_mtime,
                        **_run_facts(path),
                    }
                )
            except OSError:
                continue
    return sorted(found, key=lambda item: float(item["modified"]), reverse=True)[:50]


@dataclass
class Agent:
    id: str
    path: Path

    @property
    def title(self) -> str:
        return self.path.parent.name if self.path.name == "main.kos" else self.path.stem


def describe(agent: Agent, *, detail: bool) -> dict[str, Any]:
    """What the app shows for one agent. A program that does not check is
    still listed, with the reason, so it can be found and fixed."""

    view: dict[str, Any] = {"id": agent.id, "title": agent.title, "path": agent.id}
    try:
        source = agent.path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return {**view, "error": f"Cannot read the file: {exc}"}
    view["about"] = _about(source)
    # The first paragraph alone, for a card: what the program is for, in the
    # author's own words, without the running instructions that follow it.
    view["purpose"] = _about(source, first_only=True) or view["about"]
    try:
        program = _loaded(agent.path)
    except ValueError as exc:
        return {**view, "error": str(exc), **({"source": source} if detail else {})}
    declared = [model for model in program.models if model.provider is None]
    tools = [
        tool
        for tool in program.tools
        if not tool.source.startswith(("memory:", "board:", "world:"))
    ]
    entry = next((w for w in program.workflows if w.name == "main"), None)
    try:
        message_parameter(program, "main")
        chat = True
    except ChatError:
        chat = False
    view.update(
        models=[model.name for model in declared],
        default_model=next((m.name for m in declared if m.default), None),
        memories=[{"name": m.name, "record": m.record} for m in program.memories],
        boards=[{"name": b.name, "record": b.record} for b in program.boards],
        tools=[
            {
                "name": tool.name,
                "source": tool.source,
                "operation": tool.operation,
                "changes": tool.access == "execute",
            }
            for tool in tools
        ],
        changes_world=any(tool.access == "execute" for tool in tools),
        agents=[
            {"name": a.name, "can": list(a.can), "model": a.model}
            for a in program.agents
            if a.name not in (MEMORY_AGENT, BOARD_AGENT, WORLD_AGENT, DIRECT_AGENT)
        ],
        swarms=[
            {
                "name": s.name,
                "agents": list(s.agents),
                "workflow": s.workflow,
                "max_rounds": s.max_rounds,
            }
            for s in program.swarms
        ],
        tests=sum(1 for test in program.tests if not test.live),
        evals=sum(1 for test in program.tests if test.live),
        steps=len(entry.steps) if entry else 0,
        budget=[list(item) for item in entry.budget] if entry else [],
        chat=chat,
        has_main=entry is not None,
        # A program whose main gives back shapes and moves describes an
        # animation, which the app can play.
        scene=entry is not None
        and {"shapes", "moves"}
        <= {
            field.name
            for record in program.records
            if record.name == entry.output_type
            for field in record.fields
        },
    )
    if not detail:
        return view
    example = agent.path.parent / "input.json"
    view.update(
        source=source,
        program_hash=program_identity(program),
        workflows=[
            {
                "name": workflow.name,
                "parameters": [
                    {"name": p.name, "type": p.type_name} for p in workflow.parameters
                ],
                "output": workflow.output_type,
                "budget": [list(item) for item in workflow.budget],
                "approval": workflow.approval_required,
                "steps": [_step_view(program, step) for step in workflow.steps],
            }
            for workflow in sorted(
                program.workflows, key=lambda item: (item.name != "main", item.name)
            )
        ],
        functions=sorted(f.name for f in program.functions if "$" not in f.name),
        records=sorted(record.name for record in program.records),
        record_shapes=[
            {
                "name": record.name,
                "fields": [
                    {"name": field.name, "type": field.type_name}
                    for field in record.fields
                ],
            }
            for record in sorted(program.records, key=lambda item: item.name)
        ],
        test_names=[test.name for test in program.tests if not test.live],
        eval_names=[test.name for test in program.tests if test.live],
        traces=_traces(agent.path.parent),
        example_input=example.read_text(encoding="utf-8") if example.is_file() else "",
    )
    return view


#: Words of the language offered while writing, with what each is for.
WRITING_WORDS = {
    "record": "a shape of data: record Name { field: Type }",
    "fn": "a function: fn name(x: Type) -> Type { return ... }",
    "workflow": "the steps of a program: workflow main(msg: Msg) -> Said { ... }",
    "model": "a model the program may ask: model name { input: A output: B }",
    "tool": "something the program may use, granted by whoever runs it",
    "agent": "which tools may be used together: agent hands { can: [tool] }",
    "memory": "values kept between runs: memory notes of Note",
    "test": 'a test with scripted answers: test "name" { ... }',
    "eval": "like a test, but a real model answers",
    "use_model": "ask a declared model: x = use_model name(text)",
    "execute": "use a tool through an agent: x = execute hands.tool(args)",
    "call": "run another workflow: x = call other(msg)",
    "ask": "let an agent choose its own tools: x = ask scout(text)",
    "classify": 'x = classify text into ["a", "b"]',
    "summarize": "x = summarize text",
    "extract": "x = extract Record from text",
    "decide": "x = decide question given facts",
    "verify": "the answer must pass a check: ... verify ok(x)",
    "retry": "ask again if refused: ... retry 1",
    "escalate": "ask a stronger model if refused: ... escalate strong",
    "otherwise": "what to do if the step fails: ... otherwise fallback(x)",
    "budget": "this workflow's own limit: budget 3 model calls, 60 seconds",
    "parallel": "steps that may run at the same time: parallel { ... }",
    "match": 'choose by a value: match x { case "a" { ... } case _ { ... } }',
    "case": "one branch of a match",
    "require": "require approval: a person must allow this workflow's changes",
    "let": "a name that cannot change: let x = 1",
    "var": "a name that can change: var total = 0",
    "return": "the value a function gives back",
    "if": "if a > b { ... } else { ... }",
    "else": "the other branch of an if",
    "for": "for item in list { ... }, or with: where condition",
    "while": "while count < 10 { ... }",
    "where": "keep only some items: for x in xs where x > 0 { x }",
    "try": "try { ... } otherwise { ... }",
    "fail": 'stop with a reason: fail "why"',
    "expect": 'in a test: expect a.text == "hi"',
    "answers": "in a test: answers model_name: [{...}]",
    "remember": "remember value in notes under key",
    "recall": "x = recall notes under key",
    "true": "",
    "false": "",
    "null": "",
    "and": "",
    "or": "",
    "not": "",
    "Text": "words",
    "Number": "a number",
    "Bool": "true or false",
}


def _sharpen(problem: dict[str, Any], source: str) -> None:
    """Point at the word a problem names, when it is found close by.

    The checker says which function or step a problem is in, and the place
    it gives is that function's name. Most messages also quote the word at
    fault. If that word appears within the next lines, point there instead.
    """

    line = problem.get("line")
    if not isinstance(line, int):
        return
    rows = source.splitlines()
    if not 1 <= line <= len(rows):
        return
    starts = ("fn ", "workflow ", "record ", "test ", "eval ", "tool ", "model ")
    # The declaration the problem is in: from the nearest line above that
    # begins one, to the line before the next.
    first = line
    while first > 1 and not rows[first - 1].startswith(starts):
        first -= 1
    last = first
    while last < len(rows) and not rows[last].startswith(starts):
        last += 1
    quoted = re.findall(r"'([A-Za-z_]\w*)'", str(problem["message"]))
    for word in quoted:
        pattern = re.compile(rf"(?<![\w]){re.escape(word)}(?![\w])")
        for number in range(first, last + 1):
            found = pattern.search(rows[number - 1])
            # Its own name on the declaring line is where the checker
            # already pointed, and says nothing more.
            if found and number != first:
                problem.update(line=number, column=found.start() + 1, length=len(word))
                return


APPROVAL_WAIT_SECONDS = 600
MAX_SOURCE_BYTES = 1024 * 1024
_SWARM = re.compile(r"^swarm\s+\w+\s*\{", re.MULTILINE)
NEW_NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
#: What a skill may be called: its file is this name and `.md`.
SKILL_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")
_DECLARED = re.compile(
    r"^\s*(?:default\s+)?(record|fn|workflow|model|tool|agent|memory|board|swarm)\s+([A-Za-z_]\w*)",
    re.MULTILINE,
)
_FIELD = re.compile(r"\b([A-Za-z_]\w{2,})\s*:")
_CARRYING = frozenset(
    {
        "model_call",
        "model_return",
        "agent_call",
        "agent_return",
        "tool_call",
        "tool_return",
    }
)

_EVENT_KEYS = (
    "event",
    "step",
    "workflow",
    "tool",
    "function",
    "model",
    "agent",
    "source",
    "operation",
    "access",
    "timestamp",
    "round",
)


def _slim(event: dict[str, Any], depth: int) -> dict[str, Any]:
    """An event as the page needs it: what happened, not the whole payload."""

    slim: dict[str, Any] = {key: event[key] for key in _EVENT_KEYS if key in event}
    slim["depth"] = depth
    # How much went out or came back, so the page can draw a large answer
    # as a larger light than a short one.
    carried = event.get("result", event.get("arguments"))
    if carried is not None and slim.get("event") in _CARRYING:
        try:
            slim["size"] = min(len(json.dumps(carried, default=str)), 1_000_000)
        except (TypeError, ValueError):
            pass
    if isinstance(event.get("recovered_from"), dict):
        slim["recovered"] = str(event["recovered_from"].get("message", ""))[:200]
    if "rejected" in event:
        slim["rejected"] = len(event["rejected"])
    if event.get("event") == "agent_plan":
        slim["actions"] = event.get("actions")
    if isinstance(event.get("skills"), list):
        slim["skills"] = [str(skill.get("id", "")) for skill in event["skills"]]
    if isinstance(event.get("votes"), dict):
        slim["votes"] = {
            key: event["votes"].get(key) for key in ("asked", "agreed", "models")
        }
    if isinstance(event.get("usage"), dict):
        slim["tokens"] = event["usage"].get("total_tokens")
    if isinstance(event.get("learned"), dict):
        slim["learned"] = str(event["learned"].get("how", ""))
    if isinstance(event.get("escalated"), dict):
        slim["escalated"] = str(event["escalated"].get("to", ""))
    # What agents say to each other on a board is the conversation the swarm
    # view shows, so a post travels with who said it and a clip of the words.
    arguments = event.get("arguments")
    if (
        event.get("event") == "tool_call"
        and str(event.get("source", "")).startswith("board:")
        and event.get("operation") == "post"
        and isinstance(arguments, dict)
    ):
        body = arguments.get("body")
        words = (
            " ".join(str(value) for value in body.values())
            if isinstance(body, dict)
            else str(body)
        )
        slim["author"] = str(arguments.get("author", ""))
        slim["said"] = words[:600]
    return slim


class _Refused(Exception):
    """The person said no, or did not answer, to something a run asked."""


class _Timed(list):  # type: ignore[type-arg]
    """A run's events, each stamped with when it happened: seconds since the
    run began. The page plays them back at the pace they really had."""

    def __init__(self) -> None:
        super().__init__()
        self.began = time.monotonic()

    def append(self, event: dict[str, Any]) -> None:  # type: ignore[override]
        event.setdefault("at", round(time.monotonic() - self.began, 3))
        super().append(event)


class Job:
    """One run started from the app, followed while it works."""

    def __init__(self, job_id: str, agent_id: str, trace: Path, folder: Path):
        self.id, self.agent_id, self.trace, self.folder = (
            job_id,
            agent_id,
            trace,
            folder,
        )
        self.state = "running"  # running, waiting, done, failed, refused
        self.events: list[dict[str, Any]] = _Timed()
        self.request: dict[str, Any] | None = None
        self.allow: bool | None = None
        self.decision = threading.Event()
        #: Counts this run's questions, so an answer meant for one question
        #: can never be taken as the answer to the next.
        self.asked = 0
        self.lock = threading.Lock()
        self.result: Any = None
        self.text = ""
        self.story: dict[str, Any] | None = None
        self.error = ""
        self.seconds = 0.0


#: Programs already loaded, by entry file, with the files they were read
#: from as they were then. Loading and checking a large agent takes about a
#: second; most requests run an agent nobody has changed since the last one.
_LOADED: dict[Path, tuple[tuple[tuple[str, int, int], ...], Program]] = {}
_LOADED_LOCK = threading.Lock()


def _sources_of(entry: Path) -> tuple[tuple[str, int, int], ...]:
    """Every program file an entry may import, with when it last changed:
    imports never reach outside the entry's own folder."""

    found = []
    for path in sorted(entry.parent.rglob("*.kos")):
        try:
            stat = path.stat()
        except OSError:
            continue
        found.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(found)


def _loaded(path: Path) -> Program:
    """The agent at `path`, loaded and checked, or the same program as last
    time when none of its files has changed."""

    entry = Path(path).absolute()
    sources = _sources_of(entry)
    with _LOADED_LOCK:
        known = _LOADED.get(entry)
    if known is not None and known[0] == sources:
        return known[1]
    program = load_program(entry)
    with _LOADED_LOCK:
        _LOADED[entry] = (sources, program)
    return program


def plain_refusal(program: Program, message: str) -> str:
    """A run refused for want of a grant, said as what to do about it in
    Studio. Any other message is given back as it is."""

    found = re.search(r"Agent tool '([^']+)' has no authorized host binding", message)
    tool = next(
        (item for item in program.tools if found and item.name == found.group(1)),
        None,
    )
    if tool is None:
        return message
    if tool.source == "system:files":
        return (
            "this agent works on files, and no folder is granted yet. Open "
            "Permissions, press Choose a folder, pick the folder it should work "
            "in, press Apply, and ask again."
        )
    if tool.source == "system:shell":
        return (
            "this agent starts programs, such as your tests, and that is not "
            "allowed yet. Open Permissions, turn on Let agents start programs, "
            "press Apply, and ask again."
        )
    return message


class App:
    """The agents under one folder, and what may be done with them."""

    def __init__(
        self,
        root: Path,
        *,
        bind_models: ModelBinder | None = None,
        model_label: str = "",
        allow_folder: Path | None = None,
        sites: tuple[str, ...] = (),
        approved_by: str = "app",
        allow_shell: bool = False,
        mcp: Mapping[str, Sequence[str]] | None = None,
        meaning: Any = None,
        embed_label: str = "",
        in_session: bool = False,
        session_home: Path | None = None,
        pick_folder: Callable[[], str] | None = None,
        outside: Sequence[str] = (),
        outside_within: Path | None = None,
        services: Path | None = None,
    ):
        # The services file of agents that keep running (see
        # kosika.services), shown on the Services page. Named by the person
        # with --services or KOSIKA_SERVICES; without one the page says how.
        named = services or (
            Path(os.environ["KOSIKA_SERVICES"])
            if os.environ.get("KOSIKA_SERVICES")
            else None
        )
        self.services_file = named.resolve() if named is not None else None
        # Outside command-line agents the owner allowed, and the one root
        # they may be shown. With either missing, none is ever asked.
        self.outside = tuple(outside)
        self.outside_within = outside_within
        # How a person picks a folder: the computer's own folder window.
        # A test hands in its own.
        self._pick_folder = pick_folder or native_folder_window
        # The folder last picked there, waiting to be confirmed. Only this
        # one can be granted from the page.
        self._picked: Path | None = None
        self._grant_lock = threading.Lock()
        # With sessions on, each agent works in its own copy of the
        # granted folder, behind a wall. What it does there needs no yes
        # step by step; bringing the result back does.
        self.in_session = in_session and allow_folder is not None
        self.session_home = session_home or default_home()
        self._sessions: dict[str, Session] = {}
        self._brand: dict[str, Any] | None = None
        # Search by meaning, when this person named an embedding model.
        self.meaning = meaning
        self.embed_label = embed_label
        # MCP servers this person named. Each is started when first needed
        # and kept until the app stops.
        self.mcp = MCPHub(mcp) if mcp else None
        self.sites = sites
        # Starting programs is its own grant, on top of the folder they run
        # in. Even then every start waits for a yes to that exact command.
        self.allow_shell = allow_shell and allow_folder is not None
        self.root = root.resolve()
        self.bind_models = bind_models
        self.model_label = model_label
        self.allow_folder = allow_folder
        self.token = secrets.token_urlsafe(24)
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        self._jobs_lock = threading.Lock()
        self.approved_by = approved_by
        self._kosi_gate: Any = None
        self.kosi_talk = kosi_chat.Talk()  # this Studio's talk with Kosi, in memory only
        self._kosi_gate_lock = threading.Lock()

    def kosi_gate(self) -> Any:
        """Kosi's approval gate (kosi_gate.py): one per running Studio, so a
        restart forgets every waiting yes."""

        with self._kosi_gate_lock:
            if self._kosi_gate is None:
                from .kosi_gate import Gate, studio_actions

                self._kosi_gate = Gate(studio_actions(self))
            return self._kosi_gate

    def _purpose(self, card: dict[str, Any]) -> str:
        """What an agent is for: the first paragraph of the comment at the
        top of its program. The rest of that comment is how to run it, which
        only blurs the choice between agents."""

        try:
            source = self.agent(card["id"]).path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError, AppError):
            return str(card.get("about", ""))
        return _about(source, first_only=True) or str(card.get("about", ""))

    def route(self, text: str) -> dict[str, Any]:
        """Which agent a request should go to, and why. Nothing is run."""

        text = text.strip()
        if not text:
            raise AppError("Say what you want first.")
        cards = [describe(agent, detail=False) for agent in self.agents().values()]
        candidates = [
            Candidate(card["id"], card["title"], self._purpose(card))
            for card in cards
            if card.get("chat") and not card.get("error")
        ]
        if not candidates:
            raise AppError("No agent in this folder can be talked to.", 404)

        def answer(candidate: Candidate, why: str) -> dict[str, Any]:
            return {"agent": candidate.agent_id, "title": candidate.title, "why": why}

        if len(candidates) == 1:
            return answer(candidates[0], "it is the only agent here you can talk to")
        chosen: Candidate | None = None
        if self.bind_models is not None:
            system_words, question = route_question(candidates, text)
            try:
                program = _loaded(self.agent(candidates[0].agent_id).path)
                provider = next(iter(self.bind_models(program).values()), None)
                if provider is not None:
                    said = provider.complete(
                        ModelRequest(
                            messages=(
                                ChatMessage(role="system", content=system_words),
                                ChatMessage(role="user", content=question),
                            ),
                            temperature=0,
                            max_output_tokens=40,
                            json_object=True,
                        )
                    )
                    chosen = read_route(candidates, said.content)
            except (ModelProviderError, ValueError, OSError):
                chosen = None
        if chosen is not None:
            return answer(
                chosen, "the model chose it from what each agent says it does"
            )
        worded = by_words(candidates, text)
        if worded is not None:
            found = next(c for c in candidates if c.agent_id == worded.agent_id)
            return answer(found, worded.why)
        first = next(
            (c for c in candidates if c.agent_id == self.assistant(cards)),
            candidates[0],
        )
        return answer(first, "nothing pointed to one agent, so this is the usual one")

    def pick_folder(self) -> dict[str, Any]:
        """Open the folder window. What is picked is remembered, not yet
        granted: the person still has to confirm it."""

        picked = self._pick_folder()
        if not picked:
            return {"folder": ""}
        folder = Path(picked)
        if not folder.is_dir():
            raise AppError(f"{picked} is not a folder", 422)
        problem = too_wide(folder)
        if problem is not None:
            raise AppError(problem, 422)
        self._picked = folder.resolve()
        return {"folder": str(self._picked)}

    def grant(self, body: dict[str, Any]) -> dict[str, Any]:
        """Change what agents may touch: the folder, starting programs, and
        working in a session.

        `folder` is "keep", "none", or "picked", which means the folder last
        chosen in the folder window. No other folder can be named here.
        """

        # One change at a time: checking that sessions can work takes a few
        # seconds, and a second answer must not be decided on what the
        # first one found.
        with self._grant_lock:
            return self._grant(body)

    def _grant(self, body: dict[str, Any]) -> dict[str, Any]:
        choice = body.get("folder", "keep")
        if choice not in ("keep", "none", "picked"):
            raise AppError("folder must be keep, none or picked")
        with self._jobs_lock:
            busy = any(
                job.state in ("running", "waiting") for job in self._jobs.values()
            )
        if busy:
            raise AppError(
                "An agent is working. Change this when it has finished.", 409
            )
        if self._sessions:
            raise AppError(
                "A session is open. Bring its changes back or throw it away "
                "first, in the agent's Session tab.",
                409,
            )
        if choice == "picked" and self._picked is None:
            raise AppError("Choose a folder first.", 409)
        folder = (
            self.allow_folder
            if choice == "keep"
            else None
            if choice == "none"
            else self._picked
        )
        shell = body.get("shell") is True and folder is not None
        sessions = body.get("sessions") is True and folder is not None
        if sessions and not self.in_session:
            problem = sessions_unavailable()
            if problem is not None:
                raise AppError(problem, 422)
        with self._lock:
            self.allow_folder = folder
            self.allow_shell = shell
            self.in_session = sessions
            if choice == "picked":
                self._picked = None
        return {
            "allow_folder": str(folder) if folder else "",
            "shell": shell,
            "sessions": sessions,
        }

    def kosi_runs(self) -> list[dict[str, Any]]:
        """Every recorded run of every agent, for Kosi's dive."""

        runs: list[dict[str, Any]] = []
        for agent in self.agents().values():
            folder = agent.path.parent
            for trace in _traces(folder):
                runs.append({"path": folder / trace["name"], "agent": agent.id})
        return runs

    def agents(self) -> dict[str, Agent]:
        return {
            agent.id: agent
            for agent in (
                Agent(path.relative_to(self.root).as_posix(), path)
                for path in find_agents(self.root)
            )
        }

    def agent(self, agent_id: str) -> Agent:
        found = self.agents().get(agent_id)
        if found is None:
            raise AppError("No such agent in this folder", 404)
        return found

    def _cards(self) -> list[dict[str, Any]]:
        """Every agent's card. Reading and checking every program took
        twelve seconds and more on a big folder, on every page Studio drew;
        a card is now kept until its folder's programs or Kosika itself
        change, in memory and on this computer, so a restart is fast too."""

        agents = list(self.agents().values())
        here = Path(__file__).resolve().parent

        def stamp(path: Path) -> list[Any]:
            files = sorted(path.parent.glob("*.kos"))
            return [[str(f), f.stat().st_mtime_ns, f.stat().st_size] for f in files]

        try:
            engine = max(
                p.stat().st_mtime_ns
                for p in [*here.glob("*.py"), *here.glob("std/*.kos")]
            )
        except ValueError:
            engine = 0
        store = Path.home() / ".kosika" / "studio-cards.json"
        kept = getattr(self, "_card_cache", None)
        if kept is None:
            try:
                kept = json.loads(store.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                kept = {}
            self._card_cache = kept
        cards, changed = [], False
        for agent in agents:
            key = str(agent.path)
            mark = [engine, stamp(agent.path)]
            entry = kept.get(key)
            if isinstance(entry, dict) and entry.get("mark") == mark:
                cards.append(entry["card"])
                continue
            card = describe(agent, detail=False)
            kept[key] = {"mark": mark, "card": card}
            cards.append(card)
            changed = True
        if changed:
            try:
                store.parent.mkdir(parents=True, exist_ok=True)
                store.write_text(json.dumps(kept), encoding="utf-8")
            except (OSError, TypeError, ValueError):
                pass
        return cards

    def overview(self) -> dict[str, Any]:
        cards = self._cards()
        return {
            "root": str(self.root),
            "can_run": self.bind_models is not None,
            "model": self.model_label,
            "allow_folder": str(self.allow_folder) if self.allow_folder else "",
            "sites": list(self.sites),
            "shell": self.allow_shell,
            "outside": list(self.outside) if self.outside_within else [],
            "embed": self.embed_label,
            "sessions": self.in_session,
            "mcp": self.mcp.names if self.mcp else [],
            "starters": [kind for kind in KINDS if kind != "hello"],
            "agents": cards,
            "assistant": self.assistant(cards),
        }

    def assistant(self, cards: list[dict[str, Any]] | None = None) -> str:
        """The agent the app opens on: one that can be chatted with,
        preferring a folder named `assistant`."""

        if cards is None:
            cards = [describe(a, detail=False) for a in self.agents().values()]
        chatty = [card["id"] for card in cards if card.get("chat")]
        named = [item for item in chatty if "assistant" in item.lower()]
        return (named or chatty or [""])[0]

    def tests(self, agent_id: str) -> dict[str, Any]:
        agent = self.agent(agent_id)
        try:
            results = run_tests(_loaded(agent.path))
        except ValueError as exc:
            raise AppError(str(exc)) from exc
        return {"results": [result.to_dict() for result in results]}

    def story(self, agent_id: str, trace: str) -> dict[str, Any]:
        agent = self.agent(agent_id)
        if trace not in {item["name"] for item in _traces(agent.path.parent)}:
            raise AppError("No such run for this agent", 404)
        try:
            return build_story(read_trace(agent.path.parent / trace))
        except StoryError as exc:
            raise AppError(str(exc)) from exc

    def start(self, agent_id: str, body: dict[str, Any]) -> Job:
        """Begin one run of the agent's `main` and return at once.

        The run happens on its own thread. Its events can be followed with
        `poll` while it works, and if it reaches an action that changes the
        world it stops and waits for `decide`.
        """

        if self.bind_models is None:
            raise AppError(
                "This app was started without a model, so it can show and "
                "test agents but not run them. Start it with --model NAME.",
                403,
            )
        agent = self.agent(agent_id)
        try:
            program = _loaded(agent.path)
            if isinstance(body.get("text"), str):
                parameter, _ = message_parameter(program, "main")
                inputs: dict[str, Any] = {parameter: {"text": body["text"]}}
            elif isinstance(body.get("inputs"), dict):
                inputs = body["inputs"]
            else:
                raise AppError("Send either text or inputs")
            folder = agent.path.parent
            runs = folder / "runs"
            runs.mkdir(exist_ok=True)
            trace = (
                runs / f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}.jsonl"
            )
            tools = self._tools(program, folder)
            models = self.bind_models(program)
        except AppError:
            raise
        except (RuntimeError, ValueError, PermissionError, OSError) as exc:
            raise AppError(f"The run could not start: {exc}", 422) from exc
        job = Job(secrets.token_urlsafe(9), agent_id, trace, folder)
        with self._jobs_lock:
            # Keep the last few, so a page that reloads can still read them.
            for old in list(self._jobs)[:-20]:
                del self._jobs[old]
            self._jobs[job.id] = job
        threading.Thread(
            target=self._work, args=(job, program, inputs, models, tools), daemon=True
        ).start()
        return job

    def _tools(self, program: Program, folder: Path) -> dict[str, Any]:
        """What a run may reach. A tool that changes the world, or starts a
        program, may be bound, and still cannot run until this person allows
        that one call: the runtime refuses it without an approval."""

        return {
            **bind_system_tools(
                program,
                folder=self.allow_folder,
                sites=self.sites,
                allow_shell=self.allow_shell,
                meaning=self.meaning,
                session=self._session_for(program, folder),
                # The Services page's file, so an agent such as the steward
                # can say what is running, and pause one with a yes.
                services=self.services_file,
            ),
            **bind_memory_tools(program, folder / "memory"),
            **bind_mcp_tools(program, self.mcp),
            **self._outside_tools(program, folder),
            # The agent's own skills give `check_files` their rules.
            **bind_kosika_tools(program, load_skill_notes(folder / SKILLS_FOLDER)),
        }

    def _outside_tools(self, program: Program, folder: Path) -> dict[str, Any]:
        """The program's way of asking an outside agent, when the owner has
        allowed one and the granted folder is inside the root named for
        them. Otherwise the tool stays unreachable, like any ungranted one.

        The outside agent works in a copy of the folder the agent's own
        file tools use, so what it proposes fits what they would write.
        """

        from . import outside as outside_agents

        granted, within = self.allow_folder, self.outside_within
        if not self.outside:
            return {}
        # A folder may be shown only when one is granted inside the root the
        # owner named. A question alone shows no folder and needs neither.
        if (
            granted is None
            or within is None
            or not outside_agents.inside(granted, within)
        ):
            return {
                name: bound
                for name, bound in bind_outside_tools(
                    program, self._outside_answer
                ).items()
                if any(
                    tool.name == name and tool.operation == "answer"
                    for tool in program.tools
                )
            }
        session = self._session_for(program, folder)
        root = session.work if session is not None else granted
        catalog = load_skill_notes(folder / SKILLS_FOLDER)

        def with_skills(text: str) -> str:
            """What is asked, followed by the agent's skills that fit it. An
            outside agent has not read them; they are the owner's know-how
            for this kind of work, and it is held to their rules after."""

            know_how = skills_text(pick_skills(catalog, text)) if len(catalog) else ""
            return text + ("\n\n" + know_how if know_how else "")

        def choices(wanted: str) -> list[str]:
            """The outside agents to try, in order: the one named; with no
            name, every one that can be asked; with `not:NAME`, every one
            but that, so that a change is not reviewed by its author. One
            that fails, having used up its allowance say, is passed over
            for the next."""

            ready = outside_agents.installed(self.outside)
            if self._outside_runner is not None:
                ready = list(self.outside)
            if wanted.startswith("not:"):
                return [name for name in ready if name != wanted[4:]]
            return [wanted] if wanted else ready

        def first_that_answers(wanted: str, asking: Any) -> Any:
            """Ask each choice in turn until one answers. With none, the
            last refusal is raised, or a plain one if there was nobody."""

            refusal: outside_agents.OutsideError | None = None
            for name in choices(wanted):
                try:
                    return asking(name)
                except outside_agents.OutsideError as exc:
                    refusal = exc
            raise refusal or outside_agents.OutsideError(
                "None of the outside agents allowed here is installed."
            )

        def ask(tool: Any, arguments: dict[str, Any]) -> dict[str, Any]:
            wanted = str(arguments.get("agent", "")).strip().lower()
            if tool.operation == "answer":
                return self._outside_answer(tool, arguments)
            if tool.operation == "review":
                try:
                    if not choices(wanted):
                        raise outside_agents.OutsideError(
                            "There is no second outside agent to review it."
                        )
                    read = first_that_answers(
                        wanted,
                        lambda name: outside_agents.review(
                            name,
                            str(arguments.get("text", "")),
                            [
                                outside_agents.Change(
                                    str(item.get("path", "")),
                                    str(item.get("text", "")),
                                    str(item.get("before", "")),
                                    item.get("exists") is True,
                                )
                                for item in arguments.get("files") or []
                                if isinstance(item, dict)
                            ],
                            root,
                            within=root,
                            allowed=self.outside,
                            runner=self._outside_runner,
                        ),
                    )
                except outside_agents.OutsideError as exc:
                    return {"ok": False, "agent": "", "said": str(exc)}
                return {"ok": True, "agent": read.agent, "said": read.said}
            try:
                found = first_that_answers(
                    wanted,
                    lambda name: outside_agents.propose(
                        name,
                        with_skills(str(arguments.get("text", ""))),
                        root,
                        # The limit is on the folder the owner granted; the
                        # session's copy of it stands in the same place.
                        within=root,
                        allowed=self.outside,
                        runner=self._outside_runner,
                    ),
                )
            except outside_agents.OutsideError as exc:
                return {"ok": False, "agent": "", "said": str(exc), "files": []}
            said = found.said
            if found.left_out:
                said += "\nNot offered: " + "; ".join(found.left_out) + "."
            return {
                "ok": True,
                "agent": found.agent,
                "said": said,
                "files": [
                    {
                        "path": change.path,
                        "text": change.text,
                        "before": change.before,
                        "exists": change.existed,
                    }
                    for change in found.changes
                ],
            }

        return bind_outside_tools(program, ask)

    def _outside_answer(self, _tool: Any, arguments: dict[str, Any]) -> dict[str, Any]:
        """Ask the allowed outside agents a question, the named one or each
        in turn until one answers. They are shown no folder."""

        from . import outside as outside_agents

        wanted = str(arguments.get("agent", "")).strip().lower()
        ready = (
            list(self.outside)
            if self._outside_runner is not None
            else outside_agents.installed(self.outside)
        )
        refusal = "None of the outside agents allowed here is installed."
        for name in [wanted] if wanted else ready:
            try:
                agent, text = outside_agents.answer(
                    name,
                    str(arguments.get("text", "")),
                    allowed=self.outside,
                    runner=self._outside_runner,
                )
            except outside_agents.OutsideError as exc:
                refusal = str(exc)
                continue
            return {"ok": True, "agent": agent, "text": text}
        return {"ok": False, "agent": "", "text": refusal}

    #: How an outside agent is started; a test puts its own here.
    _outside_runner: Any = None

    @staticmethod
    def _session_key(folder: Path) -> str:
        return hashlib.sha256(str(folder.resolve()).encode("utf-8")).hexdigest()[:12]

    def _session_for(self, program: Program, folder: Path) -> Session | None:
        """This agent's session, made when it first needs one. Only an agent
        with file or shell tools has anything to wall off."""

        if not self.in_session or self.allow_folder is None:
            return None
        if not any(
            tool.source in ("system:files", "system:shell") for tool in program.tools
        ):
            return None
        key = self._session_key(folder)
        if key not in self._sessions:
            try:
                self._sessions[key] = Session(
                    self.allow_folder, self.session_home, name=key
                )
            except (SessionError, OSError) as exc:
                raise AppError(f"No session: {exc}", 422) from exc
        return self._sessions[key]

    def session(self, agent_id: str) -> dict[str, Any]:
        """What is waiting in this agent's session to be brought back."""

        agent = self.agent(agent_id)
        found = self._sessions.get(self._session_key(agent.path.parent))
        view: dict[str, Any] = {
            "on": self.in_session,
            "open": found is not None,
            "system": system_name(),
        }
        if found is not None:
            changes = found.changes()
            view.update(
                folder=str(found.folder),
                count=len(changes),
                changes=[
                    {"path": c.path, "kind": c.kind, "bytes": c.bytes}
                    for c in changes[:500]
                ],
            )
        return view

    def session_file(self, agent_id: str, path: str) -> dict[str, Any]:
        """What changed inside one of the session's files."""

        agent = self.agent(agent_id)
        found = self._sessions.get(self._session_key(agent.path.parent))
        if found is None:
            raise AppError("This agent has no open session", 409)
        try:
            return dict(found.show(path))
        except SessionError as exc:
            raise AppError(str(exc), 404) from exc

    def end_session(
        self, agent_id: str, keep: bool, paths: list[str] | None = None
    ) -> dict[str, Any]:
        """Bring the session's changes into the real folder, or throw them
        away. Either way the session ends. This is the person's yes or no.

        With `paths`, only those changed files are brought back; the rest
        are thrown away with the session.
        """

        agent = self.agent(agent_id)
        key = self._session_key(agent.path.parent)
        found = self._sessions.get(key)
        if found is None:
            raise AppError("This agent has no open session", 409)
        with self._lock:
            waiting = [change.path for change in found.changes()]
            if keep and paths is not None:
                unknown = sorted(set(paths) - set(waiting))
                if unknown:
                    # Nothing is brought back and the session stays open.
                    raise AppError(
                        "Not among the session's changes: " + ", ".join(unknown[:5]),
                        422,
                    )
            try:
                applied = found.apply(paths) if keep else []
            except (SessionError, OSError) as exc:
                raise AppError(f"Could not bring the changes back: {exc}", 422) from exc
            found.discard()
            del self._sessions[key]
        brought = [change.path for change in applied]
        return {
            "kept": keep,
            "applied": brought,
            "left": [path for path in waiting if path not in brought] if keep else [],
        }

    def _skills_folder(self, agent_id: str) -> Path:
        return self.agent(agent_id).path.parent / SKILLS_FOLDER

    def _sweep_targets(self) -> list[tuple[str, Path]]:
        from .agents_home import agents_home

        folder = agents_home() / "agents"
        return [(path.parent.name if path.name == "main.kos" else path.stem, path)
                for path in (find_agents(folder) if folder.is_dir() else [])]

    def proposals(self) -> dict[str, Any]:
        """kosika-agents' proposer, fed what Studio sees for real: the last
        test sweep of every agent, programs that do not check or have no
        tests, and the parts Kosi lists as not connected. Proposes only."""

        from . import kosi_door, proposals

        described = [{**describe(Agent(id=title, path=path), detail=False), "title": title}
                     for title, path in self._sweep_targets()]
        sweep = proposals.last_sweep()
        lines = proposals.evidence(described, kosi_door.live_caps(), sweep, proposals.skill_untested())
        try:
            said = proposals.propose(lines)
        except Exception as exc:  # noqa: BLE001 - the page says why, in words
            said = {"said": "", "error": "The proposer did not run: " + str(exc).splitlines()[0]}
        return {**said, "lines": lines, "sweep": {"last": {k: v for k, v in (sweep or {}).items() if k != "agents"} or None,
                                                   **proposals.sweep_state()}}

    def start_test_sweep(self) -> dict[str, Any]:
        from . import proposals

        targets = self._sweep_targets()
        if not targets:
            raise AppError("No agents to test: kosika-agents was not found.", 404)
        return {"started": proposals.start_sweep(targets), **proposals.sweep_state()}

    def agents_skill_pages(self) -> list[dict[str, str]]:
        """kosika-agents' skill pages (skills/NAME/SKILL.md): what each agent
        does, its own rating and what it says is untested, for Kosi's Skills
        part."""

        from .agents_home import agents_home

        pages = []
        for page in sorted((agents_home() / "skills").glob("*/SKILL.md")):
            try:
                text = page.read_text(encoding="utf-8")
            except OSError:
                continue
            said = re.search(r"^description:\s*(.+)$", text, re.M)
            rating = re.search(r"^## Rating\s*\n\s*(\d+/10)", text, re.M)
            untested = re.search(r"^Untested:\s*(.+)$", text, re.M)
            pages.append({"name": page.parent.name, "what": said.group(1).strip() if said else "",
                          "rating": rating.group(1) if rating else "",
                          "untested": untested.group(1).strip() if untested else ""})
        return pages

    def skills(self) -> dict[str, Any]:
        """Every skill in the app's folder, gathered by the folder whose
        agents it serves. A skill is a note of know-how beside a program:
        it is picked by the words of a request and given to the model, and
        its checks are rules a file made under it must keep. A note that
        cannot be read is still listed, with the reason."""

        places: dict[Path, dict[str, Any]] = {}
        for agent in self.agents().values():
            folder = agent.path.parent / SKILLS_FOLDER
            place = places.setdefault(
                folder,
                {
                    "id": agent.id,
                    "title": agent.path.parent.name
                    if agent.path.parent != self.root
                    else "this folder",
                    "agents": [],
                    "skills": [],
                },
            )
            place["agents"].append(agent.title)
        for folder, place in places.items():
            for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
                if not path.is_file():
                    continue
                item: dict[str, Any] = {"name": path.stem}
                try:
                    item["text"] = path.read_text(encoding="utf-8")[:MAX_SKILL_BYTES]
                    skill = load_skill_note(path)
                    item.update(
                        summary=skill.summary,
                        when=list(skill.keywords),
                        files=list(skill.files),
                        checks=list(skill.checks),
                    )
                except (SkillCatalogError, OSError, UnicodeDecodeError) as exc:
                    item.setdefault("text", "")
                    item["error"] = str(exc)
                place["skills"].append(item)
        return {"places": list(places.values())}

    def try_skills(self, agent_id: str, text: str) -> dict[str, Any]:
        """Which of an agent's skills a request would pick, and the words
        that pick each. No model is asked and nothing is run."""

        try:
            catalog = load_skill_notes(self._skills_folder(agent_id))
        except SkillCatalogError as exc:
            raise AppError(str(exc), 422) from exc
        picked = pick_skills(catalog, text) if len(catalog) else None
        return {
            "picked": [
                {"name": name, "why": why}
                for name, why in (picked.reasons if picked else ())
            ]
        }

    def check_skill(self, name: str, text: str) -> dict[str, Any]:
        """Would this text be a skill Kosika can read? Nothing is written."""

        if not SKILL_NAME.fullmatch(name or ""):
            return {
                "ok": False,
                "error": "Name it with lowercase letters, digits and dashes "
                "(for example: page-motion)",
            }
        if len(text.encode("utf-8")) > MAX_SKILL_BYTES:
            return {"ok": False, "error": "A skill may be at most 64 KiB."}
        with tempfile.TemporaryDirectory(prefix="kosika-skill-") as scratch:
            path = Path(scratch) / f"{name}.md"
            path.write_text(text, encoding="utf-8", newline="")
            try:
                skill = load_skill_note(path)
            except SkillCatalogError as exc:
                return {"ok": False, "error": str(exc)}
        return {
            "ok": True,
            "summary": skill.summary,
            "when": list(skill.keywords),
            "files": list(skill.files),
            "checks": list(skill.checks),
        }

    def save_skill(self, agent_id: str, name: str, text: str) -> dict[str, Any]:
        """Write a skill beside an agent. The page's own Save button is the
        yes: this is the person editing their own note. A note Kosika cannot
        read is not saved, because one unreadable note would stop every
        skill beside that agent from being used."""

        folder = self._skills_folder(agent_id)
        checked = self.check_skill(name, text)
        if not checked["ok"]:
            raise AppError(checked["error"], 422)
        try:
            folder.mkdir(exist_ok=True)
            (folder / f"{name}.md").write_text(text, encoding="utf-8", newline="")
        except OSError as exc:
            raise AppError(f"Could not save: {exc}", 422) from exc
        return {"saved": True, **checked}

    def mcp_tools(self) -> dict[str, Any]:
        """Every granted MCP server with the tools it offers, and for each
        tool the Kosika text that declares it."""

        servers = []
        for name in self.mcp.names if self.mcp else []:
            assert self.mcp is not None
            entry: dict[str, Any] = {
                "name": name,
                "command": " ".join(self.mcp.servers[name]),
            }
            try:
                entry["tools"] = [
                    {
                        "name": tool["name"],
                        "description": tool["description"][:600],
                        "read_only": tool["read_only"],
                        "declaration": declaration(name, tool),
                    }
                    for tool in self.mcp.tools(name)
                ]
            except ValueError as exc:
                entry["error"] = str(exc)
            servers.append(entry)
        return {"servers": servers}

    def close(self) -> None:
        if self.mcp is not None:
            self.mcp.close()

    @staticmethod
    def _show_writing(job: Job, models: Mapping[str, ModelProvider]) -> None:
        """Let the page show an answer while the model writes it."""

        def wrote(piece: str) -> None:
            job.events.append({"event": "model_text", "text": piece, "depth": 0})

        for provider in models.values():
            if hasattr(provider, "on_text"):
                setattr(provider, "on_text", wrote)

    def start_swarm(self, agent_id: str, body: dict[str, Any]) -> Job:
        """Begin one run of a declared swarm. A swarm runs only with a yes
        to that swarm, which the page asks for before calling this."""

        if self.bind_models is None:
            raise AppError("This app was started without a model.", 403)
        if body.get("allow") is not True:
            raise AppError("A swarm runs only after you allow it", 403)
        agent = self.agent(agent_id)
        try:
            program = _loaded(agent.path)
            name = str(body.get("swarm", ""))
            if name not in [swarm.name for swarm in program.swarms]:
                raise AppError("No such swarm in this program", 404)
            inputs = body.get("inputs")
            if not isinstance(inputs, dict):
                raise AppError("Send the swarm's inputs as an object")
            folder = agent.path.parent
            tools = self._tools(program, folder)
            models = self.bind_models(program)
        except AppError:
            raise
        except (RuntimeError, ValueError, PermissionError, OSError) as exc:
            raise AppError(f"The swarm could not start: {exc}", 422) from exc
        job = Job(secrets.token_urlsafe(9), agent_id, folder / "swarm", folder)
        with self._jobs_lock:
            for old in list(self._jobs)[:-20]:
                del self._jobs[old]
            self._jobs[job.id] = job

        def work() -> None:
            started = time.monotonic()
            self._show_writing(job, models)
            try:
                with (
                    self._lock,
                    tempfile.TemporaryDirectory(prefix="kosika-app-") as scratch,
                ):
                    outcome = run_swarm(
                        program,
                        name,
                        approval=SwarmApproval(
                            swarm_plan_hash(program, name),
                            self.approved_by,
                            "approved in Kosika Studio",
                        ),
                        ledger=ApprovalLedger(Path(scratch) / "ledger.sqlite"),
                        inputs=inputs,
                        model_bindings=models,
                        tool_bindings=tools,
                        collect_events=False,
                        on_event=lambda event, depth: job.events.append(
                            _slim(event, depth)
                        ),
                    )
                summary = outcome.to_dict()
                job.result = {
                    "result": summary["result"],
                    "rounds": len(summary["rounds"]),
                    "ended": summary["terminated_by"],
                    "counts": summary["counts"],
                }
                job.state = "done"
            except (RuntimeError, ValueError, PermissionError, OSError) as exc:
                job.error = f"The swarm did not finish: {exc}"
                job.state = "failed"
            finally:
                job.seconds = round(time.monotonic() - started, 1)

        threading.Thread(target=work, daemon=True).start()
        return job

    # ---- building agents in the window

    def check_source(self, agent_id: str, source: str) -> dict[str, Any]:
        """Would this text be a valid program in that agent's place? Nothing
        is written: the text stands in for the file while it is checked."""

        agent = self.agent(agent_id)
        try:
            program = load_program(agent.path, source_overrides={agent.path: source})
            check_tests(program)
        except (ValueError, TypeError) as exc:
            return {"ok": False, "error": str(exc)}
        return {
            "ok": True,
            "workflows": len(program.workflows),
            "tests": len(program.tests),
        }

    def assist(self, agent_id: str, source: str) -> dict[str, Any]:
        """Help while writing: where the first problem is, and the words that
        could come next. The words are the language's own, its built-in
        methods, and the names declared in this text. No model is asked.
        Nothing is written."""

        agent = self.agent(agent_id)
        if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise AppError("The program is larger than 1 MiB")
        problem: dict[str, Any] | None = None
        try:
            program = load_program(agent.path, source_overrides={agent.path: source})
            check_tests(program)
        except (ValueError, TypeError) as exc:
            try:
                tokens = lex(source)
            except ValueError:
                tokens = []
            found = diagnostic_from_exception(
                exc, anchors=anchors_for(tokens) if tokens else None, path=agent.id
            )
            message = found.message
            prefix = f"{agent.path}: "
            if message.startswith(prefix):
                message = message[len(prefix) :]
            problem = {
                "message": message,
                "code": found.code,
                "line": found.span.start_line + 1 if found.span else None,
                "column": found.span.start_character + 1 if found.span else None,
                "length": (
                    max(1, found.span.end_character - found.span.start_character)
                    if found.span and found.span.end_line == found.span.start_line
                    else 1
                ),
            }
            _sharpen(problem, source)
        words: dict[str, dict[str, str]] = {
            word: {"label": word, "kind": "word", "detail": detail}
            for word, detail in WRITING_WORDS.items()
        }
        for method in METHODS:
            given = ", ".join(name for name, _ in method.parameters)
            words.setdefault(
                method.name,
                {
                    "label": method.name,
                    "kind": "method",
                    "detail": f"value.{method.name}({given})",
                },
            )
        for match in _DECLARED.finditer(source):
            kind, name = match.group(1), match.group(2)
            words[name] = {
                "label": name,
                "kind": kind,
                "detail": f"{kind} declared in this file",
            }
        for match in _FIELD.finditer(source):
            words.setdefault(
                match.group(1),
                {
                    "label": match.group(1),
                    "kind": "field",
                    "detail": "a field or name in this file",
                },
            )
        return {
            "ok": problem is None,
            "problem": problem,
            "words": sorted(words.values(), key=lambda w: w["label"].lower()),
        }

    def save_source(self, agent_id: str, source: str) -> dict[str, Any]:
        """Write the program's text. The page's own Save button is the yes:
        this is the person editing their own file. A text that does not
        check is still saved, as an editor would, and the answer says so."""

        agent = self.agent(agent_id)
        if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise AppError("The program is larger than 1 MiB")
        checked = self.check_source(agent_id, source)
        try:
            agent.path.write_text(source, encoding="utf-8", newline="")
        except OSError as exc:
            raise AppError(f"Could not save: {exc}", 422) from exc
        return {"saved": True, **checked}

    def look(self) -> str:
        """Studio's look as look.kos writes it, made once and kept. If it
        cannot be made the page keeps its own older look."""

        if getattr(self, "_look", None) is None:
            try:
                with tempfile.TemporaryDirectory(prefix="kosika-look-") as scratch:
                    made = run(load_program(LOOK), "main", Path(scratch) / "run.jsonl", inputs={"a": {"name": "clear"}})
                made = made.get("made", made)
                self._look = str(made["css"]) if not made.get("problems") else ""
            except (ValueError, RuntimeError, OSError, KeyError):
                self._look = ""
        return self._look

    def page(self) -> bytes:
        """Studio's page, with its look put in."""

        page = PAGE.read_text(encoding="utf-8")
        css = self.look()
        if css:
            page = page.replace("</head>", "<style id=\"kosika-look\">" + css + "</style>\n</head>", 1)
        return page.encode("utf-8")

    def brand(self) -> dict[str, Any]:
        """Studio's own moving mark. It is not a stored picture: the Kosika
        program beside the page is run, and the scene it describes is
        drawn. Made once and kept."""

        if self._brand is None:
            try:
                with tempfile.TemporaryDirectory(prefix="kosika-brand-") as scratch:
                    made = run(
                        load_program(BRAND),
                        "main",
                        Path(scratch) / "run.jsonl",
                        inputs={},
                    )
                self._brand = {
                    "ok": True,
                    "svg": to_svg(made, backdrop=False),
                    "seconds": made["seconds"],
                }
            except (ValueError, RuntimeError, OSError) as exc:
                # The page falls back to a plain letter.
                self._brand = {"ok": False, "error": str(exc)}
        return self._brand

    def project(self) -> dict[str, Any]:
        """Everything in this folder in one list, with suggestions that
        come from rules, never from a model."""

        # Indexing every program took forty seconds and more; the index is
        # kept until a program in the folder, or Kosika itself, changes.
        agents = list(self.agents().values())
        here = Path(__file__).resolve().parent
        try:
            engine = max(
                p.stat().st_mtime_ns
                for p in [*here.glob("*.py"), *here.glob("std/*.kos")]
            )
        except ValueError:
            engine = 0
        mark = [engine] + sorted(
            [str(f), f.stat().st_mtime_ns, f.stat().st_size]
            for agent in agents
            for f in agent.path.parent.glob("*.kos")
        )
        store = Path.home() / ".kosika" / "studio-project.json"
        kept = getattr(self, "_project_cache", None)
        if kept is None:
            try:
                kept = json.loads(store.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                kept = {}
        if kept.get("root") == str(self.root) and kept.get("mark") == mark:
            self._project_cache = kept
            return kept["index"]
        index = project_index([(agent.id, agent.title, agent.path) for agent in agents])
        kept = {"root": str(self.root), "mark": mark, "index": index}
        self._project_cache = kept
        try:
            store.parent.mkdir(parents=True, exist_ok=True)
            store.write_text(json.dumps(kept), encoding="utf-8")
        except (OSError, TypeError, ValueError):
            pass
        return index

    def scene(self, agent_id: str, inputs: dict[str, Any]) -> dict[str, Any]:
        """Run a program that describes an animation, and give back the
        picture to play or what is wrong with the description. Only plain
        code is run here: no model is asked and no tool is reachable, so
        nothing needs a yes."""

        agent = self.agent(agent_id)
        try:
            program = _loaded(agent.path)
            with tempfile.TemporaryDirectory(prefix="kosika-scene-") as scratch:
                made = run(program, "main", Path(scratch) / "run.jsonl", inputs=inputs)
        except (ValueError, RuntimeError, OSError) as exc:
            raise AppError(f"The scene could not be made: {exc}", 422) from exc
        return self.draw_scene(agent_id, made)

    def draw_scene(self, agent_id: str, made: Any) -> dict[str, Any]:
        """The picture for a scene that is already made, such as the result
        of a run in which a model took part. It is checked like any other."""

        agent = self.agent(agent_id)
        problems = check_scene(made)
        if problems:
            return {"ok": False, "problems": problems[:30]}
        return {
            "ok": True,
            "svg": to_svg(made),
            "page": to_html(made, agent.title),
            "seconds": made["seconds"],
            "shapes": len(made["shapes"]),
            "moves": len(made["moves"]),
        }

    def outside_sources(self) -> dict[str, Any]:
        """What code in this folder Kosika can read but did not write.

        Python, JavaScript, TypeScript and Rust are read as structure only:
        nothing is imported, run, or judged. A folder too large for a full
        source map is not an error here; the answer says it stopped early.
        """

        try:
            return scout_sources(self.root)
        except SourceMapError as exc:
            raise AppError(str(exc), 422) from exc

    def other_source(self, relative: str) -> dict[str, Any]:
        """The text of one other-language file, to read beside the map.

        Read-only, and only a file the map itself could have read: see
        :func:`source_map.readable_source`. Nothing is written, run, or
        judged, so this is a reading pane and nothing more.
        """

        try:
            return readable_source(self.root, relative)
        except SourceMapError as exc:
            raise AppError(str(exc), 422) from exc

    def map(self, agent_id: str) -> dict[str, Any]:
        """What this agent is for, what it may touch and what it does, from
        the checked program and a person's own note. No model is asked."""

        agent = self.agent(agent_id)
        try:
            source = agent.path.read_text(encoding="utf-8")
            program = _loaded(agent.path)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise AppError(f"No map: the program does not check. {exc}", 422) from exc
        return beginner_map(
            program,
            source,
            about=_about(source, first_only=True),
            note=read_note(agent.path.parent),
        )

    def save_purpose(self, agent_id: str, text: str) -> dict[str, Any]:
        """Keep this person's sentence about what the agent is for, in a
        small file beside the program."""

        agent = self.agent(agent_id)
        try:
            save_note(agent.path.parent, text)
        except OSError as exc:
            raise AppError(f"Could not save the note: {exc}", 422) from exc
        return self.map(agent_id)

    def new_agent(self, name: str, kind: str) -> dict[str, Any]:
        """Create a starter agent in a new folder under the app's folder."""

        if not NEW_NAME.fullmatch(name or ""):
            raise AppError(
                "Name it with lowercase letters, digits and underscores, "
                "starting with a letter (for example: my_helper)"
            )
        if kind == "hello" or kind not in KINDS:
            raise AppError("Unknown kind of agent")
        try:
            create_starter(self.root / name, kind)
        except (StarterError, OSError) as exc:
            raise AppError(f"Could not create it: {exc}", 422) from exc
        return {"id": f"{name}/main.kos"}

    def _work(
        self,
        job: Job,
        program: Program,
        inputs: dict[str, Any],
        models: Mapping[str, ModelProvider],
        tools: Mapping[str, Any],
    ) -> None:
        def watch(event: dict[str, Any], depth: int) -> None:
            job.events.append(_slim(event, depth))

        started = time.monotonic()
        self._show_writing(job, models)
        try:
            with (
                self._lock,
                tempfile.TemporaryDirectory(prefix="kosika-app-") as scratch,
            ):
                tools = {
                    **tools,
                    **bind_agent_tools(program, self._hand(job, Path(scratch))),
                }
                result = self._run_asking(
                    job,
                    program,
                    inputs,
                    models,
                    tools,
                    trace=job.trace,
                    folder=job.folder,
                    journal=Path(scratch) / "run.sqlite",
                    on_event=watch,
                )
            job.result = result
            job.text = answer_text(result)
            job.story = build_story(read_trace(job.trace))
            job.state = "done"
        except _Refused:
            job.state = "refused"
            job.error = "Refused. Nothing was changed."
        except (RuntimeError, ValueError, PermissionError, OSError) as exc:
            job.error = f"The run did not finish: {plain_refusal(program, str(exc))}"
            job.state = "failed"
        except Exception as exc:
            # Nothing foreseen, but whoever follows this run must still hear
            # that it ended, or they would wait on it for ever.
            job.error = f"The run broke: {type(exc).__name__}: {exc}"
            job.state = "failed"
            traceback.print_exc()
        finally:
            job.seconds = round(time.monotonic() - started, 1)

    def _run_asking(
        self,
        job: Job,
        program: Program,
        inputs: dict[str, Any],
        models: Mapping[str, ModelProvider],
        tools: Mapping[str, Any],
        *,
        trace: Path,
        folder: Path,
        journal: Path,
        on_event: Any = None,
        handed: str = "",
    ) -> Any:
        """Run a program's `main`, stopping to ask the person each time it
        reaches something that changes the world, and give back its result.

        `handed` names the agent when this is a request another agent
        handed over, so the question says who is asking. A no, or no answer,
        raises _Refused.
        """

        approvals: list[ApprovalRecord] = []
        # True when this agent's file and shell tools work in a session.
        walled = self._session_key(folder) in self._sessions
        while True:
            session = ExecutionSession(
                journal,
                binding_id="studio",
                approvals=approvals,
            )
            try:
                return run(
                    program,
                    "main",
                    trace,
                    skills=load_skill_notes(folder / SKILLS_FOLDER),
                    # An agent learns in its own memory folder, beside what
                    # it remembers.
                    lessons=Lessons(folder / "memory"),
                    inputs=inputs,
                    model_bindings=models,
                    tool_bindings=tools,
                    session=session,
                    on_event=on_event,
                )
            except ApprovalPending as pending:
                asked = next(
                    (
                        tool
                        for tool in program.tools
                        if tool.name == pending.request["tool"]
                    ),
                    None,
                )
                if (
                    walled
                    and asked is not None
                    and asked.source in ("system:files", "system:shell")
                ):
                    # Inside a session this cannot reach the real
                    # folder, so it does not wait for a yes. The
                    # yes comes when the changes are brought back.
                    approvals.append(
                        ApprovalRecord(
                            plan_hash=pending.request["plan_hash"],
                            action_hash=pending.request["action_hash"],
                            approved_by="session",
                            reason="confined to the session's copy",
                        )
                    )
                    job.events.append(
                        {
                            "event": "session_allowed",
                            "tool": pending.request["tool"],
                            "depth": 0,
                        }
                    )
                    continue
                job.request = {
                    "tool": pending.request["tool"],
                    "arguments": pending.request["arguments"],
                    "step": pending.request.get("step"),
                    # So the page can say plainly what kind of
                    # action this is, such as which program starts.
                    "kind": asked.source if asked else "",
                    "operation": asked.operation if asked else "",
                }
                if pending.request["tool"] == PLAN_TOOL:
                    # A planning agent's whole list of changes: one
                    # question, even inside a session, because this
                    # is where the person sees what will be done.
                    declared = {tool.name: tool for tool in program.tools}
                    job.request = {
                        "tool": "plan",
                        "agent": pending.request["arguments"]["agent"],
                        "step": pending.request.get("step"),
                        "walled": walled,
                        "warnings": pending.request["arguments"].get("warnings", []),
                        "plan": [
                            {
                                "tool": action["tool"],
                                "arguments": action["arguments"],
                                "kind": declared[action["tool"]].source,
                                "operation": declared[action["tool"]].operation,
                            }
                            for action in pending.request["arguments"]["actions"]
                        ],
                    }
                if handed:
                    job.request["handed"] = handed
                with job.lock:
                    job.allow = None
                    job.decision.clear()
                    job.asked += 1
                    job.state = "waiting"
                # Nobody answering is a no.
                job.decision.wait(timeout=APPROVAL_WAIT_SECONDS)
                if job.allow is not True:
                    job.request = None
                    if handed:
                        # Only the other agent stops; the run that asked it
                        # goes on, and hears that it was refused.
                        job.state = "running"
                    else:
                        # Said here, not after clearing up: until then the
                        # run would look as if it went on without a yes.
                        job.error = "Refused. Nothing was changed."
                        job.state = "refused"
                    raise _Refused
                approvals.append(
                    ApprovalRecord(
                        plan_hash=pending.request["plan_hash"],
                        action_hash=pending.request["action_hash"],
                        approved_by=self.approved_by,
                        reason="approved in the Kosika app",
                    )
                )
                job.request = None
                job.events.append({"event": "resumed", "depth": 0})
                job.state = "running"

    def _named(self, wanted: str) -> Agent | None:
        """The agent someone means by a name: its folder, its file, or its
        title, whatever the capitals."""

        want = wanted.strip().lower()
        for agent_id, agent in self.agents().items():
            folder = agent.path.parent.name.lower()
            if want in (agent_id.lower(), folder, agent.title.lower()):
                return agent
        return None

    def _hand(self, job: Job, scratch: Path) -> Any:
        """What an `agents` tool does in a run here: pass a request to
        another agent in the folder and give back what it said.

        The other agent runs as if the person had opened it: its own tools,
        the same grants, and its own questions, which appear in this run and
        say who is asking. It is not given this tool, so a request is handed
        on once and no further.
        """

        done: dict[tuple[str, str], dict[str, Any]] = {}

        def ask(_tool: Any, arguments: dict[str, Any]) -> dict[str, Any]:
            wanted = str(arguments.get("agent", "")).strip()
            text = str(arguments.get("text", "")).strip()

            def no(words: str, agent: str = "") -> dict[str, Any]:
                return {"ok": False, "agent": agent, "text": words}

            if not text:
                return no("There was nothing to hand over.")
            if (wanted, text) in done:
                return done[(wanted, text)]
            others = [
                agent
                for agent_id, agent in self.agents().items()
                if agent_id != job.agent_id
            ]
            if wanted:
                chosen = self._named(wanted)
                if chosen is None:
                    names = ", ".join(sorted(a.path.parent.name for a in others))
                    return no(
                        f"There is no agent called {wanted}. The agents here are: {names}."
                    )
            else:
                try:
                    chosen = self.agent(self.route(text)["agent"])
                except AppError as exc:
                    return no(str(exc))
            name = chosen.path.parent.name
            if chosen.path == self.agent(job.agent_id).path:
                return no(
                    "Nobody else here fits that, and an agent cannot hand a request to itself.",
                    name,
                )
            job.events.append({"event": "handed", "agent": name, "depth": 0})
            program: Program | None = None
            try:
                program = _loaded(chosen.path)
                parameter, _ = message_parameter(program, "main")
                folder = chosen.path.parent
                runs = folder / "runs"
                runs.mkdir(exist_ok=True)
                trace = runs / (
                    f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}.jsonl"
                )
                result = self._run_asking(
                    job,
                    program,
                    {parameter: {"text": text}},
                    self.bind_models(program) if self.bind_models else {},
                    self._tools(program, folder),
                    trace=trace,
                    folder=folder,
                    journal=scratch / f"handed-{len(done)}.sqlite",
                    handed=name,
                )
                answer = {"ok": True, "agent": name, "text": answer_text(result)}
            except _Refused:
                answer = no("That was refused, so nothing was changed.", name)
            except (RuntimeError, ValueError, PermissionError, OSError) as exc:
                said = str(exc) if program is None else plain_refusal(program, str(exc))
                answer = no(f"{name} did not finish: {said}", name)
            job.events.append({"event": "handed_back", "agent": name, "depth": 0})
            done[(wanted, text)] = answer
            return answer

        return ask

    def job(self, job_id: str) -> Job:
        with self._jobs_lock:
            found = self._jobs.get(job_id)
        if found is None:
            raise AppError("No such run", 404)
        return found

    def poll(self, job_id: str, since: int) -> dict[str, Any]:
        """Where a run stands, and the events it produced after `since`."""

        job = self.job(job_id)
        events = job.events[max(0, since) :]
        view: dict[str, Any] = {
            "run": job.id,
            "state": job.state,
            "events": events,
            "next": max(0, since) + len(events),
        }
        if job.state == "waiting":
            view["request"] = job.request
        if job.state in ("done", "failed", "refused"):
            view["seconds"] = job.seconds
            view["error"] = job.error
        if job.state == "done":
            view.update(result=job.result, text=job.text, story=job.story)
        return view

    def decide(
        self, job_id: str, allow: bool, question: int | None = None
    ) -> dict[str, Any]:
        """Answer the one action a waiting run is asking about. `question`,
        when given, is the number of the question being answered (job.asked):
        if the run has moved on since, nothing is allowed."""

        job = self.job(job_id)
        with job.lock:
            if (
                job.state != "waiting"
                or job.decision.is_set()
                or (question is not None and question != job.asked)
            ):
                raise AppError("This run is not waiting for an answer", 409)
            job.allow = bool(allow)
            job.decision.set()
            return {"run": job.id, "allowed": job.allow}

    def run(self, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Run the agent's `main` once and wait for it. A run that asks for
        approval is refused, because nobody is there to give it."""

        job = self.start(agent_id, body)
        while job.state == "running":
            time.sleep(0.01)
        if job.state == "waiting":
            self.decide(job.id, False)
            while job.state == "waiting":
                time.sleep(0.01)
        if job.state != "done":
            raise AppError(job.error or "The run did not finish", 422)
        return {
            "result": job.result,
            "text": job.text,
            "seconds": job.seconds,
            "trace": job.trace.relative_to(job.folder).as_posix(),
            "story": job.story,
        }

    def services(self) -> dict[str, Any]:
        """Each service of the services file: what it may touch, how often it
        runs, whether it is paused, and how it last went."""

        from . import services as running

        if self.services_file is None:
            return {"file": "", "services": []}
        try:
            return {
                "file": str(self.services_file),
                "services": running.status(self.services_file),
            }
        except (OSError, ValueError) as exc:
            raise AppError(f"The services file could not be read: {exc}", 422) from exc

    def pause_service(self, body: dict[str, Any]) -> dict[str, Any]:
        """Pause or resume one service. Pausing stops nothing that is running;
        the service is simply not started again until it is resumed."""

        from . import services as running

        if self.services_file is None:
            raise AppError("Studio was started without a services file", 404)
        name, paused = body.get("name"), body.get("paused")
        if not isinstance(name, str) or not isinstance(paused, bool):
            raise AppError("Send the service's name and paused: true or false")
        try:
            running.set_paused(self.services_file, name, paused)
        except (OSError, ValueError) as exc:
            raise AppError(str(exc), 404) from exc
        return self.services()

    def home(self) -> dict[str, Any]:
        """The home screen: who is at work, what waits for a Keep, the day's
        list and what the swarm did, shown as app_assets/home.kos says."""

        from . import home

        return home.home()

    def brain_page(self) -> dict[str, Any]:
        """The Kosika Brain's network, as app_assets/brain.kos draws it."""

        from . import brain_page

        return brain_page.page()

    def platform_page(self) -> dict[str, Any]:
        """Every part of Kosika on this computer and how they connect."""

        from . import brain_page

        return brain_page.platform()

    def model_health(self) -> dict[str, Any]:
        """Whether Kosika's model router and Ollama answer right now."""

        from .kosi_voice import place
        from .quickstart import health

        return {**health(), "chat": place()}

    def chat_on_laptop(self) -> dict[str, Any]:
        """Keep Kosi's chat on this computer. Needs no card: it sends less."""

        from .kosi_voice import put

        return put("laptop")

    def wake_models(self) -> dict[str, Any]:
        """Start the model router and Ollama when they are not running, and
        say what was done."""

        from .quickstart import health, wake_ollama, wake_router

        said = [line for line in (wake_ollama(), wake_router()) if line]
        return {**health(), "said": said}

    def models_page(self) -> dict[str, Any]:
        """The models the agents reach through Kosika's router, and how each
        is doing, as app_assets/models.kos says."""

        from . import models_page

        return models_page.page()

    def morning(self) -> dict[str, Any]:
        """Kosi's plan for the day, as app_assets/morning.kos writes it."""

        from . import morning

        return morning.plan()

    def approve_morning(self, body: dict[str, Any]) -> dict[str, Any]:
        """"Looks good" on the day's plan. When the plan starts the swarm,
        that start is a card for Kosi's gate, not a start: it runs only on
        your yes to that card."""

        from . import morning

        return morning.approve(body, start=lambda size: self.kosi_gate().propose("coders.start", {"size": size}))

    def coders(self) -> dict[str, Any]:
        """The coder swarm: the latest day's runs, who is on what and how
        each ended, and the to-do list the coders take requests from."""

        from . import coders

        view = coders.status()
        view["told"] = coders.told(view)
        return view

    def add_coder_request(self, body: dict[str, Any]) -> dict[str, Any]:
        """Put one request at the end of the coders' to-do list."""

        from . import coders

        text = body.get("text")
        if not isinstance(text, str):
            raise AppError("Send the request as text")
        try:
            coders.add_request(text)
        except ValueError as exc:
            raise AppError(str(exc)) from exc
        return coders.status()

    def start_coders(self, body: dict[str, Any]) -> dict[str, Any]:
        """Start a swarm of 1 to 4 coders on the open requests. Only Kosi's
        gate calls this, after your yes (tests/test_kosi_gate.py checks)."""

        from . import coders

        size = body.get("size", 4)
        if not isinstance(size, int) or isinstance(size, bool):
            raise AppError("Send the number of coders, 1 to 4")
        try:
            started = coders.start(size)
        except (ValueError, FileNotFoundError, OSError) as exc:
            raise AppError(str(exc), 422) from exc
        return {**coders.status(), **started}

    def coder_run(self, name: str) -> dict[str, Any]:
        """One coder run in full: request, report and change."""

        from . import coders

        try:
            return coders.run_detail(name)
        except (ValueError, FileNotFoundError) as exc:
            raise AppError(str(exc), 404) from exc

    def keep_coder_run(self, body: dict[str, Any]) -> dict[str, Any]:
        """Keep a run that passed: its own branch, pushed, and a pull request
        into studio for review. Nothing is merged. Only Kosi's gate calls
        this, after your yes."""

        from . import coders

        name = body.get("run")
        if not isinstance(name, str):
            raise AppError("Send the run's name")
        try:
            return coders.keep(name)
        except (ValueError, FileNotFoundError) as exc:
            raise AppError(str(exc), 422) from exc
        except (RuntimeError, OSError) as exc:
            raise AppError(str(exc), 502) from exc

    def keep_all_coder_runs(self, body: dict[str, Any]) -> dict[str, Any]:
        """Keep every run that passed and waits: one branch, one pull request
        into studio for review. Nothing is merged. Only Kosi's gate calls
        this, after your yes."""

        from . import coders

        names = body.get("runs")
        if names is not None and (
            not isinstance(names, list) or not all(isinstance(n, str) for n in names)
        ):
            raise AppError("Send the runs' names as a list, or nothing for all")
        try:
            return coders.keep_all(names)
        except (ValueError, FileNotFoundError) as exc:
            raise AppError(str(exc), 422) from exc
        except (RuntimeError, OSError) as exc:
            raise AppError(str(exc), 502) from exc

    def coder_mascot(self, agent: str, state: str) -> dict[str, Any]:
        """A coder's mascot and name, drawn by kosika-agents."""

        from . import coders

        try:
            return coders.mascot(agent, state)
        except ValueError as exc:
            raise AppError(str(exc), 404) from exc

    def open_mayaos(self) -> dict[str, Any]:
        """Open MayaOS, the app the agents live in: its window when it is
        running, otherwise the app itself, as its shortcut starts it."""

        from .mayaos import MayaError, open_app

        try:
            return {"did": open_app("mayaos")}
        except (MayaError, OSError) as exc:
            raise AppError(f"MayaOS could not be opened: {exc}", 500) from exc

    def memory(self, agent_id: str) -> dict[str, Any]:
        """What the agent remembers right now, read from its memory folder."""

        agent = self.agent(agent_id)
        program = _loaded(agent.path)
        folder = agent.path.parent / "memory"
        memories = []
        for declared in program.memories:
            entries: dict[str, Any] = {}
            path = folder / f"{declared.name}.json"
            if path.is_file():
                try:
                    loaded = json.loads(path.read_text(encoding="utf-8"))
                    entries = loaded if isinstance(loaded, dict) else {}
                except (OSError, ValueError):
                    entries = {}
            memories.append(
                {"name": declared.name, "record": declared.record, "entries": entries}
            )
        return {"memories": memories}


def _handler(app: App, port_holder: list[int]) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "Kosika"

        def log_message(self, *_: Any) -> None:  # quiet
            return

        def _send(self, status: int, body: bytes, kind: str, *, wasm: bool = False) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; "
                # Kosi's page (wasm=True) runs Kosika's own engine compiled
                # to WebAssembly, fetched from this server; nothing else may.
                "script-src 'unsafe-inline'" + (" 'wasm-unsafe-eval'" if wasm else "") + "; "
                "connect-src 'self'; font-src 'self'; "
                # Kosi's voice comes back as audio in the answer itself and is
                # played from there; nothing is played from anywhere else.
                # The window's icon is an inline SVG (data:), which the page
                # could not show while images were 'self' only.
                "img-src 'self' data:; media-src data:",
            )
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: Any) -> None:
            self._send(
                status,
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
            )

        def _lines(self, work: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]]) -> None:
            """Answer as it happens, one JSON object per line: whatever work
            tells, then what it returns, or {"error": ...} if it fails."""

            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

            def tell(event: dict[str, Any]) -> None:
                self.wfile.write(json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n")
                self.wfile.flush()

            try:
                tell(work(tell))
            except (BrokenPipeError, ConnectionResetError):
                pass  # the window went away
            except Exception as exc:  # the headers are sent: say it in the stream
                try:
                    tell({"error": str(exc)[-400:]})
                except OSError:
                    pass

        def _body(self, most: int = MAX_BODY) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= most:
                raise AppError("The request is empty or too large")
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise AppError("The request must be an object")
            return body

        def _session_answer(self, agent_id: str) -> tuple[str, bool, list[str] | None]:
            """The person's answer about a session: keep it or not, and if
            they named files, exactly which."""

            body = self._body()
            paths = body.get("paths")
            if paths is not None and (
                not isinstance(paths, list)
                or any(not isinstance(path, str) for path in paths)
            ):
                raise AppError("paths must be a list of file names")
            return agent_id, body.get("keep") is True, paths

        def _allowed(self, query: dict[str, list[str]]) -> bool:
            host = self.headers.get("Host", "")
            port = port_holder[0]
            if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return False
            origin = self.headers.get("Origin")
            if origin and origin not in (
                f"http://127.0.0.1:{port}",
                f"http://localhost:{port}",
            ):
                return False
            given = (
                self.headers.get("X-Kosika-Token") or (query.get("token") or [""])[0]
            )
            return hmac.compare_digest(given, app.token)

        def _serve(self, method: str) -> None:
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            if method == "GET" and url.path == "/favicon.ico":
                # The window's icon. It is the same picture for everyone and
                # says nothing about this computer, so it needs no token.
                from .desktop_app import icon_bytes

                self._send(200, icon_bytes(), "image/x-icon")
                return
            if method == "GET" and url.path in ("/icon-192.png", "/icon-512.png"):
                # The same mark, sharp, for the window's taskbar icon.
                from .desktop_app import icon_png

                self._send(
                    200, icon_png(192 if "192" in url.path else 512), "image/png"
                )
                return
            if method == "GET" and url.path.startswith("/fonts/"):
                # The two typefaces Kosika carries. Like the icon they are
                # the same for everyone, and only those two files are given.
                from .fonts import served

                font = served(url.path[len("/fonts/") :])
                if font is None:
                    self._json(404, {"error": "There is no such font."})
                else:
                    self._send(200, font, "font/ttf")
                return
            if not self._allowed(query):
                self._json(
                    403, {"error": "This page was not opened from the Kosika app."}
                )
                return
            agent_id = (query.get("id") or [""])[0]
            try:
                if method == "GET" and url.path == "/":
                    # Kosi is Studio's home: one box to ask. Every other page
                    # is reached from Kosi's answers, or All pages (/studio).
                    if kosi_door.PAGE.is_file():
                        self._send(200, kosi_door.page(), "text/html; charset=utf-8", wasm=True)
                    else:
                        self._send(200, app.page(), "text/html; charset=utf-8")
                elif method == "GET" and url.path == "/studio":
                    self._send(200, kosi_door.with_way_back(app.page()), "text/html; charset=utf-8")
                elif method == "GET" and url.path == "/room":
                    # The agents' room (agent_room.py): what Kosi, Nexus and
                    # the helpers say to each other, on this computer only.
                    self._send(200, agent_room.page(), "text/html; charset=utf-8")
                elif method == "GET" and url.path == "/api/room":
                    self._json(200, agent_room.view((query.get("day") or [""])[0]))
                elif method == "POST" and url.path == "/api/room/say":
                    # The one way a message is signed "you": Studio's own key.
                    body = self._body()
                    text, to, n = body.get("text"), body.get("to", ""), body.get("re", 0)
                    if not isinstance(text, str) or not isinstance(to, str) or type(n) is not int:
                        raise AppError("Send your message as text")
                    put = agent_room.say_as_you(text, to, n)
                    if put["ok"] and not n:
                        said = agent_room.reply_to_you(put["n"], text, to)
                        put["why"] = "" if said["ok"] else "Your message is in the room. " + str(said["why"])
                    self._json(200, put)
                elif method == "POST" and url.path == "/api/room/talk":
                    about = self._body().get("about")
                    if not isinstance(about, str) or not about.strip():
                        raise AppError("Say what they should talk about")
                    self._json(200, agent_room.talk("Kosi", "Nexus", about))
                elif method == "GET" and url.path == "/api/kosi/nexus-recap":
                    from .nexus_activity import recap

                    self._json(200, recap())
                elif method == "POST" and url.path == "/api/kosi/ask":
                    body = self._body()
                    text = body.get("text")
                    if not isinstance(text, str) or not text.strip():
                        raise AppError("Send what you want to ask as text")
                    # A page that can show Kosi's own words says so.
                    talk = app.kosi_talk if body.get("talk") is True else None
                    self._json(200, kosi_memory.remembered_ask(text, kosi_door.ask, runs=app.kosi_runs, think=kosi_door.thinker(app), talk=talk))
                elif method == "POST" and url.path == "/api/kosi/ask/live":
                    # The same ask, told as it happens: one JSON object per
                    # line, {"plan": ...} once Kosi has planned, {"step": ...}
                    # as each step is done, and last {"answer": ...}. While a
                    # helper works: {"card": ...} when it needs your yes,
                    # {"card_over": id} when that is settled, {"beat": true}.
                    body = self._body()
                    text = body.get("text")
                    if not isinstance(text, str) or not text.strip():
                        raise AppError("Send what you want to ask as text")
                    # A window that can show a helper's question as a card
                    # says so; for any other, those questions get a no.
                    cards = body.get("cards") is True
                    # Likewise for a window that can show Kosi's own words.
                    talk = app.kosi_talk if body.get("talk") is True else None
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.close_connection = True

                    def tell(event: dict[str, Any]) -> None:
                        self.wfile.write(json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n")
                        self.wfile.flush()

                    try:
                        tell({"answer": kosi_memory.remembered_ask(text, kosi_door.ask, runs=app.kosi_runs, emit=tell, think=kosi_door.thinker(app),
                                                                     helpers=kosi_helpers.Helpers(app, emit=tell, cards=cards), talk=talk)})
                    except (BrokenPipeError, ConnectionResetError):
                        pass  # the window went away; the ask still ran
                    except Exception as exc:  # the headers are sent: say it in the stream
                        try:
                            tell({"error": str(exc)[-400:]})
                        except OSError:
                            pass
                elif method == "POST" and url.path == "/api/kosi/think-art":
                    # How Kosi is thinking right now, drawn by Kosika Designs:
                    # the window sends the plan and the steps it was told so
                    # far, and paints the figure inside the orb. Reads nothing.
                    body = self._body()
                    text = body.get("text")
                    if not isinstance(text, str):
                        raise AppError("Send the ask as text")
                    sofar = {"plan": body.get("plan") if isinstance(body.get("plan"), dict) else {},
                             "steps": body.get("steps") if isinstance(body.get("steps"), list) else [],
                             "actions": body.get("actions") if isinstance(body.get("actions"), list) else [],
                             "error": body.get("error") or ""}
                    self._json(200, kosi_door.think_art(text[:500], sofar, thinking=bool(body.get("thinking")), form=str(body.get("form") or "ring")))
                elif method == "POST" and url.path == "/api/kosi/teach":
                    body = self._body()
                    text, tool = body.get("text"), body.get("tool")
                    if not isinstance(text, str) or not isinstance(tool, str) or not text.strip():
                        raise AppError("Send the ask and the tool it belongs to as text")
                    self._json(200, kosi_door.teach(text, tool))
                elif method == "POST" and url.path == "/api/kosi/propose":
                    # Kosi asks first: an allowlisted action is frozen with its
                    # parameters and comes back as a card. Nothing runs here.
                    from .kosi_gate import GateError

                    body = self._body()
                    try:
                        self._json(200, app.kosi_gate().propose(body.get("action"), body.get("params")))
                    except GateError as exc:
                        raise AppError(str(exc), 422) from exc
                elif method == "POST" and url.path == "/api/kosi/answer":
                    # Your answer to a card. The gate checks it against the
                    # frozen card and runs the action at most once.
                    from .kosi_gate import GateError

                    body = self._body()
                    try:
                        self._json(200, app.kosi_gate().answer(body.get("id"), body.get("yes"), body.get("action"), body.get("params")))
                    except GateError as exc:
                        raise AppError(str(exc), 409) from exc
                elif method == "GET" and url.path == "/api/kosi/part":
                    # One part of Studio (Coders, Agents, Models...) as Kosi
                    # shows it in its own window: the old pages are not opened.
                    from . import kosi_parts

                    self._json(200, kosi_parts.part(app, (query.get("view") or [""])[0]))
                elif method == "GET" and url.path == "/api/kosi/trace":
                    # One coder run's trace, read only: each step it took
                    # and the exact diff or check output it kept.
                    from . import kosi_trace

                    self._json(200, kosi_trace.trace((query.get("run") or [""])[0]))
                elif method == "GET" and url.path == "/api/kosi/parts":
                    from . import kosi_parts

                    self._json(200, {"parts": kosi_parts.parts()})
                elif method == "GET" and url.path == "/api/kosi/cosmos":
                    from . import kosi_parts

                    self._json(200, kosi_parts.cosmos())
                elif method == "GET" and url.path == "/api/kosi/sun":
                    from . import kosi_parts

                    self._json(200, kosi_parts.sun(kosi_helpers.Helpers(app).names()))
                elif method == "GET" and url.path == "/api/kosi/nexus-mind":
                    self._json(200, nexus_mind.ready())
                elif method == "POST" and url.path == "/api/kosi/nexus-ask/live":
                    # Nexus's ask, told line by line like /api/kosi/ask/live.
                    text = self._body().get("text")
                    if not isinstance(text, str) or not text.strip():
                        raise AppError("Send what you want to ask as text")
                    self._lines(lambda tell: {"answer": nexus_mind.ask(text, emit=tell, health=app.model_health, runs=app.kosi_runs, think=kosi_door.thinker(app))})
                elif method == "GET" and url.path == "/api/kosi/nexus-engine":
                    from . import kosi_parts

                    self._json(200, kosi_parts.nexus_engine())
                elif method == "GET" and url.path == "/api/kosi/body":
                    self._json(200, kosi_door.body())
                elif method == "GET" and url.path == "/api/kosi/wasm":
                    engine = kosi_door.wasm()
                    if engine is None:
                        self._json(404, {"error": "kosika.wasm is not built here; Kosi's body comes from /api/kosi/body"})
                    else:
                        self._send(200, engine, "application/wasm")
                elif method == "GET" and url.path == "/api/agents":
                    self._json(200, app.overview())
                elif method == "GET" and url.path == "/api/agent":
                    self._json(200, describe(app.agent(agent_id), detail=True))
                elif method == "GET" and url.path == "/api/story":
                    self._json(
                        200, app.story(agent_id, (query.get("trace") or [""])[0])
                    )
                elif method == "POST" and url.path == "/api/test":
                    self._json(200, app.tests(agent_id))
                elif method == "POST" and url.path == "/api/run":
                    length = int(self.headers.get("Content-Length") or 0)
                    if not 0 < length <= MAX_BODY:
                        raise AppError("The request is empty or too large")
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(body, dict):
                        raise AppError("The request must be an object")
                    self._json(200, app.run(agent_id, body))
                elif method == "POST" and url.path == "/api/start":
                    self._json(200, {"run": app.start(agent_id, self._body()).id})
                elif method == "GET" and url.path == "/api/poll":
                    since = (query.get("since") or ["0"])[0]
                    self._json(
                        200,
                        app.poll(
                            (query.get("run") or [""])[0],
                            int(since) if since.isdigit() else 0,
                        ),
                    )
                elif method == "POST" and url.path == "/api/route":
                    self._json(200, app.route(str(self._body().get("text", ""))))
                elif method == "POST" and url.path == "/api/grant/pick":
                    self._json(200, app.pick_folder())
                elif method == "POST" and url.path == "/api/grant":
                    self._json(200, app.grant(self._body()))
                elif method == "POST" and url.path == "/api/decide":
                    body = self._body()
                    self._json(
                        200,
                        app.decide(
                            (query.get("run") or [""])[0], body.get("allow") is True
                        ),
                    )
                elif method == "POST" and url.path == "/api/swarm":
                    self._json(200, {"run": app.start_swarm(agent_id, self._body()).id})
                elif method == "POST" and url.path == "/api/assist":
                    source = self._body().get("source")
                    if not isinstance(source, str):
                        raise AppError("Send the program's text as source")
                    self._json(200, app.assist(agent_id, source))
                elif method == "POST" and url.path in ("/api/check", "/api/save"):
                    source = self._body().get("source")
                    if not isinstance(source, str):
                        raise AppError("Send the program's text as source")
                    act = (
                        app.check_source
                        if url.path == "/api/check"
                        else app.save_source
                    )
                    self._json(200, act(agent_id, source))
                elif method == "POST" and url.path == "/api/new":
                    body = self._body()
                    self._json(
                        200,
                        app.new_agent(
                            str(body.get("name", "")), str(body.get("kind", ""))
                        ),
                    )
                elif method == "POST" and url.path == "/api/scene":
                    body = self._body()
                    if isinstance(body.get("scene"), dict):
                        self._json(200, app.draw_scene(agent_id, body["scene"]))
                    elif isinstance(body.get("inputs"), dict):
                        self._json(200, app.scene(agent_id, body["inputs"]))
                    else:
                        raise AppError("Send inputs to run, or a scene to draw")
                elif method == "GET" and url.path == "/api/software/shots":
                    # Kosika Software: the shots the editor can open.
                    from .software_page import shots

                    self._json(200, shots())
                elif method == "GET" and url.path == "/api/software/player":
                    from .software_page import player

                    self._json(200, {"page": player().decode("utf-8")})
                elif method == "GET" and url.path == "/api/software/shot":
                    from .software_page import SoftwareError, open_shot

                    try:
                        self._json(200, open_shot((query.get("name") or [""])[0]))
                    except SoftwareError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/software/beat":
                    # The editor's Kosi bar: a beat in words, keyed onto the shot by Kosika.
                    from .software_page import SoftwareError, beat

                    body = self._body(4 * 1024 * 1024)
                    try:
                        self._json(200, beat(str(body.get("text", "")), body.get("at", 0), body.get("scene")))
                    except SoftwareError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path.startswith("/api/software/crew/"):
                    # The editor's Crew panel: Writer (a free model, read back by Kosika), Animator, Rigger.
                    from .software_page import SoftwareError, crew

                    body = self._body(8 * 1024 * 1024)
                    try:
                        self._json(200, crew(url.path.rsplit("/", 1)[-1], body))
                    except SoftwareError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/software/critic":
                    # The editor's Critic: one frame, read by a free vision model. Its notes are an opinion.
                    from .software_page import SoftwareError, critic

                    body = self._body(4 * 1024 * 1024)
                    try:
                        self._json(200, critic(str(body.get("image", ""))))
                    except SoftwareError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/software/save":
                    # A shot is a few thousand keys: more than an ordinary ask.
                    from .software_page import SoftwareError, save_shot

                    body = self._body(4 * 1024 * 1024)
                    try:
                        self._json(200, save_shot(str(body.get("name", "")), body.get("scene")))
                    except SoftwareError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/design":
                    # Kosika Designs: the same front door Chat and the agents use.
                    from .designs import DesignsError, design

                    body = self._body()
                    try:
                        self._json(
                            200,
                            design(
                                str(body.get("text", "")),
                                palette=str(body.get("palette", "")),
                                place="studio",
                                kind=str(body.get("kind", "")),
                            ),
                        )
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/swarm/board":
                    # The Swarm page's board, drawn by Kosika itself.
                    from .designs import DesignsError, swarm_board

                    body = self._body()
                    try:
                        self._json(
                            200,
                            swarm_board(
                                body.get("states") or [], body.get("pins") or []
                            ),
                        )
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/models":
                    # The Models page: pin a model for a kind of work, or
                    # give the choice back to Kosika.
                    from .designs import DesignsError, choose_model

                    body = self._body()
                    try:
                        self._json(
                            200,
                            choose_model(
                                str(body.get("task", "")), str(body.get("model", ""))
                            ),
                        )
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/kosi":
                    # Kosi, the companion run by Kosika Brain.
                    from .designs import DesignsError, kosi

                    try:
                        body = self._body()
                        self._json(
                            200,
                            kosi(
                                str(body.get("text", "")),
                                local=body.get("local") is True,
                            ),
                        )
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/kosi/hear":
                    # What was said, from a recording made in the page.
                    import base64

                    from .designs import DesignsError, hear

                    body = self._body(MAX_AUDIO)
                    try:
                        self._json(
                            200,
                            {
                                "text": hear(
                                    base64.b64decode(str(body.get("audio", ""))),
                                    str(body.get("type", "audio/webm")),
                                )
                            },
                        )
                    except (DesignsError, ValueError) as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/kosi/speak":
                    # Kosi's voice, or nothing, and the page speaks for it.
                    import base64

                    from .designs import speak

                    body = self._body()
                    said = speak(str(body.get("text", "")), str(body.get("voice", "")))
                    self._json(
                        200, {"audio": base64.b64encode(said).decode() if said else ""}
                    )
                elif method == "POST" and url.path == "/api/crew":
                    # A Kosika crew, run by Kosika Brain, makes a study pack.
                    from .designs import DesignsError, crew

                    try:
                        self._json(200, crew(str(self._body().get("topic", ""))))
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/brain/gather":
                    # Kosika Brain reads research on a topic and keeps it, with sources.
                    from .designs import DesignsError, gather

                    try:
                        self._json(200, gather(str(self._body().get("topic", ""))))
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/design/rate":
                    # A thumbs up or down on a canvas Kosika Brain kept.
                    from .designs import DesignsError, rate

                    body = self._body()
                    try:
                        self._json(
                            200,
                            rate(str(body.get("text", "")), bool(body.get("liked"))),
                        )
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif url.path in ("/api/ai", "/api/ai/mark"):
                    # Kosika AI: an ask planned, done step by step, each step checked.
                    from . import ai_page

                    try:
                        if method == "GET" and url.path == "/api/ai":
                            self._json(200, ai_page.runs())
                        elif method == "POST" and url.path == "/api/ai":
                            self._json(200, ai_page.ask(str(self._body().get("text", ""))))
                        elif method == "POST":
                            self._json(200, ai_page.mark(self._body()))
                        else:
                            raise AppError("Kosika AI does not answer that.")
                    except ai_page.AIError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "POST" and url.path == "/api/study":
                    # The study companion: words, the person's notes, and a Designs canvas.
                    from .designs import DesignsError, study

                    try:
                        self._json(200, study(str(self._body().get("text", ""))))
                    except DesignsError as exc:
                        raise AppError(str(exc)) from exc
                elif method == "GET" and url.path == "/api/brand":
                    self._json(200, app.brand())
                elif method == "GET" and url.path == "/api/models":
                    # Every model Kosika can reach, whether it answers now,
                    # and the one it would use for each kind of work.
                    from .designs import models_status

                    self._json(200, models_status())
                elif method == "GET" and url.path == "/api/project":
                    self._json(200, app.project())
                elif method == "GET" and url.path == "/api/outside":
                    self._json(200, app.outside_sources())
                elif method == "GET" and url.path == "/api/other":
                    self._json(200, app.other_source((query.get("path") or [""])[0]))
                elif method == "GET" and url.path == "/api/map":
                    self._json(200, app.map(agent_id))
                elif method == "POST" and url.path == "/api/purpose":
                    text = self._body().get("text")
                    if not isinstance(text, str):
                        raise AppError("Send the note as text")
                    self._json(200, app.save_purpose(agent_id, text))
                elif method == "GET" and url.path == "/api/session":
                    self._json(200, app.session(agent_id))
                elif method == "GET" and url.path == "/api/session/file":
                    self._json(
                        200,
                        app.session_file(agent_id, (query.get("path") or [""])[0]),
                    )
                elif method == "POST" and url.path == "/api/session":
                    self._json(
                        200,
                        app.end_session(*self._session_answer(agent_id)),
                    )
                elif method == "GET" and url.path == "/api/skills":
                    self._json(200, app.skills())
                elif method == "POST" and url.path in (
                    "/api/skills/try",
                    "/api/skills/check",
                    "/api/skills/save",
                ):
                    body = self._body()
                    name, text = body.get("name"), body.get("text")
                    if not isinstance(text, str) or (
                        not url.path.endswith("/try") and not isinstance(name, str)
                    ):
                        raise AppError("name and text must be text")
                    if url.path.endswith("/try"):
                        self._json(200, app.try_skills(agent_id, text))
                    elif url.path.endswith("/check"):
                        self._json(200, app.check_skill(str(name), text))
                    else:
                        self._json(200, app.save_skill(agent_id, str(name), text))
                elif method == "GET" and url.path == "/api/mcp":
                    self._json(200, app.mcp_tools())
                elif method == "GET" and url.path == "/api/memory":
                    self._json(200, app.memory(agent_id))
                elif method == "GET" and url.path == "/api/services":
                    self._json(200, app.services())
                elif method == "POST" and url.path == "/api/services/pause":
                    self._json(200, app.pause_service(self._body()))
                elif method == "GET" and url.path == "/api/home":
                    self._json(200, app.home())
                elif method == "GET" and url.path == "/api/brain":
                    self._json(200, app.brain_page())
                elif method == "GET" and url.path == "/api/brain/platform":
                    self._json(200, app.platform_page())
                elif method == "GET" and url.path == "/api/health":
                    self._json(200, app.model_health())
                elif method == "POST" and url.path == "/api/kosi/chat-laptop":
                    self._json(200, app.chat_on_laptop())
                elif method == "POST" and url.path == "/api/health/wake":
                    self._json(200, app.wake_models())
                elif method == "GET" and url.path == "/api/models/router":
                    self._json(200, app.models_page())
                elif method == "GET" and url.path == "/api/morning":
                    self._json(200, app.morning())
                elif method == "POST" and url.path == "/api/morning/approve":
                    self._json(200, app.approve_morning(self._body()))
                elif method == "GET" and url.path == "/api/coders":
                    self._json(200, app.coders())
                elif method == "POST" and url.path == "/api/coders/request":
                    self._json(200, app.add_coder_request(self._body()))
                elif method == "POST" and url.path in GATED_ROUTES:
                    # Start, Keep and Keep all run only through Kosi's gate:
                    # a card you answered yes to, used once. These old
                    # routes ran on the key alone, so they refuse now.
                    raise AppError(GATED_SAID, 428)
                elif method == "GET" and url.path == "/api/coders/run":
                    self._json(200, app.coder_run((query.get("run") or [""])[0]))
                elif method == "GET" and url.path == "/api/coders/mascot":
                    self._json(200, app.coder_mascot((query.get("agent") or [""])[0], (query.get("state") or ["idle"])[0]))
                elif method == "POST" and url.path == "/api/open/mayaos":
                    self._json(200, app.open_mayaos())
                else:
                    self._json(404, {"error": "Not found"})
            except AppError as exc:
                self._json(exc.status, {"error": str(exc)})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})

        def do_GET(self) -> None:  # noqa: N802
            self._serve("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._serve("POST")

    return Handler


def make_server(app: App, port: int = 0) -> ThreadingHTTPServer:
    """A server for `app` on this machine only. Port 0 picks a free one."""

    holder = [port]
    server = ThreadingHTTPServer(("127.0.0.1", port), _handler(app, holder))
    holder[0] = server.server_address[1]
    return server


def window_browsers() -> list[Path]:
    """Installed browsers that can show a page as a window of its own."""

    found: list[Path] = []
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if not base:
            continue
        for tail in (
            "Microsoft/Edge/Application/msedge.exe",
            "Google/Chrome/Application/chrome.exe",
        ):
            candidate = Path(base) / tail
            if candidate.is_file():
                found.append(candidate)
    for name in ("msedge", "google-chrome", "chromium", "chromium-browser"):
        located = shutil.which(name)
        if located:
            found.append(Path(located))
    return found


def open_window(url: str) -> bool:
    """Open the page as its own window, with no tabs or address bar.

    Returns False when no browser that can do this is installed, so the
    caller can open an ordinary tab instead.
    """

    for browser in window_browsers():
        try:
            subprocess.Popen(  # noqa: S603 - a fixed browser path and our own URL
                [str(browser), f"--app={url}", "--window-size=1280,860"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except OSError:
            continue
    return False


def _free_settings(settings: Path) -> Path:
    """A settings folder no browser is using now.

    A browser left running on the folder, even with no window showing,
    takes the new page itself and the one just started exits at once: the
    app would think its window was closed and stop before it was seen. Such
    a folder's lock file cannot be removed, so the next free one is used.
    """

    for k in range(6):
        folder = settings if k == 0 else settings.with_name(f"{settings.name}-{k + 1}")
        try:
            (folder / "lockfile").unlink(missing_ok=True)
            return folder
        except OSError:
            continue
    return settings


def open_app_window(
    url: str, settings: Path, announce_as: str = "studio"
) -> subprocess.Popen[bytes] | None:
    """Open the page as an app window that can be waited for.

    The browser is given a settings folder of its own. Without one it hands
    the page to a browser that is already running and exits at once, and
    there would be nothing to wait for. With one, the process lasts exactly
    as long as the window does.

    The app is announced beside its settings folder, so Kosika's other apps
    (MayaOS opens Studio, and Studio MayaOS) can find it.
    """

    settings = _free_settings(settings)
    settings.mkdir(parents=True, exist_ok=True)
    if announce_as:
        from .desktop_app import announce

        announce(announce_as, url, settings.parent)
    for browser in window_browsers():
        try:
            return subprocess.Popen(  # noqa: S603 - a fixed browser path and our own URL
                [
                    str(browser),
                    f"--app={url}",
                    f"--user-data-dir={settings}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--window-size=1280,860",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            continue
    return None


def address(app: App, server: ThreadingHTTPServer) -> str:
    return f"http://127.0.0.1:{server.server_address[1]}/?token={app.token}"
