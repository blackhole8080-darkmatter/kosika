"""Kosi talks: the plumbing for app_assets/kosi_chat.kos, where what counts
as talk and what Kosi may say are decided.

The last turns of the talk are kept in memory only, so Kosi can follow it:
closing Studio forgets them. The words you say go to a model on this laptop,
or to a free cloud one when you turned that on (kosi_voice.py).
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

CHAT_KOS = Path(__file__).parent / "app_assets" / "kosi_chat.kos"
TURNS = 6


class Talk:
    """One running Studio's talk with you. going: whether the last thing you
    said was talk, so that a short "why?" follows on from it."""

    def __init__(self) -> None:
        self.turns: list[dict[str, str]] = []
        self.going = False
        self._lock = threading.Lock()

    def _asked(self, text: str, helpers: list[str] | None = None) -> dict[str, Any]:
        with self._lock:
            return {"a": {"text": text, "going": self.going, "turns": list(self.turns), "helpers": ", ".join(helpers or []), "again": False}}

    def kind(self, text: str) -> dict[str, str]:
        """{"kind": "hello" | "thanks" | "bye" | "talk" | "maybe" | "", "why": ...}."""

        from .kosi_door import run_kos

        got = run_kos(CHAT_KOS, "kosi_chat_kind", self._asked(text))
        return {"kind": str(got.get("kind", "")), "why": str(got.get("why", ""))}

    def answer(self, text: str, why: str, steps: list[dict[str, Any]], think: Any = None,
               helpers: list[str] | None = None, tell: Any = None, by: str = "word rules") -> dict[str, Any]:
        from .kosi_door import _say_plan, _step, run_kos

        plan = {"tools": ["Chat"], "steps": ["1. Chat: talk with you"], "on": [True], "by": by, "why": why}
        _say_plan(tell, plan)
        began = time.time()
        asked = self._asked(text, helpers)
        said = (run_kos(CHAT_KOS, "kosi_chat", asked, models={"kosi_voice": think})
                if think is not None and self.kind(text)["kind"] in ("talk", "maybe", "") else run_kos(CHAT_KOS, "kosi_chat_plain", asked))
        if said.get("repeats"):  # asked once more, in the same time budget
            asked["a"]["again"] = True
            second = run_kos(CHAT_KOS, "kosi_chat", asked, models={"kosi_voice": think})
            if second.get("by"):
                said = second
        if "error" in said:
            steps.append(_step("kosi_chat.kos could not answer (" + str(said["error"])[:160] + ")", began, short="Talk"))
            return {"plan": plan, "tool": "Chat", "chat": {"error": str(said["error"])}, "steps": steps}
        spoke = str(said.get("by", ""))
        steps.append(_step({"words": "kosi_chat.kos answered at once, with no model", "": "kosi_chat.kos: no model answered"}.get(
            spoke, f"kosi_chat.kos: {getattr(think, 'spoke', '') or 'a free model'} spoke for Kosi"), began, short="Talk"))
        if spoke:
            with self._lock:
                self.turns = [*self.turns, {"you": text, "kosi": str(said["text"])}][-TURNS:]
        return {"plan": plan, "tool": "Chat", "chat": {"text": str(said["text"]), "by": spoke}, "steps": steps}
