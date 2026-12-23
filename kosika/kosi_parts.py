"""Studio's parts, as Kosi shows them.

Kosi is Studio's only window. The old pages (Coders, Agents, Models...) are
not opened any more; instead, when an ask is about one of them, Kosi reads
that part's data, the same data the page read, and shows it as a short list
in its own window. Every part comes back in one shape:

    {"view": "coders", "name": "Coders", "told": "one line",
     "items": [{"title": ..., "detail": ..., "state": ...}], "count": N}

state is one of "on", "off", "passed", "failed", "working" or "" so the
window can colour a row without knowing the part.
"""

from __future__ import annotations

from typing import Any, Callable

# The parts Kosi can open, as kosi_studio.kos names them (ks_parts).
PARTS: list[tuple[str, str]] = [
    ("home", "Studio home"),
    ("coders", "Coders"),
    ("agents", "Agents"),
    ("runs", "Runs"),
    ("brain", "Brain"),
    ("models", "Models and settings"),
    ("services", "Services"),
    ("software", "Software"),
    ("study", "Study"),
    ("ai", "Kosika AI"),
    ("tools", "Tools"),
    ("skills", "Skills"),
    ("memory", "Memory"),
    ("scores", "Scores"),
    ("briefing", "Briefing"),
]

MOST = 40  # rows a part shows

# What an empty part will hold, and the one thing that fills it.
EMPTY: dict[str, str] = {
    "home": "Today's work shows here once the swarm runs. Start coders from Coders, or ask Kosi something.",
    "coders": "Runs waiting for your Keep show here. Press Start coders, or let the daily coder run at 10:00.",
    "agents": "Your agents show here once kosika-agents is beside kosika (or KOSIKA_AGENTS_HOME points to it).",
    "runs": "Every run Studio records shows here, newest first. Ask Kosi something, or start coders.",
    "brain": "Kept answers and lessons show here. Ask Kosi anything: each ask is kept with how it went.",
    "models": "The free models show here with their health. Start Ollama and the model router (kosika start).",
    "services": "Background helpers Studio can start and pause show here once one is set up.",
    "software": "Shots from the 3D and anime player show here once one is made.",
    "study": "Your study plan shows here. Ask Kosi \"study\" with a topic to start one.",
    "ai": "Kosika AI's answers show here. It needs the model router running (kosika start).",
    "tools": "MCP tool servers you connect show here, each with what it may do.",
    "skills": "Places with agent skills show here once kosika-agents is found.",
    "memory": "What Kosi remembers shows here: ask anything and it is kept, with how it went.",
    "briefing": "Nothing needs you right now. Kosi reads this computer only: changes waiting for Keep, the morning plan, failed asks, scores.",
    "scores": "Scores show here once a scorecard has run. Start Ollama, then press Run a quick scorecard, or run python benchmarks/scorecard.py run MODEL.",
}

_TITLE_KEYS = ("title", "name", "agent", "request", "text", "id", "run")
_DETAIL_KEYS = ("about", "what", "where", "why", "detail", "line", "summary", "state", "result")


def _text(value: Any, most: int = 160) -> str:
    text = " ".join(str(value).split()) if value is not None else ""
    return text if len(text) <= most else text[: most - 1] + "…"


def _row(item: Any) -> dict[str, str]:
    """One row from anything: a dict's best title and detail, or its text."""

    if not isinstance(item, dict):
        return {"title": _text(item), "detail": "", "state": ""}
    title = next((item[k] for k in _TITLE_KEYS if item.get(k) not in (None, "")), "")
    detail = next((item[k] for k in _DETAIL_KEYS if item.get(k) not in (None, "") and item[k] != title), "")
    return {"title": _text(title or "(unnamed)"), "detail": _text(detail), "state": _state(item)}


def _state(item: dict[str, Any]) -> str:
    for key in ("result", "state", "ready", "on", "ok"):
        if key not in item:
            continue
        value = item[key]
        if value is True:
            return "on"
        if value is False:
            return "off"
        word = str(value).lower()
        if word in ("passed", "pass", "kept", "ok", "ready", "on", "running"):
            return "passed" if word in ("passed", "pass", "kept") else "on"
        if word in ("failed", "fail", "error", "refused"):
            return "failed"
        if word in ("", "working", "started"):
            return "working" if key == "result" else ""
        if word in ("off", "paused", "no key", "stopped"):
            return "off"
    return ""


def _rows(items: Any) -> list[dict[str, str]]:
    return [_row(i) for i in (items or [])][:MOST]


# ------------------------------------------------------------------ parts


def _home(app: Any) -> dict[str, Any]:
    home = app.home()
    look = home.get("look") or {}
    told = ". ".join(x for x in (look.get("greeting"), look.get("line")) if x)
    return {"told": told, "items": [{"title": c.get("title", ""), "detail": c.get("line", ""), "state": ""} for c in look.get("cards", [])]}


# An action is offered by name and parameters only. The window proposes it
# to Studio's approval gate (kosi_gate.py), which writes the question, and
# runs it once after your yes. The window never calls a route itself.


def _waiting_runs() -> set[str]:
    from . import coders

    try:
        return {run["run"] for run in coders.waiting()}
    except Exception:  # no work folder yet: nothing waits
        return set()


def _coders(app: Any) -> dict[str, Any]:
    """The coder swarm, with what Kosi can do for you here: Keep a change that
    passed (one at a time or all), or start the coders. Every action is a
    name and parameters for the approval gate (kosi_gate.py)."""

    view = app.coders()
    waits = _waiting_runs()
    items = []
    for run in view.get("runs", []):
        result = run.get("result") or ""
        item = {
            "title": f"{run.get('agent', '?')}: {_text(run.get('request', ''), 120)}",
            "detail": (result or "working") + (f", {run['why']}" if run.get("why") else "") + f" ({run.get('seconds', 0)} s)",
            "state": _state({"result": result}),
        }
        if run.get("run"):
            item["trace"] = run["run"]  # opens the run's trace, read only
        if run.get("run") in waits:
            item["action"] = {"label": "Keep", "action": "coders.keep", "params": {"run": run["run"]}}
        items.append(item)
    todo = (view.get("todo") or {}).get("items", [])
    for item in todo:
        items.append({"title": "To do: " + _text(item.get("text", ""), 120), "detail": str(item.get("state", "")), "state": ""})
    actions = []
    if len(waits) > 1:
        actions.append({"label": f"Keep all {len(waits)} that passed", "action": "coders.keep_all", "params": {"runs": sorted(waits)}})
    if view.get("can_start") and any(t.get("state") == "open" for t in todo):
        actions.append({"label": "Start coders", "action": "coders.start", "params": {"size": 4}})
    return {"told": view.get("told", ""), "items": items[:MOST], "actions": actions}


def _agents(app: Any) -> dict[str, Any]:
    view = app.overview()
    agents = view.get("agents", [])
    told = f"{len(agents)} agents in {view.get('root', 'this folder')}"
    told += "; they can run" if view.get("can_run") else "; view and test only (no model chosen)"
    return {"told": told, "items": [{"title": a.get("title") or a.get("id", ""), "detail": _text(a.get("about") or a.get("purpose") or a.get("path", "")), "state": ""} for a in agents][:MOST]}


def _runs(app: Any) -> dict[str, Any]:
    runs = app.kosi_runs()
    told = f"{len(runs)} recorded runs. Ask Kosi to 'dive into the last run' to replay one."
    return {"told": told, "items": [{"title": str(r.get("agent", "")), "detail": getattr(r.get("path"), "name", str(r.get("path", ""))), "state": ""} for r in runs[-MOST:]][::-1]}


def _brain(app: Any) -> dict[str, Any]:
    brain = app.brain_page()
    items = [
        {"title": "Answers kept", "detail": f"{brain.get('episodes', 0)} episodes: {brain.get('passed', 0)} passed, {brain.get('failed', 0)} failed, {brain.get('unchecked', 0)} unchecked", "state": ""},
        {"title": "Kindness", "detail": _text(brain.get("kind", "")), "state": ""},
    ]
    try:
        platform = app.platform_page()
        items.append({"title": "Kosika as it is", "detail": _text(platform.get("summary", "")), "state": ""})
    except Exception:  # the platform map is extra; the Brain still answers
        pass
    return {"told": _text(brain.get("summary", ""), 240), "items": items}


def _models(app: Any) -> dict[str, Any]:
    from .designs import models_status

    status = models_status()
    items = [{"title": m.get("name", m.get("id", "")), "detail": f"{m.get('where', '')} · {m.get('state', '')}", "state": "on" if m.get("ready") else "off"} for m in status.get("models", [])]
    told = ""
    try:
        told = app.models_page().get("summary", "")
    except Exception:
        pass
    return {"told": _text(told, 240), "items": items[:MOST]}


def _services(app: Any) -> dict[str, Any]:
    view = app.services()
    services = view.get("services", [])
    return {"told": f"{len(services)} services" + (f" from {view['file']}" if view.get("file") else ""), "items": _rows(services)}


def _software_shots(app: Any) -> dict[str, Any]:
    from .software_page import shots as list_shots

    shots = list_shots()
    rows = [{"title": s.get("title", s.get("name", "")), "detail": s.get("name", "") + (" (example)" if s.get("example") else ""), "state": ""} for s in shots.get("shots", [])]
    return {"told": f"{len(rows)} shots in {shots.get('folder', 'Kosika Software')}", "items": rows[:MOST]}


def _study(app: Any) -> dict[str, Any]:
    plan = app.morning()
    return {"told": _text(plan.get("summary", "") + " Ask Kosi 'study <topic>' to start.", 240), "items": [{"title": s.get("title", ""), "detail": s.get("detail", ""), "state": ""} for s in plan.get("steps", [])]}


def _ai(app: Any) -> dict[str, Any]:
    from . import ai_page

    view = ai_page.runs()
    runs = view.get("runs", [])
    told = f"{len(runs)} Kosika AI runs; model {view.get('model', '?')}" + ("" if view.get("router") else " (router not running)")
    return {"told": told, "items": _rows(runs)}


def _tools(app: Any) -> dict[str, Any]:
    servers = app.mcp_tools().get("servers", [])
    return {"told": f"{len(servers)} MCP tool servers connected", "items": _rows(servers)}


def _skills(app: Any) -> dict[str, Any]:
    places = app.skills().get("places", [])
    return {"told": f"{len(places)} places with agents and skills", "items": [{"title": p.get("title", p.get("id", "")), "detail": f"{len(p.get('agents', []))} agents, {len(p.get('skills', []))} skills: " + ", ".join(p.get("agents", [])[:6]), "state": ""} for p in places][:MOST]}


def _memory(app: Any) -> dict[str, Any]:
    from . import kosi_memory

    got = kosi_memory.panel()
    return {"told": got["told"], "items": got["items"]}


def _scores(app: Any) -> dict[str, Any]:
    from . import kosi_scores

    return kosi_scores.panel(app)


def _briefing(app: Any) -> dict[str, Any]:
    from . import kosi_watch

    got = kosi_watch.briefing()
    return {"told": got["told"], "items": got["items"], "need": got["need"], "nexus_recap": got.get("nexus_recap", "")}


READERS: dict[str, Callable[[Any], dict[str, Any]]] = {
    "home": _home,
    "coders": _coders,
    "agents": _agents,
    "runs": _runs,
    "brain": _brain,
    "models": _models,
    "services": _services,
    "software": _software_shots,
    "study": _study,
    "ai": _ai,
    "tools": _tools,
    "skills": _skills,
    "memory": _memory,
    "scores": _scores,
    "briefing": _briefing,
}


def part(app: Any, view: str) -> dict[str, Any]:
    """One part of Studio, read now, in Kosi's shape. Never raises: a part
    that cannot be read says why in told."""

    names = dict(PARTS)
    if view not in names:
        return {"view": view, "name": view, "told": "Kosi has no part called " + repr(view), "items": [], "count": 0, "error": "unknown part"}
    try:
        got = READERS[view](app)
    except Exception as exc:  # a part's own error, said plainly
        got = {"told": f"{names[view]} could not be read: {exc}", "items": [], "error": str(exc)}
    items = got.get("items", [])
    out = {"view": view, "name": names[view], "told": got.get("told", ""), "items": items, "count": len(items), "actions": got.get("actions", [])}
    if not items:
        out["empty"] = EMPTY.get(view, "")
    if "need" in got:  # the briefing: how many things need you
        out["need"] = got["need"]
        out["nexus_recap"] = got.get("nexus_recap", "")
    if "error" in got:
        out["error"] = got["error"]
    return out


def parts() -> list[dict[str, str]]:
    return [{"view": v, "name": n} for v, n in PARTS]


# ---------------------------------------------------------------- the sky

COSMOS_ASK = {"o": {"stars": 2400, "seed": 7}}  # the same ask as Kosi's window
_cosmos: dict[str, Any] | None = None


def cosmos() -> dict[str, Any]:
    """The universe behind Kosi, as app_assets/kosi_cosmos.kos works it out:
    kept on disk after the first time, like Kosi's body."""

    global _cosmos
    import hashlib
    import json
    from pathlib import Path

    from . import kosi_door

    if _cosmos is not None:
        return _cosmos
    program = Path(__file__).parent / "app_assets" / "kosi_cosmos.kos"
    digest = hashlib.sha256(program.read_bytes() + json.dumps(COSMOS_ASK).encode()).hexdigest()[:16]
    kept = kosi_door.kosi_home() / f"cosmos-{digest}.json"
    if kept.is_file():
        try:
            _cosmos = json.loads(kept.read_text(encoding="utf-8"))
            return _cosmos
        except (OSError, ValueError):
            pass
    made = kosi_door.run_kos(program, "kosi_cosmos", COSMOS_ASK, calls=kosi_door.BODY_CALLS)
    if "error" not in made:
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps(made), encoding="utf-8")
        _cosmos = made
    return made


# ------------------------------------------------------------ Nexus's engine

_nexus: dict[str, Any] | None = None


def nexus_engine() -> dict[str, Any]:
    """Nexus's body, as app_assets/nexus_engine.kos works it out: one ring for
    each part above. Kept on disk after the first time, like Kosi's body."""

    global _nexus
    import hashlib
    import json
    from pathlib import Path

    from . import kosi_door

    if _nexus is not None:
        return _nexus
    ask = {"o": {"rings": len(PARTS), "seed": 11}}  # the same ask as the window
    program = Path(__file__).parent / "app_assets" / "nexus_engine.kos"
    digest = hashlib.sha256(program.read_bytes() + json.dumps(ask).encode()).hexdigest()[:16]
    kept = kosi_door.kosi_home() / f"nexus-{digest}.json"
    if kept.is_file():
        try:
            _nexus = json.loads(kept.read_text(encoding="utf-8"))
            return _nexus
        except (OSError, ValueError):
            pass
    made = kosi_door.run_kos(program, "nexus_engine", ask, calls=kosi_door.BODY_CALLS)
    if "error" not in made:
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps(made), encoding="utf-8")
        _nexus = made
    return made
