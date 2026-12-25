"""The agents' room: how agents leave each other messages on this computer.

app_assets/agent_room.kos decides everything about a message: who may speak,
what is let in, what counts as answered and how it is shown. This file gives
it the time, lets one writer in at a time (Studio, a coder and a nightly loop
are separate programs), and carries words to a model when agents talk
something over.

Nothing here uses the internet. A talk goes to Ollama on this computer and
nowhere else, also when Kosi's own chat was allowed to use the cloud.

Nothing said here is an approval. Actions are approved at Kosi's gate
(kosi_gate.py), which never reads this room.
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterator

ROOM_KOS = Path(__file__).parent / "app_assets" / "agent_room.kos"
PAGE = Path(__file__).parent / "app_assets" / "agent_room.html"
CALLS = 1_000_000
LOCK_SECONDS = 10.0
#: The most turns one talk takes, whatever was asked for.
MOST_TURNS = 8
TALK_SECONDS = 60.0
REPLY_TOKENS = 140

_here = threading.Lock()
_talking = threading.Lock()  # one talk at a time: a laptop runs one model well


def folder() -> Path:
    from .kosi_door import kosi_home

    return kosi_home() / "room"


@contextlib.contextmanager
def _alone() -> Iterator[None]:
    """One writer at a time over every Kosika program on this computer. The
    lock belongs to the open file, so a program that crashes lets go of it."""

    place = folder()
    place.mkdir(parents=True, exist_ok=True)
    ends = time.monotonic() + LOCK_SECONDS
    with _here, open(place / "room.lock", "a+b") as held:
        while True:
            try:
                _take(held)
                break
            except OSError:
                if time.monotonic() > ends:
                    raise TimeoutError("another program is writing in the room") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            _give(held)


if sys.platform == "win32":
    import msvcrt

    def _take(held: Any) -> None:
        held.seek(0)
        msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)

    def _give(held: Any) -> None:
        held.seek(0)
        msvcrt.locking(held.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _take(held: Any) -> None:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _give(held: Any) -> None:
        fcntl.flock(held.fileno(), fcntl.LOCK_UN)


def _run(workflow: str, given: dict[str, Any]) -> dict[str, Any]:
    from .kosi_door import run_kos

    try:
        with _alone():
            return run_kos(ROOM_KOS, workflow, given, memory=folder(), calls=CALLS)
    except OSError as exc:  # TimeoutError is one too
        return {"error": str(exc)}


def _post(who: str, text: str, to: str, about: str, kind: str, proof: str, re_: int, by: str) -> dict[str, Any]:
    got = _run("room_post", {"p": {"at": time.strftime("%Y-%m-%d %H:%M"), "who": str(who), "to": str(to), "about": str(about),
                                   "kind": str(kind), "text": str(text), "proof": str(proof), "re": int(re_), "by": by}})
    if got.get("ok"):
        return {"ok": True, "n": int(got["n"])}
    return {"ok": False, "why": str(got.get("why") or got.get("error") or "the room could not be written")}


def say(who: str, text: str, to: str = "", about: str = "", kind: str = "says", proof: str = "", re: int = 0) -> dict[str, Any]:
    """An agent's message: {"ok": True, "n": number} or {"ok": False, "why"}.
    Never raises, so the room can never stop the work it is told about."""

    try:
        return _post(who, text, to, about, kind, proof, re, "code")
    except Exception as exc:
        return {"ok": False, "why": str(exc)}


def say_as_you(text: str, to: str = "", re: int = 0) -> dict[str, Any]:
    """Your own message. Only Studio's page calls this, with Studio's key."""

    return _post("you", text, to, "", "answers" if re else "says", "", re, "you")


def inbox(who: str, mark: bool = True) -> dict[str, Any]:
    """What others said to this agent since it last looked ("new"), and the
    questions it has not answered ("waiting"). mark=False only peeks."""

    got = _run("room_inbox", {"a": {"who": who, "mark": mark}})
    if "error" in got:
        return {"new": [], "waiting": [], "error": got["error"]}
    return {"new": got["fresh"], "waiting": got["waiting"]}


def _look(workflow: str, day: str) -> dict[str, Any]:
    shown = day if re.fullmatch(r"\d{4}-\d\d-\d\d", day or "") else ""
    return _run(workflow, {"a": {"day": shown, "today": time.strftime("%Y-%m-%d")}})


def plain(day: str = "") -> dict[str, Any]:
    """One day as lines: {"told", "lines"}."""

    return _look("room_plain", day)


_kept: dict[str, Any] = {}


def view(day: str = "") -> dict[str, Any]:
    """One day as the page shows it; drawn again only when the room changed."""

    stamp = []
    for name in ("days.json", "desk.json"):
        try:
            seen = (folder() / name).stat()
            stamp.append((seen.st_mtime_ns, seen.st_size))
        except OSError:
            stamp.append((0, 0))
    key = (str(folder()), day, time.strftime("%Y-%m-%d"), *stamp)
    kept = _kept.get("view")
    if kept is None or kept[0] != key:
        made = _look("room_view", day)
        if "error" in made:
            return made
        kept = _kept["view"] = (key, made)
    return {**kept[1], "stamp": str(hash(key)), "talking": _talking.locked()}


def page() -> bytes:
    return PAGE.read_bytes()


# ------------------------------------------------------------- talking it over


def local_model() -> Any:
    """The model on this computer that speaks for the agents, or None. Never
    the cloud and never the model router, which may pass words on."""

    from . import kosi_voice
    from .model import OpenAICompatibleProvider

    name = kosi_voice.local_model(kosi_voice._installed())
    if not name:
        return None
    return OpenAICompatibleProvider(kosi_voice.OLLAMA, name, timeout=TALK_SECONDS, protocol="ollama",
                                    transport=kosi_voice._once(), think=False if name.startswith("qwen3") else None)


def _speak(who: str, to: str, about: str, said: list[dict[str, Any]], model: Any) -> dict[str, Any]:
    """One checked reply, tried twice: {"ok", "text", "why"}."""

    from .kosi_chat import plain_words
    from .kosi_door import run_kos
    from .model import ChatMessage, ModelProviderError, ModelRequest

    checked: dict[str, Any] = {"ok": False, "why": ""}
    for warmer in (0.6, 0.9):
        made = run_kos(ROOM_KOS, "room_talk_lines", {"t": {"who": who, "to": to, "about": about, "said": said, "again": str(checked["why"])}},
                       memory=folder())
        if "error" in made:
            return {"ok": False, "why": made["error"]}
        try:
            got = model.complete(ModelRequest(messages=tuple(ChatMessage(role=line["role"], content=line["text"]) for line in made["lines"]),
                                              temperature=warmer, top_p=0.8, max_output_tokens=REPLY_TOKENS))
        except (ModelProviderError, OSError) as exc:
            return {"ok": False, "why": f"the model on this computer did not answer ({str(exc)[:120]})"}
        checked = run_kos(ROOM_KOS, "room_talk_check", {"r": {"who": who, "text": plain_words(str(got.content or "")), "said": said}}, memory=folder())
        if "error" in checked:
            return {"ok": False, "why": checked["error"]}
        if checked["ok"]:
            break
    return checked


NO_MODEL = "No model runs on this computer, so the agents cannot talk freely. Start Ollama and try again. Messages from their work still arrive."


def _known() -> list[dict[str, Any]]:
    """Work reported lately with proof, so a talk has something true in it."""

    return list(_run("room_facts", {"a": {"who": "", "mark": False}}).get("did", []))


def talk(first: str, second: str, about: str, turns: int = 4, model: Any = None) -> dict[str, Any]:
    """Two agents talk one subject over, a checked message at a time, on this
    computer's model: {"ok", "said": how many, "why": why it ended early}."""

    about = " ".join(about.split())[:60]
    if not about:
        return {"ok": False, "said": 0, "why": "say what they should talk about"}
    if not _talking.acquire(blocking=False):
        return {"ok": False, "said": 0, "why": "a talk is going on already"}
    try:
        model = model or local_model()
        if model is None:
            return {"ok": False, "said": 0, "why": NO_MODEL}
        known = _known()
        said: list[dict[str, Any]] = []
        for turn in range(max(1, min(int(turns), MOST_TURNS))):
            who, to = (first, second) if turn % 2 == 0 else (second, first)
            reply = _speak(who, to, about, known + said, model)
            if not reply.get("ok"):
                return {"ok": bool(said), "said": len(said), "why": f"{who} stopped: {reply.get('why')}"}
            before = said[-1]["n"] if said else 0
            put = _post(who, reply["text"], to, about, "says", "", before, "a model")
            if not put["ok"]:
                return {"ok": bool(said), "said": len(said), "why": put["why"]}
            said.append({"n": put["n"], "at": "", "who": who, "to": to, "about": about, "kind": "says", "text": reply["text"],
                         "proof": "", "re": before, "quote": "", "by": "a model"})
        return {"ok": True, "said": len(said), "why": ""}
    finally:
        _talking.release()


def reply_to_you(n: int, text: str, to: str = "", model: Any = None) -> dict[str, Any]:
    """The agent you wrote to answers you, on this computer's model. Kosi
    answers when you wrote to everyone."""

    who = to if to.strip().lower() not in ("", "everyone", "all") else "Kosi"
    with _talking:
        model = model or local_model()
        if model is None:
            return {"ok": False, "why": NO_MODEL}
        yours = {"n": n, "at": "", "who": "you", "to": who, "about": "", "kind": "says", "text": text, "proof": "", "re": 0, "quote": "", "by": "you"}
        reply = _speak(who, "you", "", [*_known(), yours], model)
        return _post(who, reply["text"], "you", "", "says", "", n, "a model") if reply.get("ok") else {"ok": False, "why": str(reply.get("why"))}
