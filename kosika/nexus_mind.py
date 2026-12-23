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
from collections import deque
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

from . import kosi_door, kosi_memory, kosi_voice

ROOT = Path(__file__).resolve().parent.parent
WORKER = Path(__file__).with_name("nexus_worker.py")
#: Local models Nexus knows how to use, best first.
LOCAL = ("granite4.2:3b", "lfm3:1.7b", "qwen3:1.7b", "qwen2.5-coder:3b")
TURNS = 6
PATIENCE = 170.0  # seconds; the window itself gives up at three minutes
WRITES = re.compile(r"\b(kosika|kos|programs?|code|coding|workflows?)\b", re.IGNORECASE)

#: What asks for the list of tools; "who are you" and "explain Kosika" are talk.
CAPS = re.compile(r"what (can|tools)|capabilit|\babilit|your tools", re.IGNORECASE)

#: "What can you do that Kosi can't" is about the two of them, not about tools.
BOTH = re.compile(r"^(hey |so |nexus,? )*(what|how|who|why|which|are|is|do)\b(?=.*\bkosi\b).*\b(you|your|nexus)\b", re.IGNORECASE)

#: Whole asks only: "is the router on", never "is the router on GitHub".
RUNNING = re.compile(r"^(hey |so |nexus )*(what|which|is|are)\b.*\b(running|on|up|online|connected)"
                     r"( right now| now| today| at the moment| currently)*$")
PLACES = re.compile(r"\b(kosika|studio|ollama|router|parts?|everything)\b")

SUM_LEAD = re.compile(r"^(hey |so |nexus |please )*(what is|what's|whats|how much is|calculate|compute|work out)? ")
SUM_WORDS = (("multiplied by", "*"), ("divided by", "/"), ("times", "*"), ("plus", "+"), ("minus", "-"), ("over", "/"),
             ("x", "*"), ("×", "*"), ("÷", "/"), ("−", "-"))

_talk: deque[tuple[str, str]] = deque(maxlen=TURNS)
_talk_lock = threading.Lock()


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


def model() -> dict[str, str] | None:
    """NEXUS_MODEL, or a model from where you let the chat go (kosi_voice.py):
    this laptop unless you said yes to the cloud. Never the model router, which
    may pass your words on to a cloud service."""

    named = os.environ.get("NEXUS_MODEL", "")
    if named.startswith("ollama:"):
        return {"model": named[len("ollama:"):], "base_url": kosi_voice.OLLAMA + "/v1"}
    if named:
        return {"model": named}
    if kosi_voice.place() == "cloud":
        return {"model": "groq:" + kosi_voice.CLOUD_MODEL}  # its key is in Studio's environment
    have = kosi_voice._installed()
    found = next((name for name in LOCAL if name in have), "") or kosi_voice.local_model(have)
    return {"model": found, "base_url": kosi_voice.OLLAMA + "/v1"} if found else None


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


def think(text: str, history: list[tuple[str, str]], chosen: dict[str, str], runner: str,
          told: Callable[[str], None]) -> str:
    """One turn in the worker. Raises RuntimeError in words when it fails."""

    given = {**chosen, "text": text, "history": history, "kosika_python": sys.executable, "root": str(ROOT),
             "tools": bool(WRITES.search(" ".join([text, *(you for you, _ in history[-2:])])))}
    hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    worker = subprocess.Popen([runner, str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=hidden)
    late = threading.Event()

    def stop() -> None:
        late.set()
        worker.kill()

    clock = threading.Timer(PATIENCE, stop)
    clock.start()
    try:
        assert worker.stdin is not None and worker.stdout is not None
        try:
            worker.stdin.write(json.dumps(given))
            worker.stdin.close()
        except OSError:
            pass  # it stopped at once: its silence is told below
        for line in worker.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if "step" in event:
                told(str(event["step"]))
            elif event.get("answer"):
                return str(event["answer"])
            elif "error" in event:
                raise RuntimeError(str(event["error"]))
    finally:
        clock.cancel()
        worker.kill()
        worker.wait()
        if worker.stdout is not None:
            worker.stdout.close()
    raise RuntimeError(f"no answer in {int(PATIENCE)} seconds" if late.is_set() else "it stopped without an answer")


def ask(text: str, emit: Callable[[dict[str, Any]], None] | None = None,
        health: Callable[[], dict[str, Any]] | None = None, **studio: Any) -> dict[str, Any]:
    """Nexus's answer. health tells which services answer now; the rest of
    studio goes to Kosika's own ask (runs, think)."""

    text = text.strip()[:500]

    def by_kosika(first: list[dict[str, Any]]) -> dict[str, Any]:
        answer = kosi_memory.remembered_ask(text, kosi_door.ask, emit=emit, **studio)
        if first and isinstance(answer, dict):
            answer["steps"] = first + list(answer.get("steps") or [])
        return answer

    steps: list[dict[str, Any]] = kosi_door._LiveSteps(emit)
    began = time.time()
    for said, tool, by in ((worked_out(text), "Sum", "Worked out exactly, with no model"),
                           (running(text, health), "Services", "Looked up on this computer just now, with no model")):
        if said:
            plan = {"tools": [tool], "steps": [f"1. {tool}: {text[:120]}"], "on": [True], "by": "word rules", "why": "code can answer this exactly"}
            kosi_door._say_plan(emit, plan)
            steps.append(kosi_door._step(by, began, short=tool))
            with _talk_lock:
                _talk.append((text, said))
            return {"plan": plan, "tool": tool, "mind": {"answer": said, "model": "", "by": by}, "steps": steps}
    if has_sign(text):
        return by_kosika([])
    runner, chosen = python(), model()
    if runner is None or chosen is None:
        steps.append(kosi_door._step(f"Nexus's own mind was not used: {ready().get('why', 'it is not ready')}", began, short="Own mind not used"))
        return by_kosika(steps)
    name = chosen["model"]
    plan = {"tools": ["Pydantic AI"], "steps": ["1. Pydantic AI: " + text[:120]], "on": [True],
            "by": "word rules", "why": "no Kosika tool fits, so Nexus thinks for itself"}
    kosi_door._say_plan(emit, plan)
    with _talk_lock:
        history = list(_talk)
    try:
        said = think(text, history, chosen, runner,
                     lambda tool: steps.append(kosi_door._step("Nexus used " + tool + ", through Kosika's MCP server", began, short=tool)))
    except (RuntimeError, OSError) as exc:
        steps.append(kosi_door._step(f"Pydantic AI on {name} did not answer ({str(exc)[:200]}), so Kosika did", began, short="Own mind failed"))
        return by_kosika(steps)
    with _talk_lock:
        _talk.append((text, said))
    steps.append(kosi_door._step(f"Pydantic AI answered, on {name}. Nobody checked the answer", began, short="Think"))
    return {"plan": plan, "tool": "Pydantic AI", "mind": {"answer": said, "model": name}, "steps": steps}
