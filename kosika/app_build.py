"""Kosi builds a whole app from a brief, and proves it.

    propose   read the brief with this computer's model and write down the
              plan, wish by wish; nothing is built
    build     after your yes: Nexus writes the parts Kosika has no piece for,
              Kosika writes the app, the app's own tests run in both engines,
              and a separate checker uses the finished page in a real browser.
              A part that fails is taken out, once, and everything is checked
              again
    replay    from the record alone, build and check it again in an empty
              folder and compare

Who does what: app_reader.py reads (with a model), app_nexus.py writes rules
(with a model), app_assets/app_builder.kos writes the app (no model) and
app_check.py judges it (no model, and nothing of the builder's). A run lives
in one folder:

    brief.txt     your words, exactly
    record.json   the test record, in the same form as a study site's
    app.kos       the program, yours to change
    app.html      the app in one page; open it on any computer or phone
    home.png      what its first page looks like, filled in by the checker

The folder is `~/.kosika/kosi/apps/<run>`. Nothing is written anywhere else,
nothing is published, and nothing is fetched.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from . import app_nexus, app_reader, page_browser
from .study_site import CALLS, FORMAT, _save, _sha, _source

HERE = Path(__file__).parent
PROGRAM = HERE / "app_assets" / "app_builder.kos"
BUILDER = (PROGRAM, HERE / "app_nexus.py", *(HERE / "std" / f"{n}.kos" for n in ("live", "days", "app_parts", "style")))
CHECKER = (HERE / "app_check.py", HERE / "page_browser.py")
MOST = 6_000  # characters of a brief
KIND = "app"


class AppError(ValueError):
    """The app could not be made. The message is safe to show."""


def apps() -> Path:
    from .kosi_door import kosi_home

    return kosi_home() / "apps"


#: "Make me an app", with some words on what it should do. A bare "open the
#: app" or "how do I build an app" is not a brief.
WANTED = re.compile(r"\b(?:build|make|create|write|want|need|(?:woul|')d like|develop)\b[^.!?\n]{0,60}\b(?:app|tracker|planner|logbook)\b", re.I)


def wanted(text: str) -> bool:
    return len(text.split()) >= 12 and bool(WANTED.search(text)) and not re.match(r"\s*(?:how|what|why|which|can you explain)\b", text, re.I)


def model_here() -> str:
    """The best model on this computer to read a brief with, or ""."""

    from .kosi_voice import _installed, local_model

    here = _installed()
    for start in ("qwen3:4b", "qwen3:8b", "qwen3"):
        for name in here:
            if name.startswith(start) and "cloud" not in name:
                return name
    return local_model(here)


def _write_app(plan: dict[str, Any]) -> dict[str, Any]:
    from .kosi_door import run_kos

    bare = {**plan, "parts": [{k: v for k, v in part.items() if k != "says"} for part in plan["parts"]]}
    got = run_kos(PROGRAM, "app_source", {"plan": bare}, calls=CALLS)
    if "error" in got:
        raise AppError("The app builder stopped: " + str(got["error"]))
    return got


def load(folder: Path) -> dict[str, Any]:
    import json

    try:
        record = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AppError(f"There is no readable test record in {folder.name}.") from exc
    if not isinstance(record, dict) or record.get("format") != FORMAT or record.get("kind") != KIND:
        raise AppError(f"{folder.name} does not hold an app's test record.")
    return record


def steps_of(plan: dict[str, Any]) -> list[str]:
    rules = sum(p["does"] == "rule" for p in plan["parts"])
    out = ["Kosika writes the app: " + ", ".join(t["many"] for t in plan["things"]) + f", and {len(plan['parts'])} part{'' if len(plan['parts']) == 1 else 's'} on its first page"]
    if rules:
        out.insert(0, f"Nexus writes {rules} rule{'' if rules == 1 else 's'} of its own for it")
    return out + ["The app's own tests run in both engines", "A checker that knows nothing of the builder uses the app in a real browser", "What fails is taken out, and everything is checked again"]


#: How a part looks to the person, before its title.
LOOKS_LIKE = {"list": "a list", "number": "a figure", "chart": "bars", "missed": "the days", "streak": "a figure", "spread": "a plan for each day", "timer": "a timer",
              "cards": "cards that ask you", "pick": "one picked for you", "rule": "worked out for each one"}


def met_by(row: dict[str, Any], plan: dict[str, Any]) -> str:
    """How the app will meet one wish, so that a wish that was misread is
    seen before anything is built: no check can find that out."""

    said = []
    for number in row["parts"]:
        part = plan["parts"][number - 1]
        goal = "" if not part["limit"] else ", against a goal you set" if part["limit"] == "ask" else f", against {part['limit']}"
        said.append(f"{LOOKS_LIKE[part['does']]}, “{part['title']}”{goal}")
    if row["kept"]:
        many = [next(t["many"] for t in plan["things"] if t["name"] == name) for name in dict.fromkeys(row["kept"])]
        said.append(f"you keep your {_and(many)} there yourself" if not said else f"and your page of {_and(many)}")
    return ", and ".join(said).replace(", and and ", ", and ")


def told_plan(plan: dict[str, Any], account: list[dict[str, Any]]) -> str:
    """The plan in words: what it keeps, and how each wish is met or not."""

    lines = [f"“{plan['title']}” keeps your " + _and([t["many"] for t in plan["things"]]) + ". This is how I read what you asked for:"]
    for row in account:
        if row["state"] == "said":
            continue
        words = row["words"].strip(" .,;:!?")
        words = words if len(words) <= 90 else words[:90].rsplit(" ", 1)[0] + " …"
        met = met_by(row, plan)
        if row["state"] == "cannot":
            met = "not possible: " + row["why"]
        elif row["state"] == "part":
            met = f"only in part: {met} ({row['why']})"
        lines.append(f"- “{words}”: {met}.")
    return "\n".join(lines)


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def new_record(run: str, text: str, read: dict[str, Any], model: str | None) -> dict[str, Any]:
    return {
        "format": FORMAT, "run": run, "kind": KIND, "by": "Kosi", "state": "proposed",
        "asked": {"text": text, "sha256": _sha(text.encode("utf-8"))},
        "made_with": {"builder": _sha(b"".join(_source(p) for p in BUILDER)), "checker": _sha(b"".join(_source(p) for p in CHECKER)), "model": model},
        "plan": {"told": told_plan(read["plan"], read["account"]), "steps": steps_of(read["plan"]), "account": read["account"], "app": read["plan"]},
        "answers": read.get("answers", []), "rules": {},
        "yes": None, "attempts": [], "account": [], "told": "", "times": {"proposed": round(time.time())},
    }


def propose(text: str, root: Path | None = None, ask: Any = None, tell: Callable[[str], None] = lambda _t: None) -> dict[str, Any]:
    """The plan for a brief, kept as a run that waits for a yes."""

    text = text.replace("\r\n", "\n").strip() + "\n"
    if len(text) > MOST:
        raise AppError(f"That is {len(text)} characters. I can take {MOST} for a brief.")
    if ask is None:
        model = model_here()
        if not model:
            raise AppError("I need a model on this computer to read a brief, and Ollama has none. `ollama pull qwen3:4b-instruct` gets a free one.")
        ask = app_reader.Asker(model)
    try:
        read = app_reader.read(text, ask, tell)
    except app_reader.ReadError as exc:
        raise AppError(str(exc)) from exc
    # A rule has no function until Nexus writes it; the rest must be sound.
    plain = {**read["plan"], "parts": [p for p in read["plan"]["parts"] if p["does"] != "rule"]}
    problems = _write_app(plain)["problems"]
    if problems:
        raise AppError("I read your brief, but the plan does not hold together: " + "; ".join(problems[:3]) + ".")
    run = time.strftime("app-%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    folder = (root or apps()) / run
    folder.mkdir(parents=True)
    (folder / "brief.txt").write_text(text, encoding="utf-8", newline="\n")
    record = new_record(run, text, {**read, "answers": getattr(ask, "asked", [])}, getattr(ask, "model", None))
    _save(folder, record)
    return record


# ------------------------------------------------------------------ building

def _tested(file: Path) -> list[dict[str, Any]]:
    """The app's own tests, in both engines."""

    from .engines import get

    out = []
    for name in ("go", "python"):
        command = [*(get(name).command() or ["kosika-native"]), "test", str(file)]
        try:
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, cwd=HERE.parent, check=False)  # noqa: S603
            said = done.stdout + done.stderr
            count = re.search(r"(\d+) passed, (\d+) failed", said)
            passed = done.returncode == 0 and count is not None and count[2] == "0" and count[1] != "0"
            saw = f"{count[1]} passed, {count[2]} failed" if count else said.strip()[-200:]
        except (OSError, subprocess.TimeoutExpired) as exc:
            passed, saw = False, f"it did not finish: {type(exc).__name__}"
        out.append({"id": f"tests {name}", "for": 0, "what": f"The app's own tests pass in the {'Go' if name == 'go' else 'Python'} engine", "passed": passed, "saw": saw})
    return out


def _page(file: Path, page: Path) -> None:
    from .engines import get
    from .play import browser_engine

    done = subprocess.run([*(get("go").command() or ["kosika-native"]), "play", str(file), "--save", str(page), "--engine-folder", str(browser_engine())],  # noqa: S603
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
    if done.returncode or not page.is_file():
        raise AppError("The app's page could not be written: " + (done.stderr or done.stdout).strip()[-300:])


def accounted(account: list[dict[str, Any]], parts: list[dict[str, Any]], left_out: dict[int, str], checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What became of each wish: which parts answer it, and whether the
    checks of those parts, and of the things they are made of, passed."""

    rows = []
    for row in account:
        mine = [n for n in row["parts"] if n not in left_out]
        gone = [left_out[n] for n in row["parts"] if n in left_out]
        state, why = row["state"], row["why"]
        if gone:
            state, why = ("part" if mine or row["kept"] else "failed"), gone[0]
        names = {parts[n - 1]["title"] for n in mine}
        found = [c for c in checks if c.get("part") in names or c["id"] in {f"keeps {k}" for k in row["kept"]}]
        rows.append({**row, "state": state, "why": why, "checks": [c["id"] for c in found],
                     "checked": "none" if not found else "passed" if all(c["passed"] for c in found) else "failed"})
    return rows


def summed_up(rows: list[dict[str, Any]]) -> str:
    asked = [r for r in rows if r["state"] != "said"]
    done = [r for r in asked if r["state"] == "built" and r["checked"] == "passed"]
    told = f"Of the {len(asked)} things you asked for, {len(done)} are built the way the plan says, and checked."
    for state, say in (("part", "In part"), ("cannot", "Not possible"), ("failed", "Left out, because it failed")):
        for r in asked:
            if r["state"] == state:
                told += f" {say}: “{r['words'].strip(' .,;:!?')}” ({r['why']})."
    return told


def _attempts(folder: Path, record: dict[str, Any], rules: dict[str, Any], tell: Callable[[str], None]) -> None:
    """Write, test, judge; and once take out what failed and do it again."""

    from .app_check import judge

    whole = record["plan"]["app"]
    left_out: dict[int, str] = {}
    parts = []
    for number, part in enumerate(whole["parts"], 1):
        if part["does"] == "rule":
            made = rules.get(str(number)) or {"code": "", "why": "nobody wrote it"}
            if not made["code"]:
                left_out[number] = "Nexus could not write its rule"
                continue
            part = {**part, "code": made["code"]}
        parts.append((number, part))
    for turn in (1, 2):
        for name in ("app.kos", "app.html", "home.png"):
            if (folder / name).exists():
                (folder / "first-try").mkdir(exist_ok=True)
                os.replace(folder / name, folder / "first-try" / name)
        tell("Kosika writes the app" if turn == 1 else "Kosika writes it again without what failed")
        attempt: dict[str, Any] = {"number": turn, "mend": [{"after": f"part {n}", "does": f"take out “{whole['parts'][n - 1]['title']}”: {why}"} for n, why in left_out.items()], "files": [], "checks": []}
        record["attempts"].append(attempt)
        got = _write_app({**whole, "parts": [_renamed(p, at) for at, (_n, p) in enumerate(parts, 1)]})
        if got["problems"]:
            raise AppError("The plan does not hold together: " + "; ".join(got["problems"][:3]))
        (folder / "app.kos").write_text(got["source"], encoding="utf-8", newline="\n")
        attempt["files"] = [{"path": "app.kos", "sha256": _sha(got["source"].encode("utf-8")), "bytes": len(got["source"].encode("utf-8"))}]
        tell("Its own tests run in both engines")
        checks = _tested(folder / "app.kos")
        _page(folder / "app.kos", folder / "app.html")
        tell("The checker uses it in a real browser")
        try:
            checks += judge(folder / "app.html", got["plan"], folder / "browser", folder / "home.png")
        except page_browser.BrowserError as exc:
            attempt["checks"] = checks
            record["state"], record["told"] = "unchecked", f"The app is built but nobody has used it: {exc}."
            record["account"] = accounted(record["plan"]["account"], whole["parts"], left_out, checks)
            return
        for check in checks:
            found = re.match(r"(?:part|use) (\d+)", check["id"])
            if found:
                check["part"] = parts[int(found[1]) - 1][1]["title"]
        attempt["checks"] = checks
        record["account"] = accounted(record["plan"]["account"], whole["parts"], left_out, checks)
        failed = [c for c in checks if not c["passed"]]
        if not failed:
            record["state"] = "passed"
            record["told"] = f"All {len(checks)} checks passed" + (" once what failed was taken out: " + "; ".join(m["does"].removeprefix("take out ") for m in attempt["mend"]) if attempt["mend"] else " the first time") + "."
            return
        bad = {c["part"] for c in failed if "part" in c}
        if turn == 2 or any("part" not in c for c in failed):
            record["state"] = "failed"
            record["told"] = f"{len(failed)} of {len(checks)} checks failed: " + "; ".join(f"{c['what']} ({c['saw']})" for c in failed[:5]) + "."
            return
        for number, part in parts:
            if part["title"] in bad:
                left_out[number] = next(c["saw"] for c in failed if c.get("part") == part["title"])[:160]
        parts = [(n, p) for n, p in parts if n not in left_out]


def _renamed(part: dict[str, Any], at: int) -> dict[str, Any]:
    """A rule's function carries the number its part has in the app."""

    return {**part, "code": re.sub(r"\brule_\d+\b", f"rule_{at}", part["code"])} if part["does"] == "rule" else part


def build(run: str, root: Path | None = None, yes: str = "your yes on Kosi's card", tell: Callable[[str], None] = lambda _t: None, ask: Any = None) -> dict[str, Any]:
    """Do what the plan said, once: two yeses never build it twice."""

    folder = _folder(run, root)
    record = load(folder)
    try:
        (folder / "started").touch(exist_ok=False)
    except FileExistsError as exc:
        raise AppError(f"That run was already started ({record['state']}). Ask again for a new one.") from exc
    if record["state"] != "proposed":
        raise AppError(f"That run is not waiting ({record['state']}).")
    record["state"], record["yes"] = "building", yes
    record["times"]["started"] = round(time.time())
    _save(folder, record)
    try:
        things = {t["name"]: t for t in record["plan"]["app"]["things"]}
        for number, part in enumerate(record["plan"]["app"]["parts"], 1):
            if part["does"] == "rule":
                record["rules"][str(number)] = app_nexus.write(part, number, things[part["thing"]], ask or app_reader.Asker(record["made_with"]["model"] or model_here()), tell)
        _attempts(folder, record, record["rules"], tell)
    except Exception as exc:
        record["state"], record["told"] = "failed", f"It stopped: {str(exc)[:300]}"
        if not isinstance(exc, AppError):
            raise
    finally:
        if record["state"] == "building":
            record["state"], record["told"] = "failed", "It was stopped before it finished."
        record["times"]["ended"] = round(time.time())
        _save(folder, record)
    return record


def _folder(run: str, root: Path | None = None) -> Path:
    place = root or apps()
    if not isinstance(run, str) or Path(run).name != run or not run.startswith("app-") or not (place / run).is_dir():
        raise AppError("There is no app run with that name.")
    return place / run


def waiting(root: Path | None = None) -> set[str]:
    place, found = root or apps(), set()
    for folder in place.glob("app-*"):
        try:
            if not (folder / "started").exists() and load(folder)["state"] == "proposed":
                found.add(folder.name)
        except AppError:
            continue
    return found


def _compared(record: dict[str, Any]) -> dict[str, Any]:
    return {"how many tries": len(record["attempts"]), "the program": [a["files"] for a in record["attempts"]], "the mend": [a["mend"] for a in record["attempts"]],
            "the check results": [a["checks"] for a in record["attempts"]], "how it ended": record["state"], "the account of the brief": record["account"]}


def replay(record: dict[str, Any], folder: Path, tell: Callable[[str], None] = lambda _t: None) -> dict[str, Any]:
    """Build and check the recorded plan again in a new folder. No model is
    asked: a model may answer differently each time, so what it said (the plan
    and Nexus's functions) is part of the record."""

    if record.get("state") not in ("passed", "failed") or not record.get("attempts"):
        raise AppError(f"Only a finished run can be replayed; this one is {record.get('state')}.")
    if _sha(record["asked"]["text"].encode("utf-8")) != record["asked"]["sha256"]:
        raise AppError("The brief in the record is not the one that was built from: its fingerprint differs.")
    if folder.exists() and any(folder.iterdir()):
        raise AppError(f"{folder} is not empty. Replay needs a new folder.")
    folder.mkdir(parents=True, exist_ok=True)
    again = new_record(str(record["run"]), record["asked"]["text"], {"plan": record["plan"]["app"], "account": record["plan"]["account"]}, record["made_with"]["model"])
    again["yes"], again["rules"] = record["yes"], record["rules"]
    _attempts(folder, again, record["rules"], tell)
    again["times"]["ended"] = round(time.time())
    _save(folder, again)
    one, two = _compared(record), _compared(again)
    differs = [name for name in one if one[name] != two[name]]
    changed = [part for part in ("builder", "checker") if record["made_with"][part] != again["made_with"][part]]
    told = "The replay came out the same: " + ", ".join(one) + "." if not differs else "The replay came out different in: " + ", ".join(differs) + "."
    if changed:
        told += f" The {' and the '.join(changed)} changed since the first run."
    return {"same": not differs, "differs": differs, "changed": changed, "told": told, "state": again["state"], "folder": str(folder)}


def export(folder: Path, to: Path) -> None:
    shutil.copytree(folder, to, ignore=shutil.ignore_patterns("browser", "started"))


# ------------------------------------------------------------- in Kosi's chat

def answer(text: str, steps: list[dict[str, Any]], emit: Any = None) -> dict[str, Any]:
    """Kosi's answer to a brief for an app: the plan in words and one card.
    Reading takes a small model some minutes, so each wish is told as a step."""

    from .kosi_door import _say_plan, _step

    plan = {"tools": ["App builder"], "steps": ["1. App builder: read the brief, wish by wish"], "on": [True], "by": "word rules", "why": "you asked for an app"}
    _say_plan(emit, plan)
    began = [time.time()]

    def tell(said: str) -> None:
        steps.append(_step(said, began[0], short="Read the brief", graph="App builder"))
        began[0] = time.time()

    try:
        record = propose(text, tell=tell)
    except AppError as exc:
        return {"plan": plan, "tool": "App builder", "chat": {"text": str(exc), "by": "words"}, "steps": steps}
    plan = {**plan, "steps": [f"{i}. {s}" for i, s in enumerate(record["plan"]["steps"], 1)]}
    _say_plan(emit, plan)
    return {"plan": plan, "tool": "App builder", "chat": {"text": record["plan"]["told"] + "\n\nShall I build it?", "by": f"{record['made_with']['model']} read your brief"},
            "actions": [{"label": "Build the app", "action": "app.build", "params": {"run": record["run"]}}], "steps": steps}


def result(record: dict[str, Any], root: Path | None = None) -> dict[str, Any]:
    folder = _folder(record["run"], root)
    word = {"passed": "Your app is ready.", "unchecked": "Your app is built, but not checked.", "failed": "The app did not pass, so don't rely on it yet."}[record["state"]]
    return {"told": f"{word} {record['told']} {summed_up(record.get('account', []))} Open {folder / 'app.html'}. The test record is {folder / 'record.json'}.",
            "state": record["state"], "run": record["run"], "app": str(folder / "app.html"), "record": str(folder / "record.json")}


def build_action() -> Any:
    """The gate's card for one waiting run."""

    from .kosi_gate import Action, GateError

    def one(value: Any) -> str:
        if not isinstance(value, str) or value not in waiting():
            raise GateError("That app is not waiting for a yes.")
        return value

    def ask(params: dict[str, Any]) -> str:
        record = load(_folder(params["run"]))
        return (f"Build “{record['plan']['app']['title']}”? It is written in its own new folder on this computer, tested in both engines, and used in a hidden "
                "browser with no internet to check it. What fails is taken out, once. Nothing is published.")

    return Action("app.build", "Build the app", {"run": one}, run=lambda p: result(build(p["run"])), describe=ask)


# ------------------------------------------------------------- command line

def command(args: Any) -> int:
    """`kosika app-from-brief plan|build|replay`."""

    try:
        if args.app_command == "replay":
            source = args.record if args.record.is_dir() else args.record.parent
            told = replay(load(source), args.out, tell=print)
            print(told["told"])
            return 0 if told["same"] else 1
        text = args.brief.read_text(encoding="utf-8")
        ask = app_reader.Asker(args.model) if args.model else None
        record = propose(text, args.out, ask=ask, tell=print)
        print("\n" + record["plan"]["told"] + "\n")
        for number, step in enumerate(record["plan"]["steps"], 1):
            print(f"{number}. {step}")
        if args.app_command == "plan":
            return 0
        if not args.yes and input("Build it? Type yes: ").strip().lower() != "yes":
            print("Not built.")
            return 1
        record = build(record["run"], args.out, yes="--yes on the command line" if args.yes else "yes typed on the command line", tell=print, ask=ask)
        for attempt in record["attempts"]:
            for mend in attempt["mend"]:
                print(f"Mended after {mend['after']}: {mend['does']}")
            for check in attempt["checks"]:
                print(f"{'PASS' if check['passed'] else 'FAIL'}  {check['what']}: {check['saw']}")
        print(result(record, args.out)["told"])
        return 0 if record["state"] == "passed" else 1
    except (OSError, UnicodeDecodeError, AppError) as exc:
        print(f"Not done: {exc}")
        return 2
