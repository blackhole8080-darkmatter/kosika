"""Kosi's briefing: a read-only watcher that sums up what needs you.

It only READS, and only on this computer: the coder runs waiting for your
Keep, whether today's morning plan was approved, the asks that failed today
in Kosi's memory, and whether the scores are only historical. It never
writes, never starts anything and never leaves this computer (the only
socket it may touch is Ollama's on 127.0.0.1, to name a local model), so
GitHub pull requests and other threads are not read (it says so).

Some items carry a suggestion: an allowlisted gate action with its exact
parameters. A suggestion is only a suggestion. Pressing it asks Studio's
approval gate for a card (kosi_gate.py), and the action runs only on your
yes to that card, once. Nothing here calls the gate.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Callable

NOT_READ = "Pull requests and other threads are not read here: that needs the network, and Kosi's briefing stays on this computer."


def _waiting() -> list[str]:
    from . import coders

    try:
        return sorted(run["run"] for run in coders.waiting())
    except Exception:  # no work folder yet
        return []


def _morning_approved(day: dt.date) -> bool | None:
    from . import morning

    try:
        return morning.approved(day) is not None
    except Exception:
        return None


def _failed_today(day: dt.date) -> list[dict[str, str]]:
    from . import kosi_memory

    try:
        items = kosi_memory.panel()["items"]
    except Exception:
        return []
    return [i for i in items if i.get("state") == "failed" and i.get("detail", "").startswith(day.isoformat())]


def _scores() -> tuple[bool, list[str]]:
    """(any fresh score today, installed local models)."""

    from . import kosi_scores

    try:
        rows = kosi_scores.board(kosi_scores.every_run())
        today = dt.date.today().isoformat()
        fresh = any(kosi_scores._fresh(r, today) for r in rows)
    except Exception:
        fresh = False
    return fresh, kosi_scores._models(None)


def _jobs() -> list[dict[str, Any]]:
    """The standing jobs that wait for your yes (kosi_jobs.py)."""

    from . import kosi_jobs

    try:
        return kosi_jobs.asking()
    except Exception:
        return []


def briefing(now: dt.datetime | None = None, *,
             waiting: Callable[[], list[str]] = _waiting,
             morning_approved: Callable[[dt.date], bool | None] = _morning_approved,
             failed_today: Callable[[dt.date], list[dict[str, str]]] = _failed_today,
             scores: Callable[[], tuple[bool, list[str]]] = _scores,
             jobs: Callable[[], list[dict[str, Any]]] = _jobs) -> dict[str, Any]:
    """What needs you, read now. Each source is a reader, so tests can pass
    stand-ins; a source that cannot be read is said, never guessed."""

    day = (now or dt.datetime.now()).date()
    items: list[dict[str, Any]] = []

    runs = waiting()
    if runs:
        item: dict[str, Any] = {"title": f"{len(runs)} change(s) passed and wait for your Keep",
                                "detail": ", ".join(runs[:6]) + (" …" if len(runs) > 6 else ""), "state": "passed", "needs": True}
        if len(runs) == 1:
            item["action"] = {"label": "Keep it", "action": "coders.keep", "params": {"run": runs[0]}}
        else:
            item["action"] = {"label": f"Keep all {len(runs)}", "action": "coders.keep_all", "params": {"runs": runs}}
        items.append(item)

    approved = morning_approved(day)
    if approved is False:
        items.append({"title": "Today's morning plan is not approved yet",
                      "detail": "Open Studio home to read it; approving it starts nothing by itself.", "state": "", "needs": True})
    elif approved is None:
        items.append({"title": "Today's morning plan could not be read", "detail": "", "state": ""})

    for job in jobs():
        items.append({"title": f"{job['who']} asks for your one yes to a job", "detail": job["does"], "state": "", "needs": True, **({"action": job["action"]} if job.get("action") else {})})

    failed = failed_today(day)
    if failed:
        items.append({"title": f"{len(failed)} ask(s) failed today",
                      "detail": "; ".join(f.get("title", "")[:60] for f in failed[:3]) + ". Open Memory to see how.",
                      "state": "failed", "needs": True})

    fresh, models = scores()
    if not fresh:
        item = {"title": "Scores are historical",
                "detail": "No benchmark ran today, so how the local models do now is untested.", "state": ""}
        if models:
            item["action"] = {"label": "Run a quick scorecard", "action": "scores.run",
                              "params": {"model": models[0], "quick": True}}
        else:
            item["detail"] += " Start Ollama to be offered a quick run."
        items.append(item)

    from .nexus_activity import recap

    nexus = recap(now)
    if nexus['status'] == 'ready':
        items.append({'title':nexus['headline'], 'detail':nexus['detail'] + ' ' + nexus['suggestion'], 'state':''})
    need = sum(1 for i in items if i.pop("needs", False))  # scores are a suggestion, not a need
    told = (f"{need} thing(s) need you." if need else "Nothing needs you right now.") + " Read just now, on this computer only. " \
        + "A suggestion only asks: each one becomes a card, and runs once on your yes. " + NOT_READ
    return {"told": told, "items": items, "need": need, "nexus_recap": nexus["headline"] if nexus["status"] == "ready" else "", "at": (now or dt.datetime.now()).isoformat(timespec="seconds")}
