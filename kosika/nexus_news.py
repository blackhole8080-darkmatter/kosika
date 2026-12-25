"""Bring home what Nexus did in its rounds on GitHub.

The rounds (nexus_round.py) run on a GitHub machine, so this computer learns of
them by reading Nexus's journal on the branch nexus/work: one public file, one
GET, nothing sent. Each finished round is then reported to Kosi's job board
once (kosi_jobs.py, when this copy of Kosika has it), and "what have you
built?" in Nexus's own window is answered from the copy kept here.

The journal is data. Nothing in it is run, and its links are shown only when
they lead to GitHub.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from .nexus_round import BRANCH, FOUND, JOURNAL, LOG, NEEDS, permitted

REPO = "blackhole8080-darkmatter/kosika"
ADDRESS = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{JOURNAL}"
WORK = f"https://github.com/{REPO}/blob/{BRANCH}/{FOUND}"
JOB = "nexus-improves"
DOES = "Reads open libraries, writes small functions for Kosika, tests them in both engines and merges its own when every check passes."
#: Whole asks only, so "what have you built for the brain in my file" stays Nexus's.
ASKED = re.compile(r"^(hey |so |nexus )*(tell me |show me )?what (have|did) you (done|do|built|build|made|make|added|add|been doing|been up to|achieved|achieve)"
                   r"( for kosika| to kosika| by yourself| on your own)*( today| yesterday| lately| recently| so far| last night)?$")


def _kept() -> Path:
    from .kosi_door import kosi_home

    return kosi_home() / "nexus-journal.jsonl"


def _fetch() -> str:
    request = urllib.request.Request(ADDRESS, headers={"User-Agent": "kosika-nexus"})
    with urllib.request.urlopen(request, timeout=8) as answer:
        return answer.read(4_000_000).decode("utf-8", "replace")


def rounds(text: str) -> list[dict[str, Any]]:
    """The finished rounds in a journal; a line that is not one is skipped."""

    out = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
            dt.datetime.fromisoformat(row["at"])
            if all(isinstance(b["name"], str) and isinstance(b["examples"], int) for b in row["built"]) and isinstance(row["left"], list):
                out.append(row)
        except (ValueError, KeyError, TypeError):
            continue
    return out


def did(row: dict[str, Any]) -> str:
    """One round in one sentence."""

    names = [b["name"] for b in row["built"]]
    if row.get("trouble"):
        return f"Stopped early: {str(row['trouble'])[:200]}."
    tail = f" Threw {len(row['left'])} away." if row["left"] else ""
    if not names:
        return "Added nothing to Kosika." + tail
    return f"Built {len(names)} {'function' if len(names) == 1 else 'functions'} for Kosika: {', '.join(names)[:400]}.{tail}"


def bring(fetch: Callable[[], str] = _fetch) -> list[dict[str, Any]]:
    """Fetch the journal, keep a copy, and report each round once. Offline, the
    copy kept last time is used."""

    kept = _kept()
    try:
        text = fetch()
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(text, encoding="utf-8", newline="\n")
    except (urllib.error.URLError, OSError):
        text = kept.read_text(encoding="utf-8") if kept.is_file() else ""
    rows = rounds(text)
    try:
        from . import kosi_jobs  # type: ignore[attr-defined]
    except ImportError:
        return rows
    kosi_jobs.offer(JOB, who="Nexus", does=DOES, may=list(NEEDS), every="day")
    for row in rows:
        right = sum(b["examples"] for b in row["built"])
        kosi_jobs.report(JOB, key=f"round-{row['at']}", when=row["at"], did=did(row), state="stuck" if row.get("trouble") else "done",
                         proof=f"{right} of {right} published examples right in both engines" if row["built"] else "", link=WORK if row["built"] else "")
    return rows


def at_start() -> None:
    """Called when Studio starts: only once its owner merged the permission,
    so a copy of Kosika that never had rounds asks GitHub for nothing."""

    if permitted():
        bring()


def answer(text: str, fetch: Callable[[], str] = _fetch) -> str | None:
    """Nexus's own answer to "what have you built?", or None."""

    low = " ".join(re.sub(r"[?.!,]", " ", text.lower()).split())
    if not ASKED.fullmatch(low):
        return None
    rows = bring(fetch)
    if not rows:
        return f"Nothing by myself yet. My rounds on GitHub start once you merge their permission; then \"{LOG}\" there tells you about each one."
    lines = [f"{dt.datetime.fromisoformat(r['at']).astimezone():%d %b, %H:%M}: {did(r)}" for r in rows[-5:][::-1]]
    built = sum(len(r["built"]) for r in rows)
    return (f"{built} {'function' if built == 1 else 'functions'} in {len(rows)} {'round' if len(rows) == 1 else 'rounds'}. "
            f"Each one is merged once all of Kosika's checks pass: {WORK}\n" + "\n".join(lines))
