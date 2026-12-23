"""Kosi's memory: every ask Kosi answers is kept on the Kosika Brain's
timeline, and the next ask like it is planned with that in view.

Before planning, Kosi asks the Brain (std/brain_core.kos brain_sense) for
this talk so far and the past asks nearest this one, by words. After
answering, it keeps the ask as one episode (brain_record): which tools the
plan picked, why, which lesson or rule decided it, and how it went.

How it went is honest. Only an answer whose result code checked while
answering may be "passed". The Nexus relay uses a shared verifier; the
other tools are "unchecked" on success and "failed" when a run fails.
brain_core itself also refuses "passed" with no checker.

The memory panel in the Kosi window (view "memory") reads the same files:
the Brain's timeline and working memory (brain_page.memory_folder()) and
the lessons Kosi was taught (kosi_door.kosi_home()/memory/brain.json).
Nothing leaves this computer.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

BRAIN_CORE = Path(__file__).parent / "std" / "brain_core.kos"
PART = "kosi"
RECALLED_MOST = 3

_lock = threading.Lock()


def folder() -> Path:
    from .brain_page import memory_folder

    return memory_folder()


def session(now: float | None = None) -> str:
    """One talk per day: what was asked today stays in working memory."""

    return "kosi-" + time.strftime("%Y-%m-%d", time.localtime(now))


def _at(now: float | None = None) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(now))


def _run(workflow: str, given: dict[str, Any]) -> dict[str, Any]:
    from .kosi_door import run_kos

    path = folder()
    path.mkdir(parents=True, exist_ok=True)
    name = "t" if workflow == "brain_sense" else "d"
    with _lock:  # one writer at a time: the timeline only ever grows
        return run_kos(BRAIN_CORE, workflow, {name: given}, memory=path)


def recall(text: str, now: float | None = None) -> dict[str, Any]:
    """This talk so far and the past asks nearest this one.
    {"working": [...], "episodes": [...], "by": "words"} or {"error": ...}."""

    got = _run("brain_sense", {"ask": text, "part": PART, "session": session(now), "at": _at(now)})
    if "error" in got:
        return got
    return {"working": list(got.get("working") or []), "episodes": list(got.get("episodes") or [])[:RECALLED_MOST], "by": str(got.get("by", ""))}


def outcome(answer: dict[str, Any]) -> tuple[str, str]:
    """(outcome, checked_by) for one answer, never kinder than the checks."""

    tool = str(answer.get("tool", ""))
    if answer.get("helpers"):
        # Your no is not the helper's failure; only a run that broke is.
        return ("failed", "run") if any(h.get("state") == "failed" for h in answer["helpers"]) else ("unchecked", "none")
    if tool == "Nexus":
        result = answer.get("nexus") or {}
        if result.get("state") == "verified" and result.get("track"):
            return "passed", "Nexus verifier"
        if result.get("state") in ("stopped", "unavailable"):
            return "failed", "Nexus"
        return "unchecked", "none"
    made = answer.get({"Designs": "design", "Code helper": "code", "Capabilities": "caps", "Dive": "dive", "Chat": "chat"}.get(tool, "research"))
    if isinstance(made, dict) and "error" in made:
        return "failed", "run"
    return "unchecked", "none"


def did(answer: dict[str, Any]) -> str:
    """One line: what the plan picked, what decided it, how many steps ran."""

    plan = answer.get("plan") or {}
    tools = ", ".join(str(t) for t in (plan.get("tools") or [answer.get("tool", "?")]))
    by = str(plan.get("by", "") or "")
    why = str(plan.get("why", "") or "")
    steps = len(answer.get("steps") or [])
    line = f"planned {tools}"
    if by:
        line += f" by {by}"
    if why:
        line += f" ({why[:120]})"
    stopped = [str(h.get("title")) for h in answer.get("helpers") or [] if h.get("state") == "refused"]
    if stopped:
        line += "; " + ", ".join(stopped) + " stopped without your yes"
    return line + f"; {steps} step{'s' if steps != 1 else ''} ran"


def record(text: str, answer: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """Keep one answered ask on the Brain's timeline."""

    result, checker = outcome(answer)
    return _run("brain_record", {"part": PART, "session": session(now), "at": _at(now), "ask": text[:300],
                                 "did": did(answer), "outcome": result, "checked_by": checker})


def remembered_ask(text: str, ask: Any, now: float | None = None, **kwargs: Any) -> dict[str, Any]:
    """kosi_door.ask with the Brain around it: recall first, answer, keep it.
    The answer gains "recalled" (what the Brain brought back) and "kept"
    (what it kept). A Brain that cannot be read never stops the answer."""

    began = time.time()
    memory = recall(text, now)
    found = memory.get("episodes") or []
    line = (f"the Brain recalled {len(found)} past ask{'s' if len(found) != 1 else ''} like this"
            + (f" and {len(memory.get('working') or [])} earlier turn(s) today" if memory.get("working") else ""))
    if found:
        e = found[0]
        line += f"; nearest: '{str(e.get('ask', ''))[:60]}' ({str(e.get('outcome', ''))})"
    if "error" in memory:
        line = "the Brain could not be read (" + str(memory["error"])[:120] + ")"
    sensed = {"label": "brain_core.kos: " + line, "ms": int((time.time() - began) * 1000), "graph": "Brain"}
    emit = kwargs.get("emit")
    if callable(emit):
        emit({"step": sensed})
    if found and "error" not in memory:
        kwargs.setdefault("past", found)
    answer = ask(text, **kwargs)
    if not isinstance(answer, dict):
        return answer
    steps = answer.setdefault("steps", [])
    list.insert(steps, 0, sensed)
    answer["recalled"] = memory
    began = time.time()
    kept = record(text, answer, now)
    answer["kept"] = kept
    if "error" not in kept:
        steps.append({"label": "brain_core.kos: " + str(kept.get("said", "kept it")), "ms": int((time.time() - began) * 1000), "graph": "Brain"})
    else:
        steps.append({"label": "brain_core.kos could not keep this ask (" + str(kept["error"])[:120] + ")", "ms": 0, "graph": "Brain"})
    return answer


# ------------------------------------------------------------ the panel

def _read(path: Path) -> dict[str, Any]:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def lessons() -> list[dict[str, str]]:
    """What Kosi was taught with Remember: this kind of ask goes to that tool."""

    from .kosi_door import kosi_home

    notes = _read(kosi_home() / "memory" / "brain.json")
    return [{"topic": str(n.get("topic", "")), "tool": str(n.get("text", ""))}
            for n in notes.values() if isinstance(n, dict) and n.get("kind") == "lesson"]


def panel(now: float | None = None) -> dict[str, Any]:
    """The memory panel: what Kosi remembers, read from disk now."""

    from .brain_page import episode_of

    place = folder()
    every = [e for e in (episode_of(v) for v in _read(place / "timeline.json").values()) if e is not None]
    every.sort(key=lambda e: (e["at"], e["seq"]))
    talk = _read(place / "working.json").get("working:" + session(now)) or {}
    turns = [str(t) for t in (talk.get("turns") or [])] if isinstance(talk, dict) else []
    taught = lessons()
    counts = {o: sum(1 for e in every if e["outcome"] == o) for o in ("passed", "failed", "unchecked")}
    items: list[dict[str, str]] = []
    for e in reversed(every[-12:]):
        items.append({"title": e["ask"][:90] or "(no words)", "detail": f"{e['at']} · {e['part']} · {e['did'][:160]}",
                      "state": {"passed": "passed", "failed": "failed"}.get(e["outcome"], "")})
    for n in taught[:8]:
        items.append({"title": "Lesson: " + n["topic"][:80], "detail": "asks like this go to " + n["tool"], "state": "on"})
    told = (f"{len(every)} episodes kept ({counts['passed']} passed, {counts['failed']} failed, {counts['unchecked']} unchecked), "
            f"{len(turns)} turn(s) in today's talk, {len(taught)} lesson(s). Kept on this computer only, in {place}.")
    if not every and not taught:
        told = ("Nothing kept yet. Every ask you make here is kept on the Brain's timeline, with how it went, "
                f"and the next ask like it is planned with it in view. Kept on this computer only, in {place}.")
    return {"told": told, "items": items, "turns": turns, "counts": counts}
