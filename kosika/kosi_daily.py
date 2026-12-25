"""The standing jobs Studio itself runs for Kosi, once a day while it is open.

Today there is one: Viveka (kosika-agents, agents/news) reads the public news
feeds you follow. Studio offers the job on Kosi's board (kosi_jobs.py) with
the exact sites it would read. It runs only after your one yes, on those
sites and no others, and its result goes into the day's summary. Another
site means other terms, so the old yes no longer counts.

Your own list of sources and interests is `jobs/daily-news.json` in Kosi's
folder (~/.kosika/kosi). Without it, the example beside the agent is used.
The program gets no folder, no shell, no model and no key from here.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import kosi_jobs

NEWS = "daily-news"
WAIT_SECONDS = 300
EVERY_SECONDS = 1800
#: How often a day without any readable source is tried before it is told.
TRIES = 3

_running = threading.Lock()
_misses: dict[str, int] = {}
_started = threading.Event()


def news_program() -> Path:
    from .agents_home import agent_program

    return agent_program("news")


def news_ask() -> dict[str, Any]:
    """What to read: your own list, else the example beside the agent."""

    mine = kosi_jobs.folder() / f"{NEWS}.json"
    path = mine if mine.is_file() else news_program().with_name("ask.example.json")
    got = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(got, dict) or not isinstance(got.get("ask"), dict):
        raise ValueError(f"{path.name} does not hold an ask")
    return got


def sites(ask: dict[str, Any]) -> list[str]:
    """The sites the sources stand on: the only ones the run may read."""

    found = set()
    for source in ask["ask"].get("sources") or []:
        url = urlsplit(str(source.get("url", "")) if isinstance(source, dict) else "")
        host = url.hostname or ""
        if url.scheme != "https" or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
            raise ValueError("every source needs an https address")
        found.add(host)
    if not found:
        raise ValueError("no source is listed")
    return sorted(found)


def offer_news() -> tuple[dict[str, Any], list[str]] | None:
    """Puts the news job on the board, or None when it cannot run here."""

    if not news_program().is_file():
        return None
    try:
        ask = news_ask()
        where = sites(ask)
    except (OSError, ValueError):
        return None
    does = "Reads the public news feeds you follow and tells you what is new. It reads only: " + ", ".join(where) + "."
    got = kosi_jobs.offer(NEWS, who="Viveka", does=does, may=["read_web", "send_summary"], every="day")
    return (ask, where) if got["ok"] else None


def _run(ask: dict[str, Any], where: list[str]) -> dict[str, Any]:
    """One run of Viveka in a process of its own."""

    program = news_program()
    keep = kosi_jobs.folder() / NEWS
    keep.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        given = Path(scratch) / "ask.json"
        given.write_text(json.dumps(ask), encoding="utf-8")
        command = [sys.executable, "-m", "kosika.cli", "run", str(program), "--json", "--input", str(given), "--memory", str(keep / "memory"),
                   "--trace", str(Path(scratch) / "trace.jsonl")]
        for site in where:
            command += ["--allow-site", site]
        done = subprocess.run(  # noqa: S603 - Kosika itself, with a fixed command
            command, cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=WAIT_SECONDS, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip().splitlines()
        raise ValueError(said[-1][:200] if said else "it stopped without a word")
    got = json.loads(done.stdout)
    news = got.get("news", got) if isinstance(got, dict) else None
    if not isinstance(news, dict) or not isinstance(news.get("short"), str) or news.get("state") not in kosi_jobs.STATES:
        raise ValueError("its answer was not a day of news")
    return news


def round_of_news(today: dt.date | None = None) -> str:
    """One look at the news job. Says what came of it, for tests and logs:
    absent, not allowed, already, stuck, or told."""

    day = (today or dt.date.today()).isoformat()
    ready = offer_news()
    if ready is None:
        return "absent"
    if not (kosi_jobs.allowed(NEWS, "read_web")["ok"] and kosi_jobs.allowed(NEWS, "send_summary")["ok"]):
        return "not allowed"
    if kosi_jobs.reported(NEWS, day):
        return "already"
    ask, where = ready
    try:
        news = _run(ask, where)
        state, did, full = news["state"], news["short"], str(news.get("text", ""))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        state, did, full = "stuck", f"The news could not be read: {str(exc)[:200]}", ""
    if state == "stuck":
        _misses[day] = _misses.get(day, 0) + 1
        if _misses[day] < TRIES:
            return "stuck"
    if full:
        (kosi_jobs.folder() / NEWS).mkdir(parents=True, exist_ok=True)
        (kosi_jobs.folder() / NEWS / "latest.txt").write_text(f"{day}\n\n{full}\n", encoding="utf-8")
    got = kosi_jobs.report(NEWS, key=day, did=did, state=state, proof="" if state == "stuck" else "every link is in jobs/daily-news/latest.txt")
    return "told" if got["ok"] else "stuck"


def start() -> bool:
    """Looks every half hour while Studio is open. False if it already does."""

    if _started.is_set():
        return False
    _started.set()

    def look() -> None:
        while True:
            try:
                with _running:
                    round_of_news()
            except Exception:  # noqa: BLE001 - a bad day of news never stops Studio
                pass
            threading.Event().wait(EVERY_SECONDS)

    threading.Thread(target=look, daemon=True, name="kosi-daily").start()
    return True
