"""Nexus's own mind in the desktop window: outside agent software beside Kosika.

What Kosika's word rules can tell (a drawing, a part to open, an action that
needs a yes) goes to Kosika, exactly as it does for Kosi. A plain sum and what
is running are answered here by code, with no model. Only an ask they
have no sign for goes to Pydantic AI, in its own process (nexus_worker.py).
When that is not set up, has no model or fails, Kosika answers as before and
a step says why. Talk is kept in memory for this Studio only, never on disk.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from collections import deque
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

from . import app_build, kosi_door, kosi_memory, kosi_voice, nexus_news, nexus_worker, study_site

ROOT = Path(__file__).resolve().parent.parent
WORKER = Path(__file__).with_name("nexus_worker.py")
#: Local models Nexus knows how to use, best first.
LOCAL = ("granite4.2:3b", "lfm3:1.7b", "qwen3:1.7b", "qwen2.5-coder:3b")
TURNS = 6
PATIENCE = 170.0  # seconds; the window itself gives up at three minutes
IDLE = 600.0  # seconds its process is kept after an answer; it holds memory
MOST = 4000  # letters of an ask its own mind reads, so that a program fits
CODE = re.compile(r"\b(kos|programs?|code|coding|functions?|workflows?)\b", re.IGNORECASE)
KOSIKA = re.compile(r"\b(kosika|kos)\b", re.IGNORECASE)
WRITE = re.compile(r"^\W*(?:(?:please|can you|could you|nexus|now|hey)\W+)*(write|make|create|build|give me|show me)\b", re.IGNORECASE)
#: "Add a test to this program", with the program under it.
TESTS = re.compile(r"^\W*(?:(?:please|can you|could you|nexus|now|hey)\W+)*(?:add|write|make|create|give)\b[^.:\n]*\btests?\b", re.IGNORECASE)
MEND = re.compile(r"\b(fix\w*|fail\w*|wrong|errors?|broken|mend|repair|correct|bugs?)\b|n't work|not work", re.IGNORECASE)
#: Where a pasted program begins: a declaration at the start of a line.
PASTED = re.compile(r'(?m)^[ \t]*(?:fn \w+\s*\(|record \w+\s*\{|workflow \w+\s*\(|test ")')

#: What asks for the list of tools; "who are you" and "explain Kosika" are talk.
#: A function or a test that begins in the middle of a line.
ONE_LINE = re.compile(r'(?:(?<=[^\s\w])[ \t]*|(?<=\w)[ \t]+)(?=fn \w+\([^)\n]*\)[^{\n]*\{|test "[^"\n]*"\s*\{)')
CAPS = re.compile(r"what (can|tools)|capabilit|\babilit|your tools", re.IGNORECASE)

#: "What can you do that Kosi can't" is about the two of them, not about tools.
BOTH = re.compile(r"^(hey |so |nexus,? )*(what|how|who|why|which|are|is|do)\b(?=.*\bkosi\b).*\b(you|your|nexus)\b", re.IGNORECASE)

COMPARED = re.compile(r"\bcan\b|\bcan't|\bcannot\b|\bdiffer|\bbetter\b|\bcompare|\bthan\b|\bversus\b|\bvs\b", re.IGNORECASE)

#: Whole asks only: "is the router on", never "is the router on GitHub".
RUNNING = re.compile(r"^(hey |so |nexus )*(what|which|is|are)\b.*\b(running|on|up|online|connected)"
                     r"( right now| now| today| at the moment| currently)*$")
PLACES = re.compile(r"\b(kosika|studio|ollama|router|parts?|everything)\b")

SUM_LEAD = re.compile(r"^(hey |so |nexus |please )*(what is|what's|whats|how much is|calculate|compute|work out)? ")
SUM_WORDS = (("multiplied by", "*"), ("divided by", "/"), ("times", "*"), ("plus", "+"), ("minus", "-"), ("over", "/"),
             ("x", "*"), ("×", "*"), ("÷", "/"), ("−", "-"))

#: Models here that write Kosika best, measured on the same few programs: 10 of
#: 10 for the first; 5 of 6 for the second on a laptop, where qwen3:1.7b had 2.
WRITERS = ("qwen3:4b-instruct", "qwen2.5-coder:3b")

_talk: deque[tuple[str, str]] = deque(maxlen=TURNS)
_talk_lock = threading.Lock()
_kept: tuple[str, subprocess.Popen[str]] | None = None  # who runs it, and the process
_turn_lock = threading.Lock()  # one turn at a time, and _kept with it
_rest: threading.Timer | None = None
_woken: set[str] = set()  # the local models Nexus itself has asked; only these may it put to sleep
SPARE = 2**30  # bytes left for everything else once a model is in memory

#: Small models make this one up, so it is written here.
BESIDE_KOSI = ("We share the same tools, pages and approval gate, so neither of us can do much the other can't. "
               "Kosi plans with Kosika's own rules and can hand a job to a helper agent. I think with Pydantic AI, "
               "software made outside Kosika, so you can compare the two and improve Kosika.")


def python() -> str | None:
    """The Python that has Pydantic AI: NEXUS_PYTHON, the nexus-env folder
    beside Kosi's own files, or the one Studio runs on."""

    named = os.environ.get("NEXUS_PYTHON")
    if named:
        return named if Path(named).is_file() else None
    env = kosi_door.kosi_home() / "nexus-env"
    for inside in ("Scripts/python.exe", "bin/python"):
        if (env / inside).is_file():
            return str(env / inside)
    return sys.executable if importlib.util.find_spec("pydantic_ai") else None


def model(job: str = "") -> dict[str, str] | None:
    """NEXUS_MODEL, or a model from where you let the chat go (kosi_voice.py):
    this laptop unless you said yes to the cloud. Never the model router, which
    may pass your words on to a cloud service. A program to write or mend goes
    to a model here that is good at that, when there is one."""

    named = os.environ.get("NEXUS_MODEL", "")
    if named.startswith("ollama:"):
        return {"model": named[len("ollama:"):], "base_url": kosi_voice.OLLAMA + "/v1"}
    if named:
        return {"model": named}
    if kosi_voice.place() == "cloud":
        return {"model": "groq:" + kosi_voice.CLOUD_MODEL}  # its key is in Studio's environment
    have = kosi_voice._installed()
    found = next((name for name in ((*WRITERS, *LOCAL) if job in ("write", "mend", "test") else LOCAL) if name in have), "") or kosi_voice.local_model(have)
    return {"model": found, "base_url": kosi_voice.OLLAMA + "/v1"} if found else None


def _free() -> int | None:
    """Bytes of memory a program can still take here; None when unknown."""

    try:
        if sys.platform == "win32":
            from .mayaos import _windows_memory
            used, total = _windows_memory()
            return total - used if total else None
        found = re.search(r"MemAvailable:\s+(\d+) kB", Path("/proc/meminfo").read_text())
        return int(found[1]) * 1024 if found else None
    except (OSError, AttributeError):
        return None


def _ollama(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    sent = urllib.request.Request(kosi_voice.OLLAMA + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(sent, timeout=10) as answer:
        return json.load(answer)


def make_room(chosen: dict[str, str]) -> list[str]:
    """Before a local model is loaded: when memory is short, the other local
    models Nexus woke are put to sleep. Ollama lets one finish what it is
    saying first. Gives their names; when anything is unknown, does nothing."""

    if chosen.get("base_url") != kosi_voice.OLLAMA + "/v1":
        return []
    name, slept = chosen["model"], []
    others = _woken - {name}
    _woken.add(name)
    if not others:
        return []
    try:
        awake = {one["name"] for one in _ollama("/api/ps").get("models") or []}
        size = next((one["size"] for one in _ollama("/api/tags").get("models") or [] if one["name"] == name), 0)
        free = _free()
        if name in awake or not size or free is None or free >= size + SPARE:
            return []
        for other in sorted(others & awake):
            _ollama("/api/generate", {"model": other, "keep_alive": 0})
            _woken.discard(other)
            slept.append(other)
    except (OSError, ValueError, KeyError, TypeError):
        pass  # it only saves memory; the ask goes on without it
    return slept


def ready() -> dict[str, Any]:
    """What the window shows about Nexus's own mind."""

    if python() is None:
        return {"ready": False, "why": "Pydantic AI is not set up"}
    chosen = model()
    if chosen is None:
        return {"ready": False, "why": "no model is running"}
    return {"ready": True, "model": chosen["model"]}


def _exact(node: ast.AST) -> Fraction:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return Fraction(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_exact(node.operand)
    if isinstance(node, ast.BinOp):
        a, b = _exact(node.left), _exact(node.right)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            return a / b
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dec":
        return Fraction(node.args[0].value)  # type: ignore[attr-defined]
    raise ValueError("not a plain sum")


def worked_out(text: str) -> str | None:
    """The exact answer when the whole ask is one sum with + - * /; else None."""

    low = SUM_LEAD.sub("", " ".join(text.lower().split()).rstrip("?=. !") + " ", count=1).strip()
    for word, sign in SUM_WORDS:
        low = re.sub(rf"(?<![a-z]){re.escape(word)}(?![a-z])", f" {sign} ", low)
    low = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", low)
    if not re.fullmatch(r"[\d.+\-*/() ]+", low) or not re.search(r"\d[ )]*[+\-*/]", low) or "**" in low or "//" in low:
        return None
    shown = " ".join(re.sub(r"([+*/]|(?<=[\d)])\s*-)", r" \1 ", low).split()).replace("*", "×").replace("/", "÷")
    # As text first: 0.1 + 0.2 is 0.3 here. Leading zeros (007) are fine too.
    given = re.sub(r"\d+(\.\d+)?|\.\d+", lambda m: f"dec('{m[0]}')", low)
    try:
        got = _exact(ast.parse(given.strip(), mode="eval").body)
    except ZeroDivisionError:
        return f"{shown} has no answer: nothing can be divided by zero."
    except (SyntaxError, ValueError, RecursionError):
        return None
    left = got.denominator
    for prime in (2, 5):
        while left % prime == 0:
            left //= prime
    if got.denominator == 1:
        return f"{shown} = {got.numerator:,}."
    places = len(str(got.denominator)) * 4
    if left == 1 and places <= 24:  # it ends, so it can be written in full
        whole = f"{abs(got.numerator) * 10**places // got.denominator:0{places + 1}d}"
        return f"{shown} = {'-' if got < 0 else ''}{int(whole[:-places]):,}.{whole[-places:].rstrip('0')}."
    return f"{shown} is about {float(got):,.6g}, or exactly {got.numerator}/{got.denominator}."


def running(text: str, health: Callable[[], dict[str, Any]] | None) -> str | None:
    """What is running, looked up now, when that is what the ask wants."""

    low = " ".join(text.lower().split()).rstrip("?. !")
    if health is None or not RUNNING.search(low) or not PLACES.search(low):
        return None
    now = health()
    count = len(now.get("local_models") or [])
    mind = ready()
    said = ["Studio is running",
            f"Ollama is running, with {count} model{'' if count == 1 else 's'} on this laptop" if now.get("ollama") else "Ollama is off",
            "the model router is running" if now.get("router") else "the model router is off",
            f"my own mind is ready, on {mind['model']}" if mind["ready"] else f"my own mind is not ready: {mind['why']}"]
    return ". ".join(line[0].upper() + line[1:] for line in said) + "."


def has_sign(text: str) -> bool:
    """Whether Kosika's own rules know what this ask wants."""

    if study_site.wanted(text) or app_build.wanted(text):
        return True
    if job_of(text)["job"] in ("write", "mend", "test"):
        return False  # Kosika's code helper knows a few programs by heart; Nexus writes yours and has it tested
    if kosi_door.form_wanted(text) or kosi_door.actions_wanted(text):
        return True
    for workflow in ("studio_dive_wanted", "studio_link", "studio_caps_wanted"):
        if workflow == "studio_caps_wanted" and BOTH.search(text):
            return False
        if kosi_door.run_kos(kosi_door.STUDIO_KOS, workflow, {"a": {"text": text}}).get("found"):
            return True
    route = kosi_door.run_kos(kosi_door.FRONT / "front_door.kos", "front_route", {"ask": {"text": text}},
                              memory=kosi_door.kosi_home() / "memory")
    if route.get("tool") == "Capabilities" and route.get("by") == "word rules":
        return bool(CAPS.search(text))
    return route.get("by") != "default"


def on_lines(text: str) -> str:
    """The ask with code typed on one line put on lines of its own, since the
    ask box is one line until you press Shift and Enter."""

    head = ONE_LINE.search(text)
    if head is None:
        return text
    before, code = text[:head.start()], "\n" + ONE_LINE.sub("\n", text[head.end():])
    parts = re.split(r'(?m)^(?=test ")', code)
    for i, part in enumerate(parts):
        if part.startswith('test "'):
            part = re.sub(r"[ \t]+(?=(?:expect|let) )", "\n  ", part)
            parts[i] = re.sub(r"(?m)(?<=\S)[ \t]+\}[ \t]*$", "\n}", part)
    return before + "".join(parts)


def job_of(text: str) -> dict[str, Any]:
    """What the ask wants with a program, decided by words: "write" with the
    tests you gave, "mend" with what Kosika finds in yours and the functions to
    keep, "code" for other talk about code, or ""."""

    at = PASTED.search(text)
    asked, source = (text[:at.start()], text[at.start():].replace("```", "").strip() + "\n") if at else (text, "")
    heads = nexus_worker.heads_of(source)
    if source and TESTS.search(asked) and nexus_worker.without_tests(source):
        return {"job": "test", "source": source}
    if heads and MEND.search(asked):
        from .mcp_server import ToolInputError, test_program

        try:
            found = nexus_worker.faults_of(test_program({"source": source}))
        except ToolInputError as exc:
            found = [str(exc)]
        return {"job": "mend", "keep": heads, "found": found, "source": source}
    if not heads and WRITE.search(asked) and CODE.search(asked) and KOSIKA.search(asked):
        return {"job": "write", "tests": source}
    return {"job": "code" if heads or CODE.search(asked) else ""}


def mended(text: str) -> tuple[str, str] | None:
    """The answer and the program, when a rule alone mends what you pasted and
    Kosika's tests then pass. No model is needed for that."""

    job = job_of(text)
    if job["job"] != "mend":
        return None
    program, notes = nexus_worker.tidied(job["source"])
    if not notes:
        return None
    from .mcp_server import test_program

    got = test_program({"source": program})
    if nexus_worker.faults_of(got) or not got.get("tests"):
        return None
    return nexus_worker.told_of(program, got, {**job, "notes": notes}), program


def _start(runner: str) -> subprocess.Popen[str]:
    hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen([runner, str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=hidden)


def _end(worker: subprocess.Popen[str]) -> None:
    worker.kill()
    worker.wait()
    for pipe in (worker.stdin, worker.stdout):
        try:
            if pipe is not None:
                pipe.close()
        except OSError:
            pass  # words it never took


def _drop() -> None:
    """Forget the kept process. Called with _turn_lock held."""

    global _kept
    if _kept is not None:
        _end(_kept[1])
        _kept = None


def rest(worker: subprocess.Popen[str] | None = None) -> None:
    """Stop the kept process; with worker, only if it is still that one."""

    with _turn_lock:
        if worker is None or (_kept is not None and _kept[1] is worker):
            _drop()


def think(text: str, history: list[tuple[str, str]], chosen: dict[str, str], runner: str,
          told: Callable[[str], None], tried: Callable[[dict[str, Any]], None] | None = None,
          tries: int = 0, patience: float | None = None) -> str:
    """One turn in the worker. tries, when nobody is waiting at a window, gives a
    program that many tries and a longer card of the language. told hears each step, and tried each try at a
    program, while it is written and once it is tested. Raises RuntimeError in words when it fails."""

    global _kept, _rest
    given = {**chosen, "text": text, "history": history, "kosika_python": sys.executable, "root": str(ROOT),
             **job_of(text), **({"tries": tries} if tries else {})}
    with _turn_lock:
        if _rest is not None:
            _rest.cancel()
        if _kept is not None and (_kept[0] != runner or _kept[1].poll() is not None):
            _drop()
        used_before = _kept is not None
        while True:
            if _kept is None:
                _kept = (runner, _start(runner))
            worker = _kept[1]
            try:
                said = _turn(worker, given, told, tried, patience or PATIENCE)
            except _Silent:
                # A kept process may have died between two asks: once more, fresh.
                _drop()
                if used_before:
                    used_before = False
                    continue
                raise RuntimeError("it stopped without an answer") from None
            except BaseException:
                _drop()
                raise
            break
        _rest = threading.Timer(IDLE, rest, (worker,))
        _rest.daemon = True
        _rest.start()
        return said


class _Silent(Exception):
    """The process ended without a word about this ask."""


def _turn(worker: subprocess.Popen[str], given: dict[str, Any], told: Callable[[str], None],
          tried: Callable[[dict[str, Any]], None] | None, patience: float) -> str:
    late = threading.Event()

    def stop() -> None:
        late.set()
        worker.kill()

    clock = threading.Timer(patience, stop)
    clock.start()
    heard = False
    try:
        assert worker.stdin is not None and worker.stdout is not None
        try:
            worker.stdin.write(json.dumps(given) + "\n")
            worker.stdin.flush()
        except OSError:
            pass  # it stopped at once: its silence is told below
        for line in iter(worker.stdout.readline, ""):
            try:
                event = json.loads(line)
            except ValueError:
                continue
            heard = True
            if "step" in event:
                told(str(event["step"]))
            elif "try" in event:
                if tried is not None:
                    tried(event["try"])
            elif event.get("answer"):
                return str(event["answer"])
            elif "error" in event:
                raise RuntimeError(str(event["error"]))
            elif "answer" in event:
                raise RuntimeError("it answered with nothing")
    finally:
        clock.cancel()
    if late.is_set():
        raise RuntimeError(f"no answer in {int(patience)} seconds")
    if heard:
        raise RuntimeError("it stopped without an answer")
    raise _Silent


def ask(text: str, emit: Callable[[dict[str, Any]], None] | None = None,
        health: Callable[[], dict[str, Any]] | None = None, **studio: Any) -> dict[str, Any]:
    """Nexus's answer. health tells which services answer now; the rest of
    studio goes to Kosika's own ask (runs, think)."""

    given = text.strip()
    whole, text = on_lines(given[:MOST]), given[:500]

    def by_kosika(first: list[dict[str, Any]]) -> dict[str, Any]:
        answer = kosi_memory.remembered_ask(given, kosi_door.ask, emit=emit, **studio)
        if first and isinstance(answer, dict):
            answer["steps"] = first + list(answer.get("steps") or [])
        return answer

    steps: list[dict[str, Any]] = kosi_door._LiveSteps(emit)
    began = time.time()
    for said, tool, by in ((worked_out(text), "Sum", "Worked out exactly, with no model"),
                           (running(text, health), "Services", "Looked up on this computer just now, with no model"),
                           (nexus_news.answer(text), "Journal", "Read from my own journal, with no model"),
                           (BESIDE_KOSI if BOTH.search(text) and COMPARED.search(text) else None, "Talk", "Written by hand, with no model")):
        if said:
            plan = {"tools": [tool], "steps": [f"1. {tool}: {text[:120]}"], "on": [True], "by": "word rules", "why": "this needs no model"}
            kosi_door._say_plan(emit, plan)
            steps.append(kosi_door._step(by, began, short=tool))
            with _talk_lock:
                _talk.append((text, said))
            return {"plan": plan, "tool": tool, "mind": {"answer": said, "model": "", "by": by}, "steps": steps}
    if made := mended(whole):
        said, program = made
        by = "Mended by a rule and tested by Kosika, with no model"
        plan = {"tools": ["Kosika's tests"], "steps": ["1. Kosika's tests: " + text[:120]], "on": [True], "by": "word rules", "why": "this needs no model"}
        kosi_door._say_plan(emit, plan)
        steps.append(kosi_door._step(by, began, short="kosika_test"))
        with _talk_lock:
            _talk.append((whole, said))
        one = {"n": 1, "of": 1, "state": "passed", "text": program, "faults": []}
        return {"plan": plan, "tool": "Kosika's tests", "mind": {"answer": said, "model": "", "by": by, "tries": [one]}, "steps": steps}
    if has_sign(whole):
        return by_kosika([])
    runner, chosen = python(), model(job_of(whole)["job"])
    if runner is None or chosen is None:
        steps.append(kosi_door._step(f"Nexus's own mind was not used: {ready().get('why', 'it is not ready')}", began, short="Own mind not used"))
        return by_kosika(steps)
    name = chosen["model"]
    plan = {"tools": ["Pydantic AI"], "steps": ["1. Pydantic AI: " + text[:120]], "on": [True],
            "by": "word rules", "why": "no Kosika tool fits, so Nexus thinks for itself"}
    kosi_door._say_plan(emit, plan)
    with _talk_lock:
        history = list(_talk)
    tries: dict[int, dict[str, Any]] = {}  # each as it was last told

    def tried(one: dict[str, Any]) -> None:
        tries[int(one["n"])] = one
        if emit is not None:
            emit({"try": one})

    if slept := make_room(chosen):
        steps.append(kosi_door._step(f"Memory is short, so {' and '.join(slept)} went to sleep before {name} starts", began, short="Make room"))
    try:
        said = think(whole, history, chosen, runner,
                     lambda tool: steps.append(kosi_door._step("Nexus used " + tool + ", through Kosika's MCP server", began, short=tool)), tried)
    except (RuntimeError, OSError) as exc:
        steps.append(kosi_door._step(f"Pydantic AI on {name} did not answer ({str(exc)[:200]}), so Kosika did", began, short="Own mind failed"))
        return by_kosika(steps)
    with _talk_lock:
        _talk.append((whole, said))
    last = list(tries.values())[-1]["state"] if tries else ""
    by = f"Pydantic AI on {name} wrote the program, and Kosika {'checked' if last == 'untested' else 'tested'} it" if any(s.get("short") == "kosika_test" for s in steps) else ""
    steps.append(kosi_door._step(by or f"Pydantic AI answered, on {name}. Nobody checked the answer", began, short="Think"))
    return {"plan": plan, "tool": "Pydantic AI", "mind": {"answer": said, "model": name, "by": by, **({"tries": list(tries.values())} if tries else {})}, "steps": steps}
