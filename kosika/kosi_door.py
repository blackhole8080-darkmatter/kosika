"""Kosi inside Kosika Studio: the front door's answers, run in process.

Studio's home is Kosi (examples/front_door/kosi_kosika.html). When you ask,
this module runs the same Kosika programs the stand-alone front door runs
(examples/front_door/*.kos), but inside Studio, as app_assets/home.kos is
run: no command line, no second server.

* front_plan (front_door.kos) asks the Brain, splits the ask and names the
  tools; Designs, Code helper and the capability list then run in process.
* kosi_studio.kos (app_assets) decides when an ask is about a part of
  Studio ("show what waits for Keep") and how the live capability list,
  built from what exists on this computer, is said.
* Research is the one step run as its own process: research_mode lives in
  kosika-agents and needs the allowed web sites, which the command line
  grants (--allow-site). Without kosika-agents it is marked not connected.

Kosi's body (162 cells, 7 shapes, the forms) is computed once by
kosi_orb.kos and kept in ~/.kosika/kosi, so later starts are instant.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .agents_home import KOSIKA_HOME, agents_home
from .kosi_nexus import relay as nexus_relay

FRONT = KOSIKA_HOME / "examples" / "front_door"
PAGE = FRONT / "kosi_kosika.html"
WASM_EXEC = FRONT / "wasm_exec.js"
WASM = KOSIKA_HOME / "kosika.wasm"
#: The installed app keeps a copy beside its native engine (app/../engine).
WASM_INSTALLED = KOSIKA_HOME.parent / "engine" / "kosika.wasm"
STUDIO_KOS = Path(__file__).parent / "app_assets" / "kosi_studio.kos"
RESEARCH_SITES = ("www.bing.com", "en.wikipedia.org", "export.arxiv.org", "news.google.com")
#: Kosi's body computes every cell of seven shapes in one run.
BODY_CALLS = 1_000_000


def kosi_home() -> Path:
    return Path(os.environ.get("KOSIKA_KOSI_HOME") or (Path.home() / ".kosika" / "kosi"))


_programs: dict[Path, Any] = {}
_lock = threading.Lock()


def _program(path: Path) -> Any:
    from .modules import load_program

    with _lock:
        if path not in _programs:
            _programs[path] = load_program(path)
        return _programs[path]


def run_kos(path: Path, workflow: str, inputs: dict[str, Any], *, memory: Path | None = None,
            calls: int | None = None, models: dict[str, Any] | None = None) -> dict[str, Any]:
    """One workflow of one Kosika program, in this process. A refusal or a
    failure comes back as {"error": ...}, as the front door page expects."""

    from .execution import ExecutionLimits
    from .memory import bind_memory_tools
    from .runtime import run

    try:
        program = _program(path)
        tools = bind_memory_tools(program, memory) if memory is not None else {}
        limits = ExecutionLimits(max_function_calls=calls, max_steps=calls) if calls else None
        with tempfile.TemporaryDirectory(prefix="kosika-kosi-") as scratch:
            made = run(program, workflow, Path(scratch) / "run.jsonl", inputs=inputs,
                       tool_bindings=tools or None, limits=limits, model_bindings=models or None)
    except Exception as exc:  # the page shows it; Studio keeps running
        return {"error": str(exc)[-400:]}
    return made if isinstance(made, dict) else {"value": made}


# ---------------------------------------------------------------- the body

def _body_file() -> Path:
    digest = hashlib.sha256((FRONT / "kosi_orb.kos").read_bytes()).hexdigest()[:16]
    return kosi_home() / f"body-{digest}.json"


_body: dict[str, Any] | None = None


def body() -> dict[str, Any]:
    """Kosi's body as kosi_orb.kos computes it: kept on disk after the first
    time, so the window opens on it at once."""

    with _body_lock:
        return _make_body()


_body_lock = threading.Lock()


def _make_body() -> dict[str, Any]:
    global _body
    if _body is not None:
        return _body
    kept = _body_file()
    if kept.is_file():
        try:
            _body = json.loads(kept.read_text(encoding="utf-8"))
            return _body
        except (OSError, ValueError):
            pass
    orb = FRONT / "kosi_orb.kos"
    model = run_kos(orb, "kosi_model", {"o": {"n": 4}}, calls=BODY_CALLS)
    forms = run_kos(orb, "kosi_forms", {"o": {"n": 4}}, calls=BODY_CALLS)
    if "error" not in forms:
        model.update(forms)
    if "error" not in model:
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps(model), encoding="utf-8")
        _body = model
    return model


def warm() -> None:
    """Get Kosi ready in the background: build the in-page engine if this
    copy of Kosika has none (or an old one), and compute Kosi's body once."""

    if PAGE.is_file() and _wasm_wanted():
        threading.Thread(target=build_wasm, name="kosi-wasm", daemon=True).start()
    if _body is None and PAGE.is_file() and not _body_file().is_file():
        threading.Thread(target=body, name="kosi-body", daemon=True).start()
    threading.Thread(target=load_programs, name="kosi-programs", daemon=True).start()
    threading.Thread(target=_nexus_news, name="nexus-news", daemon=True).start()


def _nexus_news() -> None:
    from . import nexus_news

    nexus_news.at_start()


def load_programs() -> None:
    """Read and check the programs Kosi answers with, once, before the first
    ask: loading them on demand made the first ask of each kind wait seconds
    (a first drawing took over 2 s, the next one 40 ms)."""

    for path in (STUDIO_KOS, THINK_ART_KOS, FRONT / "front_door.kos", FRONT / "front_designs.kos",
                 FRONT / "front_code.kos"):
        if path.is_file():
            try:
                _program(path)
            except Exception:  # an ask reports it; warming never stops Studio
                pass
    from . import kosi_chat, kosi_helpers, kosi_memory

    try:
        _program(kosi_chat.CHAT_KOS)
        kosi_helpers.known(kosi_helpers.found(agents_home() / "agents"), kosi_helpers.taught_lessons(kosi_memory.lessons()))
    except Exception:
        pass


# ------------------------------------------------------- the in-page engine

_wasm_lock = threading.Lock()


def _version() -> str:
    """The installed app stamps its code with VERSION; a clone has none."""

    try:
        return (KOSIKA_HOME / "VERSION").read_text(encoding="utf-8")
    except OSError:
        return ""


def _wasm_stamp() -> Path:
    return WASM.with_name(WASM.name + ".from")


def _wasm_wanted() -> bool:
    if not (KOSIKA_HOME / "native" / "go.mod").is_file():
        return False
    if not WASM.is_file():
        return True
    version = _version()
    try:
        return bool(version) and _wasm_stamp().read_text(encoding="utf-8") != version
    except OSError:
        return True


def _go() -> str | None:
    found = shutil.which("go")
    if found:
        return found
    for guess in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Go" / "bin" / "go.exe",
                  Path.home() / "go" / "bin" / "go.exe", Path("/usr/local/go/bin/go")):
        if guess.is_file():
            return str(guess)
    return None


def build_wasm() -> bool:
    """Build Kosika's engine for the page (GOOS=js) into KOSIKA_HOME, the way
    the updater does. Needs Go; without it Kosi keeps computing its body in
    Python. Written to a side file first, so a half-built engine is never served."""

    with _wasm_lock:
        if not _wasm_wanted():
            return WASM.is_file()
        go = _go()
        if go is None:
            return False
        part = WASM.with_name(WASM.name + ".part")
        extra: dict[str, Any] = {}
        if os.name == "nt":
            extra["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            done = subprocess.run(
                [go, "build", "-trimpath", "-ldflags=-s -w", "-o", str(part), "."],
                cwd=str(KOSIKA_HOME / "native"), capture_output=True, text=True, timeout=900,
                env=dict(os.environ, GOOS="js", GOARCH="wasm", CGO_ENABLED="0"), **extra,
            )
        except (OSError, subprocess.TimeoutExpired):
            part.unlink(missing_ok=True)
            return False
        if done.returncode != 0 or not part.is_file():
            part.unlink(missing_ok=True)
            return False
        os.replace(part, WASM)
        _wasm_stamp().write_text(_version(), encoding="utf-8")
        return True


# ---------------------------------------------------------- what Kosi can do

def research_program() -> Path:
    return agents_home() / "agents" / "research_mode" / "main.kos"


def live_caps() -> list[dict[str, Any]]:
    """What exists on this computer, checked now. kosi_studio.kos says it."""

    from .kosi_helpers import found

    research = research_program().is_file()
    known = ["planner", "coach", "doctor", "assistant", "lookout", "digest", "workbench", "steward"]
    installed = found(agents_home() / "agents")
    helpers = [name.capitalize() for name in known if name in installed]
    return [
        {"name": "Designs", "what": "draws SVG pictures from your words; Kosika places every point", "on": (FRONT / "front_designs.kos").is_file(), "view": ""},
        {"name": "Research", "what": "reads allowed web sites, tags each claim by how many sources back it, keeps notes; offline it answers from them"
         if research else "needs kosika-agents (agents/research_mode) beside kosika or KOSIKA_AGENTS_HOME", "on": research, "view": ""},
        {"name": "Code helper", "what": "writes five small Kosika programs from templates (reverse, Fibonacci, factorial, word count, greeting) and says so when yours is another", "on": (FRONT / "front_code.kos").is_file(), "view": ""},
        {"name": "The Kosika Brain", "what": "keeps the lessons Kosi plans with; its network and timeline are on the Brain page", "on": True, "view": "brain"},
        {"name": "Coders", "what": "the coder swarm's runs, and the changes waiting for your Keep", "on": True, "view": "coders"},
        {"name": "Agents", "what": "every agent on this computer, its tests and its runs", "on": agents_home().is_dir(), "view": "agents"},
        {"name": "Helpers", "what": "Kosi hands an ask to the agent made for it, such as " + ", ".join(helpers[:4]) + "; anything that changes something asks you first"
         if helpers else "needs kosika-agents beside kosika or KOSIKA_AGENTS_HOME", "on": bool(helpers), "view": "agents"},
        {"name": "Models", "what": "the free models Studio's router can use, and their health", "on": True, "view": "models"},
        {"name": "Services", "what": "the background helpers Studio starts and can pause", "on": True, "view": "services"},
        {"name": "Software", "what": "the 3D and anime player", "on": (KOSIKA_HOME / "software").is_dir(), "view": "software"},
        {"name": "Kosi's body in the window", "what": "computed by Kosika's own engine: kosika-native in the Kosi window, "
         + ("WebAssembly (kosika.wasm) in the web page" if WASM.is_file() else "computed once and kept for the web page (kosika.wasm is not built here)"),
         "on": True, "view": ""},
        {"name": "Voice", "what": "your window's own speech features, outside Kosika; not yet tried in the Studio window", "on": False, "view": ""},
    ]


# ------------------------------------------------------------------ asking

def _step(label: str, began: float, **more: Any) -> dict[str, Any]:
    return {"label": label, "ms": int((time.time() - began) * 1000), **more}


def research(text: str) -> dict[str, Any]:
    program = research_program()
    if not program.is_file():
        return {"error": "research_mode is not connected: kosika-agents was not found at " + str(agents_home())}
    notes = kosi_home() / "research_notes"
    notes.mkdir(parents=True, exist_ok=True)
    sites = [flag for site in RESEARCH_SITES for flag in ("--allow-site", site)]
    for extra in (["--memory", str(notes)] + sites, ["--memory", str(notes), "--allow-folder", str(notes)]):
        answer = _cli(program, "main", {"msg": {"text": text}}, extra)
        if "error" not in answer:
            return answer
    return answer


def _cli(program: Path, workflow: str, payload: dict[str, Any], extra: list[str]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="kosika-kosi-") as scratch:
        given = Path(scratch) / "in.json"
        given.write_text(json.dumps(payload), encoding="utf-8")
        try:
            ran = subprocess.run(
                [sys.executable, "-m", "kosika.cli", "run", str(program), "--workflow", workflow,
                 "--input", str(given), "--json", "--max-function-calls", "1000000", *extra],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=str(KOSIKA_HOME), timeout=90,
                env=dict(os.environ, PYTHONPATH=str(KOSIKA_HOME)),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"error": str(exc)}
    for line in ran.stdout.splitlines():
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return {"error": (ran.stderr or ran.stdout)[-400:] or "research gave no answer"}


def _flat(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A story's steps with any workflow's inner steps laid out after it."""

    flat: list[dict[str, Any]] = []
    for step in steps:
        flat.append(step)
        flat.extend(_flat(step.get("inside") or []))
    return flat


def dive(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The newest real run Studio knows, read from its trace and told by
    kosi_studio.kos. runs: [{"path": Path, "agent": str}], any order."""

    from .story import StoryError, build_story, read_trace

    found = [r for r in runs if Path(r["path"]).is_file()]
    if not found:
        return {"error": "no run has been recorded yet: run an agent in Studio first, then ask again"}
    newest = max(found, key=lambda r: Path(r["path"]).stat().st_mtime)
    try:
        story = build_story(read_trace(newest["path"]))
    except StoryError as exc:
        return {"error": str(exc)}
    steps = [
        {
            "name": str(s.get("name") or "step"),
            "kind": str(s.get("kind") or ""),
            "did": str(s.get("did") or "")[:160],
            "ms": int(round(float(s.get("seconds") or 0) * 1000)),
            "done": not s.get("unfinished"),
        }
        for s in _flat(story.get("steps") or [])
    ][:40]
    seconds = story.get("seconds")
    told = run_kos(STUDIO_KOS, "studio_dive", {"d": {
        "run": Path(newest["path"]).name,
        "agent": str(newest.get("agent") or "an agent"),
        "workflow": str(story.get("workflow") or "?"),
        "steps": steps,
        "finished": bool(story.get("finished")),
        "seconds": float(seconds) if isinstance(seconds, (int, float)) else 0.0,
        "error": str(story.get("error") or ""),
    }})
    if "error" not in told:
        told["agent"] = newest.get("agent")
        told["replays"] = bool(story.get("replays"))
    return told


class _LiveSteps(list):
    """The steps of one ask, told to emit as each one is done, so Kosi's
    window can show the work while it happens."""

    def __init__(self, emit: Callable[[dict[str, Any]], None] | None) -> None:
        super().__init__()
        self._emit = emit

    def append(self, item: Any) -> None:
        super().append(item)
        if self._emit is not None:
            self._emit({"step": item})

    def extend(self, items: Any) -> None:
        for item in items:
            self.append(item)


def _say_plan(emit: Callable[[dict[str, Any]], None] | None, plan: dict[str, Any]) -> None:
    if emit is not None:
        emit({"plan": plan})


THINK_KOS = Path(__file__).parent / "app_assets" / "kosi_think.kos"
#: The tools Kosi's plan can name (front_door.kos: the connected ones).
PLAN_TOOLS = ["Designs", "Research", "Code helper", "Capabilities"]


def thinker(app: Any = None) -> Any:
    """The model that talks and chooses for Kosi: on this laptop, or on Groq
    when you turned that on (kosi_voice.py). None when there is none."""

    from . import kosi_voice

    return kosi_voice.thinker(app, _program(THINK_KOS))


def _no_sign(text: str, plan: dict[str, Any]) -> bool:
    """Whether the plan is only the fallback: no word or lesson pointed to a tool."""

    if len(plan.get("tools") or []) != 1:
        return False
    route = run_kos(FRONT / "front_door.kos", "front_route", {"ask": {"text": text}}, memory=kosi_home() / "memory")
    return route.get("by") == "default"


def _think(text: str, plan: dict[str, Any], think: Any, steps: list[dict[str, Any]],
           tools: list[str] | None = None) -> dict[str, Any]:
    """When the plan only fell back to Research because no word or lesson
    gave a sign, ask the model which tool fits, and use its pick only if the
    check in kosi_think.kos passes."""

    if think is None or not _no_sign(text, plan):
        return plan
    began = time.time()
    pick = run_kos(THINK_KOS, "kosi_pick", {"a": {"text": text, "tools": tools or PLAN_TOOLS}}, models={"kosi_picker": think})
    who = getattr(think, "spoke", "") or "a model"
    if not pick.get("ok"):
        steps.append(_step("kosi_think.kos asked " + who + ", but did not use its answer (" + str(pick.get("why") or pick.get("error") or "no answer")[:160] + ")", began, short="Model answer not used", graph="Brain"))
        return plan
    tool = str(pick["tool"])
    steps.append(_step("kosi_think.kos asked " + who + " which tool fits: " + tool + " (checked: one of Kosi's tools)", began, short="Ask a model", graph="Brain"))
    return {**plan, "tools": [tool], "steps": ["1. " + tool + ": " + text.strip()[:120]], "on": [True],
            "by": who + ", checked", "why": str(pick.get("why") or "")}


# ------------------------------------------------------- asks to act

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "a": 1, "an": 1}


def _clauses(text: str) -> list[str]:
    import re

    parts = re.split(r",?\s+(?:and\s+then|then|and)\s+|;\s*", text.lower().strip(" .!?"))
    return [p.strip() for p in parts if p.strip()]


def actions_wanted(text: str, waiting: Callable[[], set[str]] | None = None,
                   models: Callable[[], set[str]] | None = None) -> list[dict[str, Any]]:
    """The Studio actions an ask names, in order, each as a card to ask
    first: "start 2 coders then keep all that passed". Plain word rules. Every
    clause must be an action Kosi knows, or nothing is: an ask that mixes in
    something else is planned as before. Nothing runs here; each action runs
    only on your yes to its card, one card at a time."""

    import re

    from .kosi_gate import _local_models, _waiting_runs

    found: list[dict[str, Any]] = []
    for clause in _clauses(text):
        m = re.fullmatch(r"(?:please\s+)?start\s+(?:(\d|one|two|three|four|a|an)\s+)?(?:more\s+)?coders?(?:\s+now)?", clause)
        if m:
            n = m.group(1)
            size = int(n) if n and n.isdigit() else NUMBERS.get(n or "", 4)
            found.append({"label": "Start coders", "action": "coders.start", "params": {"size": size}})
            continue
        if re.fullmatch(r"(?:please\s+)?keep\s+(?:all|everything|every\s+run)(?:\s+(?:that|which)\s+passed)?", clause):
            runs = sorted((waiting or _waiting_runs)())
            if not runs:
                return []
            found.append({"label": "Keep all", "action": "coders.keep_all", "params": {"runs": runs}})
            continue
        m = re.fullmatch(r"(?:please\s+)?run\s+(?:a\s+)?(quick\s+|full\s+)?(?:score\s?card|scoreboard|benchmarks?)(?:\s+on\s+(\S+))?", clause)
        if m:
            local = sorted((models or _local_models)())
            model = m.group(2) or (local[0] if local else "")
            if not model:
                return []
            found.append({"label": "Run a scorecard", "action": "scores.run",
                          "params": {"model": model, "quick": (m.group(1) or "quick").strip() != "full"}})
            continue
        return []
    return found


def tool_of(episode: dict[str, Any]) -> str:
    """The first tool a kept Kosi episode planned ("planned Designs by ...")."""

    did = str(episode.get("did", ""))
    if not did.startswith("planned "):
        return ""
    return did[len("planned "):].split(" by ")[0].split(";")[0].split(",")[0].strip()


def _from_past(text: str, plan: dict[str, Any], past: list[dict[str, Any]] | None,
               steps: list[dict[str, Any]]) -> dict[str, Any] | None:
    """When no word or lesson gave a sign, plan as the nearest past ask like
    this one was planned, unless that one failed. A past failure with the
    tool the plan picked is said, so it is not hidden. None: no change."""

    if not past:
        return None
    for e in past:
        if e.get("outcome") == "failed" and tool_of(e) in (plan.get("tools") or []):
            steps.append(_step("brain_core.kos: careful, " + tool_of(e) + " failed on a past ask like this ('" + str(e.get("ask", ""))[:60] + "')", time.time(), short="Recall a past failure", graph="Brain"))
            break
    if len(plan.get("tools") or []) != 1:
        return None
    began = time.time()
    route = run_kos(FRONT / "front_door.kos", "front_route", {"ask": {"text": text}}, memory=kosi_home() / "memory")
    if route.get("by") != "default":
        return None
    for e in past:
        tool = tool_of(e)
        if e.get("outcome") == "failed" or tool not in PLAN_TOOLS or tool == "Research":
            continue
        asked = str(e.get("ask", ""))[:80]
        steps.append(_step("brain_core.kos: no word or lesson gave a sign, so Kosi plans like the past ask '" + asked + "' (" + tool + ", " + str(e.get("outcome", "")) + ")", began, short="Plan like a past ask", graph="Brain"))
        return {**plan, "tools": [tool], "steps": ["1. " + tool + ": " + text.strip()[:120]], "on": [True],
                "by": "Brain memory", "why": "a past ask like this, '" + asked + "', went to " + tool}
    return None


FORM_LEAD = {"become", "be", "turn", "into", "a", "an", "the", "kosi", "now", "please", "shape", "form", "go", "fly"}
FORMS = ["sphere", "amoeba", "virus", "torus", "cube", "twist", "seed", "ship"]  # kosi_orb.kos ko_shape_names + the ship


def form_wanted(text: str) -> str:
    """The form an ask only asks for ("become a ship", "torus"), or "".
    The same rule as the Kosi window's formFromWords."""

    words = text.lower().strip(" .!?").split()
    if not words or len(words) > 4 or any(w not in FORM_LEAD for w in words[:-1]):
        return ""
    last = words[-1]
    if last in ("spaceship", "fly"):
        return "ship"
    return last if last in FORMS else ""


THINK_ART_KOS = Path(__file__).parent / "app_assets" / "kosi_think_art.kos"


def think_art(text: str, answer: dict[str, Any], *, thinking: bool = False, form: str = "ring") -> dict[str, Any]:
    """How Kosi thought, drawn by Kosika Designs (kosi_think_art.kos): the
    ask, the plan, every step it really ran with its time, and, when it
    asks you first, that last step in amber. {"svg": ...} or {"error": ...}."""

    plan = answer.get("plan") or {}
    steps = [{"label": str(s.get("short") or s.get("label", "")), "ms": float(s.get("ms", 0) or 0), "state": "ok"} for s in list(answer.get("steps") or []) if isinstance(s, dict)]
    if answer.get("error") and steps:
        steps[-1]["state"] = "bad"
    if answer.get("actions"):
        steps.append({"label": "asking you first", "ms": 0, "state": ""})
    got = run_kos(THINK_ART_KOS, "think_art", {"a": {
        "asked": text, "by": str(plan.get("by") or "word rules"), "tools": [str(t) for t in plan.get("tools", [])],
        "on": [bool(o) for o in plan.get("on", [])], "steps": steps[-9:], "thinking": bool(thinking), "form": "row" if form == "row" else "ring"}}, calls=1_000_000)
    return {"svg": got["svg"]} if isinstance(got, dict) and "svg" in got else {"error": str((got or {}).get("error", "no drawing"))}


def ask(text: str, runs: Any = None, emit: Callable[[dict[str, Any]], None] | None = None,
        think: Any = None, past: list[dict[str, Any]] | None = None, helpers: Any = None, talk: Any = None) -> dict[str, Any]:
    """Kosi's answer (_answer) with how it thought drawn by Kosika Designs."""

    got = _answer(text, runs, emit, think, past, helpers, talk)
    if talk is not None:
        talk.going = got.get("tool") == "Chat" and not talk.unsettled
    if isinstance(got, dict) and got.get("plan"):
        try:
            got["art"] = think_art(text.strip()[:500], got)
        except Exception as exc:  # the drawing never costs the answer
            got["art"] = {"error": str(exc)}
    return got


def _share(plan: dict[str, Any], tool: str, text: str) -> str:
    """The part of the ask the plan gave to one tool, when it split the ask."""

    if len(plan.get("tools") or []) > 1:
        for step in plan.get("steps") or []:
            head, found, part = str(step).partition(". " + tool + ": ")
            if found and head.isdigit():
                return part
    return text


def _what_was_done(asked: dict[str, Any], began: float, steps: list[dict[str, Any]], emit: Callable[[dict[str, Any]], None] | None) -> dict[str, Any]:
    """Kosi's own report of what the agents did, from the job board."""

    import datetime as dt

    from . import kosi_jobs

    day = dt.date.today() - dt.timedelta(days=1 if asked["day"] == "yesterday" else 0)
    got = kosi_jobs.summary(day.isoformat(), asked["who"])
    steps.append(_step("kosi_jobs.kos: " + str(asked["why"]) + "; read what the agents reported", began, short="Read the job board", graph="Jobs"))
    plan = {"tools": ["Jobs"], "steps": ["1. Jobs: tell what was reported, checked work first"], "on": [True], "by": "word rules", "why": str(asked["why"])}
    _say_plan(emit, plan)
    return {"plan": plan, "tool": "Chat", "chat": {"text": str(got.get("text") or "The job board could not be read: " + str(got.get("error"))), "by": "the job board"},
            "studio": {"found": True, "view": "jobs", "name": "Jobs", "why": "every job and report"}, "steps": steps}


def _answer(text: str, runs: Any = None, emit: Callable[[dict[str, Any]], None] | None = None,
            think: Any = None, past: list[dict[str, Any]] | None = None, helpers: Any = None, talk: Any = None) -> dict[str, Any]:
    """Plan first, then do it: what the page shows and the dive replays.
    runs, when given, is a function that lists Studio's recorded runs.
    emit, when given, hears the plan once it is made ({"plan": ...}) and each
    step as it is done ({"step": ...}); the answer is the same either way.
    think, when given, is a model asked when no word or lesson gives a sign.
    past, when given, is what the Brain recalled of asks like this one
    (kosi_memory.recall), nearest first: with no sign, it plans as before.
    helpers, when given (kosi_helpers.Helpers), are the agents on this
    computer: an ask one of them is made for is handed over to it.
    talk, when given (kosi_chat.Talk), lets Kosi simply talk with you."""

    handed = nexus_relay(text, run_kos, emit)
    if handed is not None:
        return handed
    from . import app_build, kosi_jobs, study_site

    if study_site.wanted(text):  # before the cut below: a brief brings its notes
        return study_site.answer(text, _LiveSteps(emit), emit)
    if app_build.wanted(text):
        return app_build.answer(text, _LiveSteps(emit), emit)
    text = text.strip()[:500]
    steps: list[dict[str, Any]] = _LiveSteps(emit)
    settled = False
    if talk is not None and talk.unsettled and helpers is not None:
        before, talk.unsettled = talk.unsettled, ""  # one chance: other words are a new ask
        began = time.time()
        who, title = helpers.meant(text)
        if who:
            steps.append(_step("kosi_helpers.kos: you said who “" + before[:80] + "” is for: " + title, began, short="You chose " + title))
            settled, text = who == "kosi", before if who == "kosi" else f"ask the {who} to {before}"
    began = time.time()
    form = form_wanted(text)
    if form:
        steps.append(_step("Kosi: you asked for a form (" + form + "), nothing else to do", began, short="Change form"))
        plan = {"tools": ["Kosi"], "steps": ["1. Kosi: become " + ("a ship" if form == "ship" else form)], "on": [True], "by": "word rules", "why": "you asked for a form"}
        _say_plan(emit, plan)
        return {"plan": plan, "tool": "Kosi", "form": {"name": form}, "steps": steps}
    asked = kosi_jobs.wish(text)
    if asked.get("found"):
        return _what_was_done(asked, began, steps, emit)
    acts = actions_wanted(text)
    if acts:
        listed = ["%d. Ask first: %s %s" % (i + 1, a["label"], json.dumps(a["params"], sort_keys=True)) for i, a in enumerate(acts)]
        steps.append(_step("Kosi: you asked Studio to act (" + str(len(acts)) + " action(s)); each waits for your yes on its own card", began, short="Route to Studio", graph="Studio"))
        plan = {"tools": ["Studio"], "steps": listed, "on": [True], "by": "word rules", "why": "the ask names Studio actions"}
        _say_plan(emit, plan)
        view, name = ("scores", "Scores") if acts[0]["action"] == "scores.run" else ("coders", "Coders")
        return {"plan": plan, "tool": "Studio", "studio": {"found": True, "view": view, "name": name, "why": "where these actions show"},
                "actions": acts, "steps": steps}
    wanted = run_kos(STUDIO_KOS, "studio_dive_wanted", {"a": {"text": text}})
    if wanted.get("found"):
        steps.append(_step("kosi_studio.kos: you asked to dive (" + str(wanted["why"]) + ")", began, short="Dive into a run", graph="Studio"))
        began = time.time()
        told = dive(runs() if callable(runs) else [])
        plan = {"tools": ["Dive"], "steps": ["1. Dive: read the newest run's trace and replay its real steps"], "on": [True], "by": "word rules", "why": str(wanted["why"])}
        _say_plan(emit, plan)
        if "error" in told:
            return {"plan": plan, "tool": "Dive", "dive": told, "steps": steps}
        steps.append(_step("story.py read the trace, kosi_studio.kos told " + str(len(told.get("steps", []))) + " real step(s)", began, short="Read the run trace", graph="Studio"))
        # The real steps themselves, with the times the run recorded.
        # The page adds each step's time itself, so the label goes without it.
        steps.extend(
            {"label": s["label"] if s["label"].endswith("(did not finish)") else s["label"].rsplit(" (", 1)[0], "ms": s["ms"]}
            for s in told.get("steps", [])[:12]
        )
        return {"plan": plan, "tool": "Dive", "dive": told, "studio": {"found": True, "view": "runs", "name": "Runs", "why": "the run's own page"}, "steps": steps}
    link = run_kos(STUDIO_KOS, "studio_link", {"a": {"text": text}})
    if link.get("found"):
        steps.append(_step("kosi_studio.kos: the ask is about Studio's " + str(link["name"]) + " (" + str(link["why"]) + ")", began, short="Open a Studio part", graph="Studio"))
        plan = {"tools": ["Studio"], "steps": ["1. Studio: open " + str(link["name"])], "on": [True], "by": "word rules", "why": str(link["why"])}
        _say_plan(emit, plan)
        return {"plan": plan, "tool": "Studio", "studio": link, "steps": steps}
    wants = run_kos(STUDIO_KOS, "studio_caps_wanted", {"a": {"text": text}})
    if wants.get("found"):
        _say_plan(emit, {"tools": ["Capabilities"], "steps": ["1. Capabilities: read what exists on this computer now"], "on": [True], "by": "word rules", "why": str(wants["why"])})
        steps.append(_step("kosi_studio.kos: you asked what Kosi can do (" + str(wants["why"]) + ")", began, short="Find capabilities", graph="Capabilities"))
        began = time.time()
        caps = run_kos(STUDIO_KOS, "studio_caps", {"l": {"caps": live_caps()}})
        steps.append(_step("kosi_studio.kos read what exists on this computer (" + str(caps.get("on_count", "?")) + " of " + str(caps.get("total", "?")) + " connected)", began, short="Check this computer", graph="Capabilities"))
        plan = {"tools": ["Capabilities"], "steps": ["1. Capabilities: read what exists on this computer now"], "on": [True], "by": "word rules", "why": str(wants["why"])}
        return {"plan": plan, "tool": "Capabilities", "caps": caps, "steps": steps}
    can = sorted(name.capitalize() for name in helpers.here()) if helpers is not None and talk is not None else []
    said = talk.kind(text) if talk is not None else {"kind": ""}
    if said["kind"] in ("hello", "thanks", "bye"):
        return talk.answer(text, said["why"], steps, helpers=can, tell=emit)
    if said["kind"] == "talk":  # plainly talk: no helper is looked for
        return talk.answer(text, said["why"], steps, think, helpers=can, tell=emit)
    if helpers is not None and not settled:
        # what is likely talk goes to a helper only when the lessons are sure
        handed = helpers.answer(text, steps, None if said["kind"] == "maybe" else think)
        if handed is not None:
            return handed
        began = time.time()
    if said["kind"] == "maybe":
        return talk.answer(text, said["why"], steps, think, helpers=can, tell=emit)
    memory = kosi_home() / "memory"
    plan = run_kos(FRONT / "front_door.kos", "front_plan", {"ask": {"text": text}}, memory=memory)
    steps.append(_step("front_plan (front_door.kos): asked the Brain, split the ask, picked tools (" + str(plan.get("why", "")) + ")", began, short="Plan with the Brain", bars=[0, 0, 0]))
    like = _from_past(text, plan, past, steps)
    if like is None and talk is not None and helpers is not None and not settled and getattr(helpers, "unsure", False) and plan.get("tools") == ["Research"]:
        began = time.time()
        question = helpers.ask_back(text, guessing=_no_sign(text, plan))
        if question:
            talk.unsettled = text
            plan = {"tools": ["Chat"], "steps": ["1. Chat: ask you which helper you meant"], "on": [True], "by": "word rules", "why": "it could be a helper's work, but not clearly"}
            _say_plan(emit, plan)
            steps.append(_step("kosi_helpers.kos: not sure who this is for, so Kosi asks you", began, short="Ask you which helper"))
            return {"plan": plan, "tool": "Chat", "chat": {"text": question, "by": "words"}, "steps": steps}
    plan = like or _think(text, plan, think, steps, PLAN_TOOLS + (["Chat"] if talk is not None else []))
    if plan.get("tools") == ["Chat"] and talk is not None:
        return talk.answer(text, str(plan.get("why") or ""), steps, think, helpers=can, tell=emit, by=str(plan.get("by") or ""))
    _say_plan(emit, plan)
    tools = plan.get("tools") or ["Research"]
    answer: dict[str, Any] = {"plan": plan, "tool": tools[0]}
    for tool in tools[:3]:
        began = time.time()
        if tool == "Designs":
            answer["design"] = run_kos(FRONT / "front_designs.kos", "front_design", {"d": {"text": text}})
            steps.append(_step("front_designs.kos placed every point of the " + str(answer["design"].get("name", "?")) + " pattern", began, short="Draw with Designs", graph="Designs"))
        elif tool == "Code helper":
            answer["code"] = run_kos(FRONT / "front_code.kos", "front_code", {"c": {"text": _share(plan, tool, text)}})
            wrote = "assembled the " + str(answer["code"].get("name", "?")) + " program (compiles, passes its test)"
            steps.append(_step("front_code.kos " + (wrote if answer["code"].get("code") else "has no program for this ask, so it wrote none"), began,
                               short="Write the program" if answer["code"].get("code") else "No program for this", graph="Code helper"))
        elif tool == "Capabilities":
            caps = run_kos(STUDIO_KOS, "studio_caps", {"l": {"caps": live_caps()}})
            answer["caps"] = caps
            steps.append(_step("kosi_studio.kos read what exists on this computer (" + str(caps.get("on_count", "?")) + " of " + str(caps.get("total", "?")) + " connected)", began, short="Check this computer", graph="Capabilities"))
        else:
            answer["research"] = research(text)
            found = answer["research"]
            if "error" not in found and not str(found.get("read", "")).strip():
                steps.append(_step("research_mode found nothing it could read, so there was nothing to judge (mode " + str(found.get("mode", "?")) + ")", began, short="Nothing to read", graph="Research"))
            elif "error" not in found:
                steps.append(_step("research_mode read " + str(found.get("read", "")).split(":")[0].lower() + ", judged every claim, saved notes (mode " + str(found.get("mode", "?")) + ")", began, short="Research", graph="Research"))
    answer["steps"] = steps
    return answer


def teach(text: str, tool: str) -> dict[str, Any]:
    """A lesson for the Brain: this kind of ask goes to that tool."""

    return run_kos(FRONT / "front_door.kos", "front_teach", {"l": {"text": text.strip()[:300], "tool": tool.strip()[:40]}},
                   memory=kosi_home() / "memory")


# ------------------------------------------------------------------- page

SHIM = r"""<script>
// Kosi inside Kosika Studio (kosika/kosi_door.py). The page is the front
// door's own; Studio adds its key to every request, asks through POST, and
// opens Studio's parts when Kosi's answer is about one of them.
(function(){
  const TOKEN = new URLSearchParams(location.search).get('token') || '';
  const plain = window.fetch.bind(window);
  window.fetch = function(url, options){
    let u = String(url); const o = Object.assign({}, options || {});
    o.headers = Object.assign({}, o.headers || {}, {'X-Kosika-Token': TOKEN});
    if (u.startsWith('/ask?q=')){
      const q = decodeURIComponent(u.slice(7).replace(/\+/g, ' '));
      u = '/api/kosi/ask'; o.method = 'POST'; o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify({text: q, talk: true});
    } else if (u.startsWith('/teach?')){
      const p = new URLSearchParams(u.slice(7));
      u = '/api/kosi/teach'; o.method = 'POST'; o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify({text: p.get('q') || '', tool: p.get('tool') || ''});
    } else if (u === '/kosi.json') u = '/api/kosi/body';
    else if (u === '/kosika.wasm') u = '/api/kosi/wasm';
    return plain(u, o);
  };
  // The orb fills the window (kosi_door.py FIT): at rest it keeps its old
  // size and place, given by the #kosi-orbspace box; diving, it grows to
  // the whole window, centred. Camera numbers only, JavaScript.
  window.KOSI_FIT = {
    scale(px, css){ const c = document.getElementById('orb'); return px / Math.max(1, c ? c[css] : innerWidth); },
    box(){ const b = document.getElementById('kosi-orbspace'); return b ? b.getBoundingClientRect() : null; },
    m(W, H, dd){ const b = this.box(), full = Math.min(W, H); if (!b) return full;
      const rest = Math.min(b.height, b.width) * this.scale(W, 'clientWidth'); return rest + (full - rest) * dd; },
    cy(H, dd){ const b = this.box(); if (!b) return H * .45;
      const rest = (b.top + b.height * .45) * this.scale(H, 'clientHeight'); return rest + (H * .5 - rest) * dd; }
  };
  window.KOSI_STUDIO = function(view){ if (view === 'room'){ location.href = '/room?token=' + encodeURIComponent(TOKEN); return; } location.href = '/studio?token=' + encodeURIComponent(TOKEN) + '#' + view; };
})();
</script>"""

TAIL = r"""<style>
#kosi-all{position:fixed;right:18px;bottom:16px;z-index:50;font:12px/1 system-ui,sans-serif;letter-spacing:.08em;
  text-transform:uppercase;color:rgba(255,255,255,.62);background:rgba(0,0,0,.35);border:1px solid rgba(255,255,255,.22);
  border-radius:999px;padding:9px 14px;cursor:pointer}
#kosi-nexus-recap{position:relative;z-index:1;max-width:550px;margin:7px 12px;color:var(--mood);font:13px/1.4 system-ui,sans-serif;text-align:center}
#kosi-nexus-recap small{display:block;opacity:.85;margin-top:4px}
#kosi-all:hover{color:#fff;border-color:#ffb000}
.kosi-open{display:block;margin:14px auto 0;font:14px system-ui,sans-serif;color:#000;background:#fff;border:0;border-radius:999px;padding:10px 18px;cursor:pointer}
.kosi-dive{text-align:left;max-width:560px;margin:12px auto 0;font:13px/1.6 ui-monospace,monospace;color:#e8e4da;white-space:pre-wrap}
.kosi-links{margin:12px auto 0;max-width:520px;display:flex;flex-wrap:wrap;gap:8px;justify-content:center}
.kosi-links button{font:13px system-ui,sans-serif;color:#e8e4da;background:transparent;border:1px solid rgba(255,255,255,.3);border-radius:999px;padding:7px 12px;cursor:pointer}
#orb{position:fixed!important;left:0;top:0;width:100vw!important;height:100vh!important;margin:0!important;z-index:0;transform:none!important}
#kosi-orbspace{width:min(440px,92vw,50vh);height:min(440px,92vw,50vh);margin-top:4px;flex:none}
body>h1,#made,#state,#bar,#vnote,#tools,#trail,#out,#foot{position:relative;z-index:1}
#tools,#trail,#out,#foot,body>h1,#made{transition:opacity .6s}
body{padding-bottom:60px}
@media (max-width:640px){#bar{flex-wrap:wrap;justify-content:center}#ask{flex:1 1 100%}#go{padding:12px 26px}}
body.kosi-diving #tools,body.kosi-diving #trail,body.kosi-diving #out,body.kosi-diving #foot,body.kosi-diving>h1,body.kosi-diving #made{opacity:0;pointer-events:none}
</style>
<button id="kosi-all" title="Every Studio page, as before">All pages</button>
<script>
document.getElementById('kosi-all').onclick = () => KOSI_STUDIO('home');
(function(){
  const slot = document.createElement('div');slot.id='kosi-nexus-recap';slot.hidden=true;slot.setAttribute('aria-live','polite');
  document.getElementById('bar').before(slot);
  fetch('/api/kosi/nexus-recap').then(r=>r.ok?r.json():null).then(r=>{
    if (!r || r.status!=='ready') return;
    slot.textContent=r.headline;
    const detail=document.createElement('small'); detail.textContent=r.detail;slot.appendChild(detail);slot.hidden=false;
  }).catch(()=>{});
})();
(function(){
  // The orb's old place, kept as an empty box so the page below stays put.
  const orb = document.getElementById('orb');
  if (orb && !document.getElementById('kosi-orbspace')){
    const sp = document.createElement('div'); sp.id = 'kosi-orbspace'; orb.parentNode.insertBefore(sp, orb);
  }
  // While Kosi dives, the words step aside; the ask box stays.
  (function watch(){
    document.body.classList.toggle('kosi-diving', typeof dive === 'number' && dive > .04);
    requestAnimationFrame(watch);
  })();
})();
(function(){
  // When Kosika wrote Kosi's own first line (what it can help with), say
  // that instead of the plan line.
  if (typeof window.type !== 'function') return;
  const plainType = window.type, plainSpeak = window.speakLine;
  let said = null;
  window.KOSI_SAY = function(t){ said = t; };
  window.type = function(el, txt, done){ if (said){ txt = said; said = null; } return plainType(el, txt, done); };
  if (typeof plainSpeak === 'function') window.speakLine = function(t){ return plainSpeak(said || t); };
})();
(function(){
  const shown = window.show;
  if (typeof shown !== 'function') return;
  // Kosi types its answer first; these go below it once it is written.
  function later(out, el){
    let waited = 0;
    const t = setInterval(() => {
      waited += 150;
      if (out.querySelector('small') || waited > 9000){ clearInterval(t); out.appendChild(el); }
    }, 150);
  }
  window.show = function(d){
    const says = !!(d && d.caps && d.caps.say && window.KOSI_SAY);
    if (says){ d = Object.assign({}, d, {plan: null}); KOSI_SAY(d.caps.say); }
    shown(d);
    const out = document.getElementById('out');
    if (!out || !d) return;
    if (says){
      const t = setInterval(() => { const s = out.querySelector('small'); if (s){ clearInterval(t); s.textContent = 'Answered by Kosika (kosi_studio.kos) from the live list of what exists on this computer. No model.'; } }, 150);
      setTimeout(() => clearInterval(t), 9000);
    }
    if (d.studio && d.studio.found){
      const b = document.createElement('button'); b.className = 'kosi-open';
      b.textContent = 'Open ' + d.studio.name + ' in Studio';
      b.onclick = () => KOSI_STUDIO(d.studio.view);
      later(out, b);
    }
    if (d.dive && (d.dive.text || d.dive.error)){
      const dv = document.createElement('div'); dv.className = 'kosi-dive';
      dv.textContent = d.dive.error ? ('Nothing to dive into: ' + d.dive.error) : d.dive.text + (d.dive.replays === false ? '\n(This trace does not replay, so treat it as a partial record.)' : '');
      later(out, dv);
    }
    if (d.caps && d.caps.links && d.caps.links.length){
      const row = document.createElement('div'); row.className = 'kosi-links';
      d.caps.links.forEach(c => { const b = document.createElement('button'); b.textContent = c.name; b.onclick = () => KOSI_STUDIO(c.view); row.appendChild(b); });
      later(out, row);
    }
  };
})();
</script>"""


# The orb fills the window: fitted camera, no square ground behind it, and
# the dive's step labels kept inside the window. The floor grid fading out in
# the dive is the front door's own (chain 35). Each is skipped if the front door's
# page no longer has the line (tests/test_kosi_door.py checks none is missed).
FIT = [
    ("const m = Math.min(W, H);",
     "const m = KOSI_FIT.m(W, H, Math.max(0, Math.min(1, dive * 1.45)));"),
    ("cy: H * .45,", "cy: KOSI_FIT.cy(H, dd),"),
    ("ctx.fillStyle = GROUND; ctx.fillRect(0, 0, W, H);", "ctx.clearRect(0, 0, W, H);"),
    ("Math.min(r2.c[0] + 12, W - 470)", "Math.min(r2.c[0] + 12, W - ctx.measureText(short).width - 12)"),
]


def fit(html: str) -> tuple[str, list[str]]:
    missed = []
    for old, new in FIT:
        if html.count(old) == 1:
            html = html.replace(old, new)
        else:
            missed.append(old)
    return html, missed


def page() -> bytes:
    """The front door's Kosi page, fitted into Studio: Go's WebAssembly
    runner put inline (Studio serves no script files), Studio's key added
    to every request, and a small All pages button."""

    html = PAGE.read_text(encoding="utf-8")
    runner = WASM_EXEC.read_text(encoding="utf-8").replace("</script", "<\\/script")
    html = html.replace('<script src="/wasm_exec.js"></script>', "<script>\n" + runner + "\n</script>", 1)
    # After the charset and title, before the page's own scripts.
    html = html.replace("</title>", "</title>\n" + SHIM, 1) if "</title>" in html else SHIM + html
    html, _ = fit(html)
    at = html.rfind("</body>")
    html = html[:at] + TAIL + "\n" + html[at:] if at >= 0 else html + TAIL
    return html.encode("utf-8")


BACK = r"""<a id="kosi-back" title="Back to Kosi, Studio's home" style="position:fixed;right:18px;bottom:16px;z-index:9999;
font:12px/1 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;text-decoration:none;color:inherit;opacity:.7;
border:1px solid currentColor;border-radius:999px;padding:9px 14px">Kosi</a>
<script>document.getElementById('kosi-back').href = '/?token=' + encodeURIComponent(new URLSearchParams(location.search).get('token') || '');</script>"""


def with_way_back(studio_page: bytes) -> bytes:
    """Studio's pages, as before, with a small way back to Kosi."""

    html = studio_page.decode("utf-8")
    at = html.rfind("</body>")  # the page's own; earlier ones sit inside its scripts
    return (html[:at] + BACK + "\n" + html[at:] if at >= 0 else html + BACK).encode("utf-8")


def wasm() -> bytes | None:
    for path in (WASM, WASM_INSTALLED):
        if path.is_file():
            return path.read_bytes()
    return None
