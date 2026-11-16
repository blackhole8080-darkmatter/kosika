"""How many of the coder's model steps answer without a model the second time.

    python benchmarks/coder/learn.py

Two things are measured, each by running the same task twice in one memory
folder: first with a model that answers, then with no model at all.

The drafting steps of `draft_one` are timed on a short file and on a long
one, since a short file is written again whole and a long one is changed by
edits.

The whole coder is timed after that: its `main` is given a real task in a
copy of `project/py`, and run as Kosika Studio runs it, with its own tools,
its own memory and a yes to every change it asks for. The second run is
given no model at all, so every model step it reaches must be answered by
what the first run learned; a step with nothing learned falls back, and the
files and tests it leaves say so.

Nothing here reaches a network: the script writes the first answers down,
and the question is whether the second time needs a model at all.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from kosika.app import App  # noqa: E402
from kosika.learning_evaluation import census  # noqa: E402
from kosika.lessons import Lessons  # noqa: E402
from kosika.model import (  # noqa: E402
    ModelProviderError,
    ModelResponse,
    OpenAICompatibleProvider,
)
from kosika.modules import load_program  # noqa: E402
from kosika.runtime import run  # noqa: E402
from kosika.system_tools import bind_system_tools  # noqa: E402

CODER = REPO / "examples" / "agents" / "coder" / "main.kos"
BIG = "big.py"

ADD = "def add(a, b):\n    return a + b\n"
IS_EVEN = "\n\ndef is_even(n):\n    return n % 2 == 0\n"
WHOLE = ADD + IS_EVEN
PATCH = (
    "<<<<<<< FIND\n"
    + ADD
    + "=======\n"
    + ADD
    + IS_EVEN
    + ">>>>>>> REPLACE\n"
)
# A wrong answer that no engine can parse, written out rather than asked for:
# the refusal and the retry after it must happen every run, or what is timed
# is whether a model happens to slip, not whether the engine stops it.
WRONG = "def is_even(n)\n    return n % 2 == 0\n"


class Once:
    """A model that answers once with exactly this text, and counts."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.requests = 0

    def complete(self, request: object) -> ModelResponse:
        self.requests += 1
        return ModelResponse(content=self.text, finish_reason="stop")


def events(path: Path) -> list[dict[str, object]]:
    """Every event of a run, including those of the workflows it called.

    A called workflow's events travel inside its `workflow_return`, and the
    model step this measures is in one: a flat reading of the trace would
    say the run asked no model at all.
    """

    def deeper(items: list[dict[str, object]]) -> list[dict[str, object]]:
        found: list[dict[str, object]] = []
        for item in items:
            found.append(item)
            nested = item.get("events")
            if isinstance(nested, list):
                found.extend(deeper(nested))
        return found

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        # A run that failed before its first event left no trace to read.
        return []
    return deeper([json.loads(line) for line in lines if line.strip()])


def twice(
    program: object,
    workflow: str,
    inputs: dict[str, object],
    answer: str,
    folder: Path,
    memory: Path,
) -> dict[str, object]:
    """The same task with a model, then with none, in one memory folder."""

    tools = bind_system_tools(program, folder=folder)  # type: ignore[arg-type]
    provider = Once(answer)
    cold_trace = folder / f"cold-{workflow}.jsonl"
    cold = run(
        program,  # type: ignore[arg-type]
        workflow,
        cold_trace,
        inputs=inputs,
        model_bindings={"scribe": provider},
        tool_bindings=tools,
        lessons=Lessons(memory),
    )
    warm_trace = folder / f"warm-{workflow}.jsonl"
    warm = run(
        program,  # type: ignore[arg-type]
        workflow,
        warm_trace,
        inputs=inputs,
        model_bindings={},
        tool_bindings=tools,
        lessons=Lessons(memory),
    )
    cold_census = census(events(cold_trace))
    warm_census = census(events(warm_trace))
    return {
        "workflow": workflow,
        "asked_the_model": provider.requests,
        "cold": cold_census,
        "warm": warm_census,
        "same_answer": cold == warm,
        "model_calls_saved": cold_census["live_model"] - warm_census["live_model"],
    }


def whole_file_task() -> dict[str, object]:
    return {
        "one": {
            "task": {"text": "add a function is_even to calc.py, with a test"},
            "path": "calc.py",
            "drafted": {"files": []},
            "failure": "",
        }
    }


def long_python() -> str:
    """A file too long to be written again whole, so it is changed by edits."""

    parts = [ADD]
    for number in range(220):
        parts.append(f"\n\ndef helper_{number}(value):\n    return value + {number}\n")
    return "".join(parts)


def edited_file_task() -> dict[str, object]:
    return {
        "one": {
            "task": {"text": f"add a function is_even to {BIG}, with a test"},
            "path": BIG,
            "drafted": {"files": []},
            "failure": "",
        }
    }


# ---------------------------------------------------------------- the whole task
#
# The drafting steps above are one path of the coder. This runs all of it:
# the task is asked as a person asks it, the program plans its files, drafts
# each one, writes them, runs the project's tests and answers. The script
# answers for the model the first time, with text a correct answer holds, and
# the second run is given no model at all.

ASK = "add a function is_even to calc.py, with a test"
ASK_LONG = "add a function is_even to big.py"
ASK_NEW = "add a file parity.py with a function is_even"
PROJECT = Path(__file__).resolve().parent / "project" / "py"
NEW_TESTS = (
    "from parity import is_even\n\n\n"
    "def test_is_even():\n    assert is_even(4)\n    assert not is_even(5)\n"
)


class Scribble:
    """A model that answers the coder's drafting questions, and counts them.

    Each answer is what its question asks for: the whole file, every line
    already in it kept. A question it was not told how to answer gets an
    empty text, which is what a model with nothing to say returns.
    """

    def __init__(self, answers: dict[str, str]) -> None:
        self.answers = answers
        self.requests = 0
        self.asked: list[str] = []

    def complete(self, request: object) -> ModelResponse:
        self.requests += 1
        said = "\n".join(
            message.content for message in getattr(request, "messages", ())
        )
        self.asked.append(said)
        text = next(
            (answer for needle, answer in self.answers.items() if needle in said), ""
        )
        return ModelResponse(content=text, finish_reason="stop")


class Never:
    """A model that is authorized, and says so if it is asked anything.

    An agent that declares a model cannot run without one authorized, even
    when its task never needs it. This is that model: present, and never
    asked unless a step had nothing learned to answer with.
    """

    def __init__(self) -> None:
        self.requests = 0

    def complete(self, request: object) -> ModelResponse:
        self.requests += 1
        raise ModelProviderError("nothing had been learned for this step")


class WrongFirst:
    """A model whose first answer is unparsable, and whose next is the real one.

    The wrong answer is written down, not asked for, so every run is refused
    at the same step; the retry is the wrapped model's own answer, so what the
    run learns afterwards was still the model's work.
    """

    def __init__(self, inner: object, wrong: str) -> None:
        self.inner = inner
        self.wrong = wrong
        self.requests = 0
        self.refused = 0

    def complete(self, request: object) -> ModelResponse:
        self.requests += 1
        if self.refused == 0:
            self.refused = 1
            return ModelResponse(content=self.wrong, finish_reason="stop")
        return self.inner.complete(request)  # type: ignore[attr-defined]


class Counted:
    """A model that answers as the one it wraps, and counts what was asked.", 

    The agent's own model has to be authorized for a run to start, and this is
    how a run that never reached it can still say so.
    """

    def __init__(self, inner: object) -> None:
        self.inner = inner
        self.requests = 0

    def complete(self, request: object) -> ModelResponse:
        self.requests += 1
        return self.inner.complete(request)  # type: ignore[attr-defined]


def drafting_answers() -> dict[str, str]:
    """What a correct answer to each file's question holds.

    A whole file is written again, so the answer keeps every line the file
    already has: the tests that are there stay there.
    """

    calc = (PROJECT / "calc.py").read_text(encoding="utf-8")
    tests = (PROJECT / "test_calc.py").read_text(encoding="utf-8")
    return {
        # Asked for the test file first, so the needle for the source file
        # cannot pick this question up by its shared ending.
        "complete new test_calc.py": tests.replace(
            "from calc import add, average, clamp",
            "from calc import add, average, clamp, is_even",
        ).rstrip("\n")
        + "\n\n\ndef test_is_even():\n    assert is_even(2)\n    assert not is_even(3)\n",
        "complete new calc.py": calc.rstrip("\n")
        + "\n\n\ndef is_even(n):\n    return n % 2 == 0\n",
    }


def refused(items: list[dict[str, object]]) -> list[str]:
    """The reasons a model step was refused, as the trace recorded them.

    A step that was refused and asked again keeps both the refused answer and
    the reason in its `rejected` list, so the trace says whether the engine was
    what stopped it, and what it said.
    """

    reasons: list[str] = []
    for event in items:
        if not isinstance(event, dict) or event.get("event") != "model_return":
            continue
        for item in event.get("rejected") or ():
            if isinstance(item, dict):
                reasons.append(str(item.get("reason", "")))
    return reasons


def files_in(folder: Path) -> dict[str, str]:
    """Every file a run left, as text, so two runs can be compared."""

    found: dict[str, str] = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        if ".pytest_cache" in path.parts:
            continue
        found[str(path.relative_to(folder)).replace("\\", "/")] = path.read_text(
            encoding="utf-8", errors="replace"
        )
    return found


def long_file() -> str:
    """A file too long to be written again whole, and short enough to be
    shown in full while it is changed by edits: over 6000 characters, and
    under the 10000 after which only the parts a task speaks of are shown.
    """

    parts = [ADD]
    for number in range(220):
        parts.append(f"\n\ndef helper_{number}(value):\n    return value + {number}\n")
        if sum(len(part) for part in parts) > 6200:
            break
    return "".join(parts)


def long_answers() -> dict[str, str]:
    """The edit a correct answer holds: the lines beside where the new
    function goes, copied exactly, and those lines with it added.
    """

    return {
        "with edits; do not write it again": (
            "<<<<<<< FIND\n" + ADD + "=======\n" + ADD + IS_EVEN + ">>>>>>> REPLACE\n"
        )
    }


def long_tests() -> str:
    """The tests the long file already has, which the edit must keep."""

    return "from big import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"


def whole(
    agents: Path,
    folder: Path,
    models: dict[str, object],
    ask: str,
    check: str,
    limit: float = 300.0,
) -> dict[str, object]:
    """One run of the coder's own `main`, as Studio runs it, on the task.

    Every approval is given, as a person saying yes to each change would, and
    the project's own tests are run again afterwards by this script, with a
    line that tries the new function itself: the coder's word that it is done
    counts for nothing.
    """

    app = App(
        agents,
        bind_models=lambda program: dict(models),
        allow_folder=folder,
        allow_shell=True,
    )
    agent = next(key for key in app.agents() if key.startswith("coder/"))
    started = time.monotonic()
    job = app.start(agent, {"text": ask})
    while job.state in ("running", "waiting") and time.monotonic() - started < limit:
        if job.state == "waiting":
            app.decide(job.id, True)
        time.sleep(0.1)
    # A run still working when its time is up is waited for, so the folder is
    # not read, or thrown away, under a call that is still in flight.
    drained = time.monotonic() + 60
    while job.state in ("running", "waiting") and time.monotonic() < drained:
        if job.state == "waiting":
            app.decide(job.id, True)
        time.sleep(0.1)
    seconds = round(time.monotonic() - started, 2)
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    trial = subprocess.run(
        [sys.executable, "-c", check],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    trace = events(job.trace)
    found = census(trace)
    return {
        "state": job.state,
        "error": job.error or "",
        "seconds": seconds,
        "refused": refused(trace),
        **found,
        "tests_pass": tests.returncode == 0,
        "check_pass": trial.returncode == 0,
        "files": files_in(folder),
    }


def whole_task(
    name: str,
    ask: str,
    project: dict[str, str],
    answers: dict[str, str],
    check: str,
    live: object | None = None,
    limit: float = 300.0,
    wrong: str | None = None,
) -> dict[str, object]:
    """The coder's `main` twice on one task, in one memory folder.

    The project is fresh each time, so the second run starts where the first
    did. The agent is copied once, so what the first run learned is there for
    the second, and nothing older is: the copy has no memory or runs of its
    own.
    """

    def started(where: Path) -> None:
        where.mkdir()
        for path, text in project.items():
            (where / path).write_text(text, encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="kosika-learn-task-") as made:
        room = Path(made)
        agents = room / "agents"
        shutil.copytree(
            CODER.parent,
            agents / "coder",
            ignore=shutil.ignore_patterns("memory", "runs"),
        )
        cold_folder = room / "cold"
        started(cold_folder)
        # The cold run is answered by the script unless a live model is
        # given, and the agent's own model is present either way: authorized,
        # and counted so that never reaching it is a fact, not an absence.
        scribe: object = Scribble(answers) if live is None else live
        if wrong is not None:
            scribe = WrongFirst(scribe, wrong)
        # Counted last, so the requests are the model's own: a step that was
        # refused and asked again is two requests and one model step, and only
        # the requests say whether the retry happened.
        scribe = Counted(scribe)
        agent_model = Never() if live is None else Counted(live)
        cold = whole(
            agents,
            cold_folder,
            {"scribe": scribe, "engineer": agent_model},
            ask,
            check,
            limit,
        )
        cold_agent_asked = agent_model.requests
        cold_drafting_asked = scribe.requests  # type: ignore[attr-defined]
        warm_agent = Never()
        warm_folder = room / "warm"
        started(warm_folder)
        warm = whole(
            agents, warm_folder, {"engineer": warm_agent}, ask, check, limit
        )
        warm_agent_asked = warm_agent.requests
    return {
        "name": name,
        "workflow": "main",
        "task": ask,
        "asked_the_model": cold["live_model"],
        "asked_the_drafting_model": cold_drafting_asked,
        "asked_the_agent_model": cold_agent_asked,
        "asked_the_agent_model_warm": warm_agent_asked,
        "cold": cold,
        "warm": warm,
        "same_answer": cold["files"] == warm["files"],
        "model_calls_saved": int(cold["live_model"]) - int(warm["live_model"]),
        "saved_seconds": round(float(cold["seconds"]) - float(warm["seconds"]), 2),
    }


def providers(
    model: str, url: str | None, protocol: str, timeout: float
) -> OpenAICompatibleProvider:
    """The live model that answers the cold run, where it is asked."""

    where = url or (
        "http://localhost:11434"
        if protocol == "ollama"
        else "http://localhost:11434/v1"
    )
    return OpenAICompatibleProvider(
        where,
        model,
        api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
        protocol=protocol,
        timeout=timeout,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument(
        "--model",
        help="A live model to answer the cold run, instead of the script.",
    )
    parser.add_argument("--url", help="Its server, if not the local Ollama.")
    parser.add_argument("--protocol", choices=("ollama", "openai"), default="ollama")
    parser.add_argument(
        "--timeout", type=float, default=600.0, help="Seconds a model may answer once."
    )
    parser.add_argument(
        "--limit-seconds",
        type=float,
        default=300.0,
        help="Seconds one run of a task may take.",
    )
    parser.add_argument(
        "--only",
        help="Task shapes to run: whole, edit, new, refused. All of them by default.",
    )
    parser.add_argument(
        "--no-drafts",
        action="store_true",
        help="Skip the drafting-only measurements and time the whole coder only.",
    )
    return parser.parse_args(argv)


def shapes() -> list[dict[str, object]]:
    """The task shapes the whole coder is measured on.

    The questions the drafting step asks differently: a short file written
    again whole, a long one changed by edits, a file that does not exist yet
    with no lines to keep, and one whose first answer is wrong, so the
    program's own check of it can be seen refusing and asking again.
    """

    return [
        {
            "key": "whole",
            "name": "named file, written whole",
            "ask": ASK,
            "project": {
                "calc.py": (PROJECT / "calc.py").read_text(encoding="utf-8"),
                "test_calc.py": (PROJECT / "test_calc.py").read_text(encoding="utf-8"),
            },
            "answers": drafting_answers(),
            "check": "import calc\nassert calc.is_even(2)\nassert not calc.is_even(3)",
        },
        {
            "key": "edit",
            "name": "long named file, changed by edits",
            "ask": ASK_LONG,
            "project": {"big.py": long_file(), "test_big.py": long_tests()},
            "answers": long_answers(),
            "check": "import big\nassert big.is_even(2)\nassert not big.is_even(3)",
        },
        {
            "key": "new",
            "name": "new file, written from nothing",
            "ask": ASK_NEW,
            "project": {"test_parity.py": NEW_TESTS},
            "answers": {
                "parity.py does not exist yet": (
                    "def is_even(n):\n    return n % 2 == 0\n"
                )
            },
            "check": (
                "import parity\nassert parity.is_even(2)\nassert not parity.is_even(3)"
            ),
        },
        {
            "key": "refused",
            "name": "wrong answer, refused by the engine",
            "ask": ASK_NEW,
            "project": {"test_parity.py": NEW_TESTS},
            "answers": {
                "parity.py does not exist yet": (
                    "def is_even(n):\n    return n % 2 == 0\n"
                )
            },
            "wrong": WRONG,
            "check": (
                "import parity\nassert parity.is_even(2)\nassert not parity.is_even(3)"
            ),
        },
    ]


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    live = (
        providers(args.model, args.url, args.protocol, args.timeout)
        if args.model
        else None
    )
    report: list[dict[str, object]] = []
    if not args.no_drafts:
        program = load_program(CODER)
        with tempfile.TemporaryDirectory(prefix="kosika-learn-") as made:
            folder = Path(made)
            memory = folder / "memory"
            (folder / "calc.py").write_text(ADD, encoding="utf-8")
            (folder / BIG).write_text(long_python(), encoding="utf-8")
            report = [
                twice(program, "draft_one", whole_file_task(), WHOLE, folder, memory),
                twice(program, "draft_one", edited_file_task(), PATCH, folder, memory),
            ]
    wanted = args.only.split(",") if args.only else None
    task = [
        whole_task(
            str(shape["name"]),
            str(shape["ask"]),
            shape["project"],  # type: ignore[arg-type]
            shape["answers"],  # type: ignore[arg-type]
            str(shape["check"]),
            live,
            args.limit_seconds,
            wrong=str(shape["wrong"]) if shape.get("wrong") else None,
        )
        for shape in shapes()
        if wanted is None or shape["key"] in wanted
    ]
    print(
        json.dumps(
            {
                "schema": "kosika.coder-learn/v1",
                "model": args.model or "script",
                "runs": report,
                "tasks": task,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
