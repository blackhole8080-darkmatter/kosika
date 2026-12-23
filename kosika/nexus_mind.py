"""Nexus's own mind in the desktop window: outside agent software beside Kosika.

What Kosika's word rules can tell (a drawing, a part to open, an action that
needs a yes) goes to Kosika, exactly as it does for Kosi. Only an ask they
have no sign for goes to Pydantic AI, in its own process (nexus_worker.py).
When that is not set up, has no model or fails, Kosika answers as before and
a step says why. Talk is kept in memory for this Studio only, never on disk.
"""

from __future__ import annotations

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
from pathlib import Path
from typing import Any, Callable

from . import ai_page, kosi_door, kosi_memory

ROOT = Path(__file__).resolve().parent.parent
WORKER = Path(__file__).with_name("nexus_worker.py")
#: Local models Nexus knows how to use, best first.
LOCAL = ("granite4.2:3b", "lfm3:1.7b", "qwen3:1.7b", "qwen2.5-coder:3b")
OLLAMA = "http://127.0.0.1:11434"
TURNS = 6
PATIENCE = 170.0  # seconds; the window itself gives up at three minutes
WRITES = re.compile(r"\b(kosika|kos|programs?|code|coding|workflows?)\b", re.IGNORECASE)

#: What asks for the list of tools; "who are you" and "explain Kosika" are talk.
CAPS = re.compile(r"what (can|tools)|capabilit|\babilit|your tools", re.IGNORECASE)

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
    """NEXUS_MODEL, Kosika's model router, or a local model that is installed."""

    named = os.environ.get("NEXUS_MODEL", "")
    if named.startswith("ollama:"):
        return {"model": named[len("ollama:"):], "base_url": OLLAMA + "/v1"}
    if named:
        return {"model": named}
    if ai_page.router_up():
        return {"model": ai_page.MODEL, "base_url": f"http://127.0.0.1:{ai_page.ROUTER_PORT}/v1"}
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=2) as got:
            have = {str(m.get("name")) for m in json.load(got).get("models", [])}
    except (OSError, ValueError):
        return None
    found = next((name for name in LOCAL if name in have), None)
    return {"model": found, "base_url": OLLAMA + "/v1"} if found else None


def ready() -> dict[str, Any]:
    """What the window shows about Nexus's own mind."""

    if python() is None:
        return {"ready": False, "why": "Pydantic AI is not set up"}
    chosen = model()
    if chosen is None:
        return {"ready": False, "why": "no model is running"}
    return {"ready": True, "model": chosen["model"]}


def has_sign(text: str) -> bool:
    """Whether Kosika's own rules know what this ask wants."""

    if kosi_door.form_wanted(text) or kosi_door.actions_wanted(text):
        return True
    for workflow in ("studio_dive_wanted", "studio_link", "studio_caps_wanted"):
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


def ask(text: str, emit: Callable[[dict[str, Any]], None] | None = None, **studio: Any) -> dict[str, Any]:
    """Nexus's answer. studio goes to Kosika's own ask (runs, think)."""

    text = text.strip()[:500]

    def by_kosika(first: list[dict[str, Any]]) -> dict[str, Any]:
        answer = kosi_memory.remembered_ask(text, kosi_door.ask, emit=emit, **studio)
        if first and isinstance(answer, dict):
            answer["steps"] = first + list(answer.get("steps") or [])
        return answer

    if has_sign(text):
        return by_kosika([])
    steps: list[dict[str, Any]] = kosi_door._LiveSteps(emit)
    began = time.time()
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
