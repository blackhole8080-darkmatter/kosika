"""Kosi hands a job to the helper agent made for it, and brings back what the
helper said.

Which helper, and what it is told, is decided in Kosika
(app_assets/kosi_helpers.kos), with no model. Here is only the plumbing:

* a helper runs exactly as if you had opened it in Studio: its own tools, the
  folders and sites you granted, its own model calls. Being handed a job
  grants it nothing;
* when a helper reaches something that needs your yes (writing a file,
  starting a program), it stops. Kosi shows its question as a card from the
  approval gate (kosi_gate.py, action `helper.step`), bound to that one step
  of that one run, and used once. Without a window that can show cards, the
  answer is no;
* up to three jobs run one after another. When one is refused or fails, the
  ones after it are not started, and the answer says so.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable

HELPERS_KOS = Path(__file__).parent / "app_assets" / "kosi_helpers.kos"
#: Comparing an ask with every lesson takes more calls than a small program.
CALLS = 1_000_000
POLL_SECONDS = 0.1
#: A helper on a small local model can take minutes; its own budget is the
#: real limit. This only stops Kosi from waiting for ever.
WAIT_SECONDS = 1800


def found(agents: Path) -> list[str]:
    """The helper folders that are really on this computer."""

    try:
        return sorted(p.name for p in agents.iterdir() if (p / "main.kos").is_file())
    except OSError:
        return []


def choose(text: str, here: Any, taught: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """{"jobs": [...], "unsure": bool, "why": text}, or {"error": ...}."""

    from .kosi_door import run_kos

    return run_kos(HELPERS_KOS, "kosi_helpers", {"a": {
        "text": text, "here": sorted(here), "taught": taught or []}}, calls=CALLS)


def jobs(text: str, here: Any, taught: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    return list(choose(text, here, taught).get("jobs") or [])
