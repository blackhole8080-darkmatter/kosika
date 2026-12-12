"""Kosi's scoreboard: is Kosika getting better at building AI software?

One panel in the Kosi window reads the results the benchmarks already
write, newest first, each beside the run before it on the same model:

  builder   benchmarks/scorecard.py, suite builder (kosika spec-eval, 40 specs)
  fresh     benchmarks/scorecard.py, suite fresh (tasks 21-30, never tuned on)
  kosi      benchmarks/scorecard.py, suite kosi (the companion, turn by turn)
  ai        kosika-agents benchmarks/ai (Kosika AI's 20 asks, overclaims counted)
  coder     kosika-agents benchmarks/coder (coder tasks, best of N)

Nothing here runs a model. A new scorecard runs only through Kosi's gate
(action scores.run): a card names the local model and how long it may take,
and the run starts on your yes, once. It uses Ollama on this computer only;
nothing is sent anywhere.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from .agents_home import KOSIKA_HOME, agents_home

SCORECARD = KOSIKA_HOME / "benchmarks" / "scorecard.py"
NEW_PROBLEMS = KOSIKA_HOME / "benchmarks" / "new_problems" / "results"
NEW_PROBLEMS_TITLE = "New-problem solve: one-shot vs revise vs retry"
SUITE_NAMES = {"builder": "Builder (spec-eval)", "fresh": "Builder, fresh tasks", "kosi": "Kosi companion",
               "ai": "Kosika AI asks", "coder": "Coder tasks"}


def _json(path: Path) -> dict[str, Any] | None:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) else None


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def scorecards(folder: Path | None = None) -> list[dict[str, Any]]:
    """One row per suite per scorecard run: suite, model, when, passed, of."""

    folder = folder or KOSIKA_HOME / "benchmarks" / "scorecard" / "results"
    rows = []
    for path in sorted(folder.glob("*.json")):
        card = _json(path)
        if not card:
            continue
        for suite, r in (card.get("suites") or {}).items():
            if not isinstance(r, dict) or not r.get("ran"):
                continue
            passed, of = _num(r.get("passed")), _num(r.get("tasks"))
            if passed is None or not of:
                continue
            rows.append({"suite": suite, "model": str(card.get("model", "?")), "when": str(card.get("when", path.stem))[:16].replace("T", " "),
                         "passed": int(passed), "of": int(of), "quick": bool(card.get("quick")),
                         "seconds": _num(r.get("seconds")), "label": path.stem})
    return rows


def ai_runs(folder: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(folder.glob("*.json")):
        run = _json(path)
        if not run or _num(run.get("score")) is None or not _num(run.get("of")):
            continue
        stamp = path.stem[:15]
        when = f"{stamp[:10]} {stamp[11:13]}:{stamp[13:15]}" if len(stamp) == 15 and stamp[10:11] == "-" else stamp
        rows.append({"suite": "ai", "model": str(run.get("model", "?")), "when": when, "passed": int(run["score"]),
                     "of": int(run["of"]), "quick": False, "seconds": _num(run.get("median_seconds")),
                     "overclaims": _num(run.get("overclaims")), "label": str(run.get("label") or path.stem)})
    return rows


def coder_runs(folder: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(folder.glob("*.json")):
        run = _json(path)
        summary = (run or {}).get("summary")
        if not isinstance(summary, dict):
            continue
        parts = [s for s in summary.values() if isinstance(s, dict)]
        passed = sum(int(_num(s.get("passed")) or 0) for s in parts)
        of = sum(int(_num(s.get("tasks")) or 0) for s in parts)
        if not of:
            continue
        stamp = path.stem[:15]
        when = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}" if stamp[8:9] == "-" else stamp
        rows.append({"suite": "coder", "model": str(run.get("model", "?")), "when": when, "passed": passed,
                     "of": of, "quick": False, "seconds": sum(_num(s.get("seconds")) or 0 for s in parts), "label": path.stem})
    return rows


def every_run(agents: Path | None = None, scorecard_folder: Path | None = None) -> list[dict[str, Any]]:
    home = agents if agents is not None else agents_home()
    return (scorecards(scorecard_folder) + ai_runs(home / "benchmarks" / "ai" / "results")
            + coder_runs(home / "benchmarks" / "coder" / "results"))


def board(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The newest run of each suite on each model, with the run before it
    (same suite, model, number of tasks, and quick or not) to compare against."""

    series: dict[tuple, list[dict[str, Any]]] = {}
    for r in rows:
        # only like with like: same suite, model, size of task set, quick or not
        series.setdefault((r["suite"], r["model"], r["quick"], r["of"]), []).append(r)
    out = []
    for key, runs in series.items():
        runs.sort(key=lambda r: r["when"])
        newest = runs[-1]
        before = runs[-2] if len(runs) > 1 else None
        out.append({**newest, "before": before, "runs": len(runs)})
    out.sort(key=lambda r: r["when"], reverse=True)
    return out


FRESH_DAYS = 1  # a run older than this is history, not how the models do now


def _fresh(r: dict[str, Any], today: str) -> bool:
    import datetime as dt

    try:
        then = dt.date.fromisoformat(str(r["when"])[:10])
        return (dt.date.fromisoformat(today) - then).days < FRESH_DAYS
    except ValueError:
        return False


def _row(r: dict[str, Any], today: str | None = None) -> dict[str, str]:
    import datetime as dt

    today = today or dt.date.today().isoformat()
    name = SUITE_NAMES.get(r["suite"], r["suite"])
    title = f"{name}: {r['passed']}/{r['of']}" + (" (quick)" if r["quick"] else "")
    bits = [r["model"], r["when"]] if _fresh(r, today) else ["HISTORICAL", r["model"], r["when"]]
    b = r.get("before")
    if b:
        now, then = r["passed"] / r["of"], b["passed"] / b["of"]
        word = "up from" if now > then else "down from" if now < then else "same as"
        bits.append(f"{word} {b['passed']}/{b['of']} on {b['when'][:10]}")
    else:
        bits.append("first run, nothing to compare yet")
    if r.get("overclaims"):
        bits.append(f"{int(r['overclaims'])} overclaim(s)")
    if r.get("seconds"):
        bits.append(f"{r['seconds']:.0f} s")
    state = "passed" if r["passed"] == r["of"] else ("failed" if b and r["passed"] < b["passed"] * r["of"] / b["of"] else "")
    return {"title": title, "detail": " · ".join(bits), "state": state}


def new_problem_item(folder: Path | None = None, today: str | None = None) -> dict[str, str]:
    """One Scores entry for the new-problem benchmark (benchmarks/new_problems):
    the newest finished run, or UNTESTED when none has run on this computer."""

    import datetime as dt

    today = today or dt.date.today().isoformat()
    place = NEW_PROBLEMS if folder is None else folder
    done = [r for r in (_json(p) for p in sorted(place.glob("*/result.json"))) if r and isinstance(r.get("total"), dict)] \
        if place.is_dir() else []
    if not done:
        return {"title": NEW_PROBLEMS_TITLE + ": UNTESTED",
                "detail": "not run on this computer yet; it runs offline on a local model after review", "state": ""}
    r = max(done, key=lambda r: str(r.get("ran_at", "")))
    t = r["total"]
    title = (f"{NEW_PROBLEMS_TITLE}: A {t['A']['passed']}/{t['A']['of']} · B {t['B']['passed']}/{t['B']['of']}"
             f" · C {t['C']['passed']}/{t['C']['of']}")
    when = str(r.get("ran_at", ""))
    bits = [] if _fresh({"when": when}, today) else ["HISTORICAL"]
    bits += [str(r.get("model", "")), when, f"model calls A {t['A']['calls']} / B {t['B']['calls']} / C {t['C']['calls']}",
             str(r.get("uncertainty", ""))]
    return {"title": title, "detail": " · ".join(b for b in bits if b), "state": ""}


def panel(app: Any = None, rows: list[dict[str, Any]] | None = None,
          models: list[str] | None = None, today: str | None = None) -> dict[str, Any]:
    import datetime as dt

    today = today or dt.date.today().isoformat()
    shown = board(every_run() if rows is None else rows)
    local = _models(app) if models is None else models
    actions = [{"label": "Run a quick scorecard", "action": "scores.run", "params": {"model": local[0], "quick": True}}] if local else []
    newprob = new_problem_item(today=today)
    if not shown:
        return {"told": "No scores yet." + ("" if local else " Ollama has no model running, so no scorecard can start."),
                "items": [newprob], "actions": actions}
    told = (f"{len(shown)} on record: each newest run beside the last like it (same model and tasks). "
            "Scored by the benchmarks' own checks.")
    if not any(_fresh(r, today) for r in shown):
        told += (" All of these are HISTORICAL. How the local models do today is UNTESTED"
                 " until a fresh scorecard runs on this computer.")
    return {"told": told, "items": [_row(r, today) for r in shown[:20]] + [newprob], "actions": actions}


def _models(app: Any) -> list[str]:
    try:
        from .quickstart import health

        return [m for m in health().get("local_models", []) if "embed" not in m.lower()]
    except Exception:  # Ollama not running: no run to offer
        return []


# ------------------------------------------------------- the gated run

_running: dict[str, Any] = {}
_lock = threading.Lock()


def start(model: str, quick: bool, launch: Callable[[list[str]], Any] | None = None) -> dict[str, Any]:
    """Start one scorecard run in the background. Called only by Kosi's gate
    (action scores.run), after your yes. One run at a time."""

    with _lock:
        proc = _running.get("proc")
        if proc is not None and getattr(proc, "poll", lambda: 0)() is None:
            raise RuntimeError("A scorecard is already running.")
        args = [sys.executable, str(SCORECARD), "run", model] + (["--quick"] if quick else [])
        if launch is None:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(args, cwd=str(KOSIKA_HOME), stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, creationflags=flags)
        else:
            proc = launch(args)
        _running["proc"] = proc
    return {"started": True, "model": model, "quick": quick,
            "said": f"Started a {'quick ' if quick else ''}scorecard on {model}. Results appear under Scores when it ends."}
