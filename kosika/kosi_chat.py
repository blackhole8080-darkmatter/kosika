"""Kosi talks: the plumbing for app_assets/kosi_chat.kos, where what counts
as talk and what Kosi may say are decided.

A model is given the talk as a real conversation: a short note on who Kosi is,
each turn as its own message, then what you said now. kosi_chat.kos writes
those messages and checks the reply; this file carries them.

The last turns of the talk are kept in memory only, so Kosi can follow it:
closing Studio forgets them. The words you say go to a model on this laptop,
or to a free cloud one when you turned that on (kosi_voice.py).
"""

from __future__ import annotations

import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

CHAT_KOS = Path(__file__).parent / "app_assets" / "kosi_chat.kos"
TURNS = 6
#: Room for a few sentences. A small model left to run on starts to ramble.
REPLY_TOKENS = 220


def plain_words(reply: str) -> str:
    """A reply without what the window cannot show: the thinking some models
    say aloud, and emoji, which its font does not have."""

    reply = re.sub(r"<think>.*?(</think>|$)", "", reply, flags=re.DOTALL)
    kept = "".join(c for c in reply if not (
        ord(c) in (0x200D, 0xFE0F) or 0x1F3FB <= ord(c) <= 0x1F3FF or (ord(c) > 0x2000 and unicodedata.category(c) == "So")))
    return re.sub(r" {2,}", " ", kept).strip()


def converse(think: Any, lines: list[dict[str, str]], warmer: bool = False) -> str:
    """One reply from the model, "" when it gave none in time."""

    from .model import ChatMessage, ModelProviderError, ModelRequest

    request = ModelRequest(messages=tuple(ChatMessage(role=line["role"], content=line["text"]) for line in lines),
                           temperature=0.9 if warmer else 0.7, top_p=0.8, max_output_tokens=REPLY_TOKENS)
    try:
        return plain_words(str(think.complete(request).content or ""))
    except (ModelProviderError, OSError):
        return ""


class Talk:
    """One running Studio's talk with you. going: whether the last thing you
    said was talk, so that a short "why?" follows on from it."""

    def __init__(self) -> None:
        self.turns: list[dict[str, str]] = []
        self.going = False
        self.unsettled = ""  # the ask Kosi just asked you about: whose is it?
        self._lock = threading.Lock()

    def _asked(self, text: str, helpers: list[str] | None = None) -> dict[str, Any]:
        with self._lock:
            return {"a": {"text": text, "going": self.going, "turns": list(self.turns), "helpers": ", ".join(helpers or []), "again": False}}

    def kind(self, text: str) -> dict[str, str]:
        """{"kind": "hello" | "thanks" | "bye" | "talk" | "maybe" | "", "why": ...}."""

        from .kosi_door import run_kos

        got = run_kos(CHAT_KOS, "kosi_chat_kind", self._asked(text))
        return {"kind": str(got.get("kind", "")), "why": str(got.get("why", ""))}

    @staticmethod
    def _speak(asked: dict[str, Any], think: Any) -> dict[str, Any]:
        from .kosi_door import run_kos

        made = run_kos(CHAT_KOS, "kosi_chat_lines", asked)
        if "error" in made:
            return made
        reply = converse(think, made["lines"], warmer=bool(asked["a"]["again"]))
        return run_kos(CHAT_KOS, "kosi_chat_said", {**asked, "said": {"text": reply}})

    def answer(self, text: str, why: str, steps: list[dict[str, Any]], think: Any = None,
               helpers: list[str] | None = None, tell: Any = None, by: str = "word rules") -> dict[str, Any]:
        from .kosi_door import _say_plan, _step, run_kos

        plan = {"tools": ["Chat"], "steps": ["1. Chat: talk with you"], "on": [True], "by": by, "why": why}
        _say_plan(tell, plan)
        began = time.time()
        asked = self._asked(text, helpers)
        if think is None or self.kind(text)["kind"] not in ("talk", "maybe", ""):
            said = run_kos(CHAT_KOS, "kosi_chat_plain", asked)
        else:
            said = self._speak(asked, think)
            if said.get("repeats"):  # asked once more, in the same time budget
                asked["a"]["again"] = True
                second = self._speak(asked, think)
                if second.get("by"):
                    said = second
        if "error" in said:
            steps.append(_step("kosi_chat.kos could not answer (" + str(said["error"])[:160] + ")", began, short="Talk"))
            return {"plan": plan, "tool": "Chat", "chat": {"error": str(said["error"])}, "steps": steps}
        spoke = str(said.get("by", ""))
        steps.append(_step({"words": "kosi_chat.kos answered at once, with no model", "": "kosi_chat.kos: no model answered"}.get(
            spoke, f"kosi_chat.kos: {getattr(think, 'spoke', '') or 'a model'} spoke for Kosi"), began, short="Talk"))
        if spoke and not said.get("repeats"):  # a repeat kept in the talk breeds more of them
            with self._lock:
                self.turns = [*self.turns, {"you": text, "kosi": str(said["text"])}][-TURNS:]
        return {"plan": plan, "tool": "Chat", "chat": {"text": str(said["text"]), "by": spoke}, "steps": steps}
