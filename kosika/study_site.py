"""Kosi builds a small offline study website from a brief, and proves it.

    propose   read the brief and write down the plan; nothing is built
    build     after your yes: write the pages in the run's own test folder,
              check them in a real browser, mend a failed check once, check
              everything again, and keep the record
    replay    from the record alone, do it all again in an empty folder and
              compare: same plan, same pages, same check results

What to build is decided in Kosika (app_assets/study_site.kos), with no
model. The judging is separate (study_check.py). A run lives in one folder:

    brief.txt     your words, exactly
    record.json   the test record (see `new_record`)
    site/         the website; open index.html
    start.png     what the start page looks like

The folder is `~/.kosika/kosi/studies/<run>`. Nothing is written anywhere
else, nothing is published, and nothing is fetched.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import time
from pathlib import Path
from typing import Any, Callable

from . import page_browser

ASSETS = Path(__file__).parent / "app_assets"
PROGRAM = ASSETS / "study_site.kos"
SHARED = (ASSETS / "study" / "site.css", ASSETS / "study" / "site.js")
CHECKER = (Path(__file__).parent / "study_check.py", Path(__file__).parent / "page_browser.py")
CALLS = 1_000_000
MOST = 60_000  # characters of brief and notes together
FORMAT = "kosika.run/1"

#: What a second build does differently when a check has failed.
MENDS = {"quiz": ("more-questions", "ask in more ways, so the quiz is long enough"),
         "readable": ("deeper-colour", "write words in a deeper shade of the colour"),
         "fits": ("break-words", "let long words break at the edge of the screen")}


class StudyError(ValueError):
    """The study site could not be made. The message is safe to show."""


def studies() -> Path:
    from .kosi_door import kosi_home

    return kosi_home() / "studies"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _source(path: Path) -> bytes:
    """A source file's bytes with one kind of line ending, so that a Windows
    copy counts as the same program."""

    return path.read_bytes().replace(b"\r\n", b"\n")


def _kos(workflow: str, inputs: dict[str, Any]) -> dict[str, Any]:
    from .kosi_door import run_kos

    got = run_kos(PROGRAM, workflow, inputs, calls=CALLS)
    if "error" in got:
        raise StudyError("The site builder stopped: " + str(got["error"]))
    return got


def wanted(text: str) -> bool:
    """Whether an ask is for a study website. The quick look first: most asks
    are not, and those cost nothing."""

    low = text.lower()
    if "site" not in low and "web page" not in low and "webpage" not in low:
        return False
    try:
        return bool(_kos("study_wanted", {"a": {"text": text[:MOST]}}).get("yes"))
    except StudyError:
        return False


def _save(folder: Path, record: dict[str, Any]) -> None:
    fresh = folder / "record.json.new"
    fresh.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(fresh, folder / "record.json")


def load(folder: Path) -> dict[str, Any]:
    try:
        record = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StudyError(f"There is no readable test record in {folder.name}.") from exc
    if not isinstance(record, dict) or record.get("format") != FORMAT or record.get("kind") != "study-site":
        raise StudyError(f"{folder.name} does not hold a study site's test record.")
    return record


def new_record(run: str, text: str, plan: dict[str, Any]) -> dict[str, Any]:
    """The record of one run. Nothing in it is about study sites alone except
    `kind`, `plan.read` and the checks, so another helper's run can use the
    same shape: who does it, what was asked, the plan, the yes, each attempt
    with its files and checks, and how it ended. `state` moves one way only:
    proposed, building, then passed, failed or unchecked. A run is started
    once, whoever opens the record."""

    return {
        "format": FORMAT, "run": run, "kind": "study-site", "by": "Kosi", "state": "proposed",
        "asked": {"text": text, "sha256": _sha(text.encode("utf-8"))},
        "made_with": {"builder": _sha(b"".join(_source(p) for p in (PROGRAM, *SHARED))), "checker": _sha(b"".join(_source(p) for p in CHECKER)), "model": None},
        "plan": {"told": plan["told"], "steps": plan["steps"], "account": plan["account"], "read": plan["read"]},
        "yes": None, "attempts": [], "account": [], "told": "", "times": {"proposed": round(time.time())},
    }


def propose(text: str, root: Path | None = None) -> dict[str, Any]:
    """The plan for a brief, kept as a run that waits for a yes. Raises
    StudyError, in words for the person, when no site can be planned."""

    text = text.replace("\r\n", "\n").strip() + "\n"
    if len(text) > MOST:
        raise StudyError(f"That is {len(text)} characters. I can take {MOST} for the brief and notes together.")
    plan = _kos("study_plan", {"a": {"text": text}})
    if plan["read"]["problem"]:
        raise StudyError(str(plan["read"]["problem"]))
    run = time.strftime("study-%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    folder = (root or studies()) / run
    folder.mkdir(parents=True)
    (folder / "brief.txt").write_text(text, encoding="utf-8", newline="\n")
    record = new_record(run, text, plan)
    _save(folder, record)
    return record


def _write(site: Path, text: str, mend: list[str]) -> list[dict[str, Any]]:
    """The pages, in a folder that must be new. Returns what was written."""

    made = _kos("study_build", {"b": {"text": text, "mend": mend}})["files"]
    if not made:
        raise StudyError("The builder made no pages.")
    site.mkdir()
    files = [(str(f["path"]), str(f["text"]).encode("utf-8")) for f in made] + [(p.name, _source(p)) for p in SHARED]
    for name, data in files:
        if Path(name).name != name:
            raise StudyError(f"The builder named a file outside the folder: {name}")
        (site / name).write_bytes(data)
    return [{"path": name, "sha256": _sha(data), "bytes": len(data)} for name, data in files]


def accounted(account: list[dict[str, Any]], checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The plan's account of the brief again, now with what the checks found
    for each part. checked is passed, failed, or none where no check can say."""

    rows = []
    for row in account:
        found = [c for c in checks if c["for"] in row["kinds"]]
        rows.append({**row, "checks": [c["id"] for c in found], "checked": "none" if not found else "passed" if all(c["passed"] for c in found) else "failed"})
    return rows


def summed_up(rows: list[dict[str, Any]]) -> str:
    """The account in one breath, with each part that was not built named."""

    asked = [r for r in rows if r["state"] != "said"]
    done = [r for r in asked if r["state"] in ("built", "left out") and r["checked"] == "passed"]
    told = f"Of the {len(asked)} parts of your ask, {len(done)} are done and checked."
    for state, say in (("part", "Done in part"), ("cannot", "Can't do"), ("unclear", "Not understood, so not built"), ("yours", "For you to judge")):
        named = [f"“{r['words'].strip(' .,;:!?')}”" for r in asked if r["state"] == state]
        if named:
            told += f" {say}: " + "; ".join(named) + "."
    return told


def _attempts(folder: Path, record: dict[str, Any], tell: Callable[[str], None]) -> None:
    """Build, check, and once mend and check again. Fills record in place."""

    from .study_check import judge

    text, read = record["asked"]["text"], record["plan"]["read"]
    mend: list[str] = []
    for number in (1, 2):
        site = folder / "site"
        if site.exists():
            os.replace(site, folder / "first-try")
        tell("Writing the pages" if number == 1 else "Writing them again, mended")
        attempt: dict[str, Any] = {"number": number, "mend": [{"after": k, "does": MENDS[k][1]} for k in MENDS if MENDS[k][0] in mend],
                                   "files": _write(site, text, mend), "checks": []}
        record["attempts"].append(attempt)
        tell("Checking them in a real browser")
        try:
            attempt["checks"] = judge(site, text, read, folder / "browser", folder / "start.png", plan=record["plan"])
        except page_browser.BrowserError as exc:
            record["state"], record["told"] = "unchecked", f"The site is built but nobody has checked it: {exc}."
            return
        finally:
            record["account"] = accounted(record["plan"]["account"], attempt["checks"])
        failed = [c for c in attempt["checks"] if not c["passed"]]
        if not failed:
            total = len(attempt["checks"])
            record["state"] = "passed"
            record["told"] = f"All {total} checks passed" + (" after one mend: " + "; ".join(m["does"] for m in attempt["mend"]) if attempt["mend"] else " the first time") + "."
            return
        can = [MENDS[c["id"]][0] for c in failed if c["id"] in MENDS]
        if number == 2 or not can:
            record["state"] = "failed"
            record["told"] = f"{len(failed)} of {len(attempt['checks'])} checks failed" + (" after one mend" if number == 2 else "") + ": " + "; ".join(f"{c['what']} ({c['saw']})" for c in failed) + "."
            return
        mend = can


def build(run: str, root: Path | None = None, yes: str = "your yes on Kosi's card", tell: Callable[[str], None] = lambda _t: None) -> dict[str, Any]:
    """Do what the plan said, once. Raises StudyError when the run is not
    waiting, so two yeses, or two devices, never build it twice."""

    folder = _folder(run, root)
    record = load(folder)
    try:
        (folder / "started").touch(exist_ok=False)
    except FileExistsError as exc:
        raise StudyError(f"That run was already started ({record['state']}). Ask again for a new one.") from exc
    if record["state"] != "proposed":
        raise StudyError(f"That run is not waiting ({record['state']}).")
    record["state"], record["yes"] = "building", yes
    record["times"]["started"] = round(time.time())
    _save(folder, record)
    try:
        _attempts(folder, record, tell)
    except Exception as exc:
        record["state"], record["told"] = "failed", f"It stopped: {str(exc)[:300]}"
        if not isinstance(exc, StudyError):
            raise
    finally:
        if record["state"] == "building":
            record["state"], record["told"] = "failed", "It was stopped before it finished."
        record["times"]["ended"] = round(time.time())
        _save(folder, record)
    return record


def _folder(run: str, root: Path | None = None) -> Path:
    place = root or studies()
    if not isinstance(run, str) or Path(run).name != run or not run.startswith("study-") or not (place / run).is_dir():
        raise StudyError("There is no study site run with that name.")
    return place / run


def waiting(root: Path | None = None) -> set[str]:
    """The runs that wait for a yes."""

    place, found = root or studies(), set()
    for folder in place.glob("study-*"):
        try:
            if not (folder / "started").exists() and load(folder)["state"] == "proposed":
                found.add(folder.name)
        except StudyError:
            continue
    return found


def _compared(record: dict[str, Any]) -> dict[str, Any]:
    """The parts of a record that must come out the same every time."""

    return {"the plan": record["plan"], "how many tries": len(record["attempts"]),
            "the pages": [a["files"] for a in record["attempts"]],
            "the mend": [a["mend"] for a in record["attempts"]],
            "the check results": [a["checks"] for a in record["attempts"]], "how it ended": record["state"], "the account of the brief": record.get("account", [])}


def replay(record: dict[str, Any], folder: Path, tell: Callable[[str], None] = lambda _t: None) -> dict[str, Any]:
    """The whole run again from the brief in its record, in a new folder.
    Only the brief and the yes are taken from the record."""

    if record.get("state") not in ("passed", "failed"):
        raise StudyError(f"Only a finished run can be replayed; this one is {record.get('state')}.")
    text = record["asked"]["text"]
    if _sha(text.encode("utf-8")) != record["asked"]["sha256"]:
        raise StudyError("The brief in the record is not the one that was built from: its fingerprint differs.")
    if folder.exists() and any(folder.iterdir()):
        raise StudyError(f"{folder} is not empty. Replay needs a new folder.")
    folder.mkdir(parents=True, exist_ok=True)
    again = new_record(str(record["run"]), text, _kos("study_plan", {"a": {"text": text}}))
    again["yes"] = record["yes"]
    _attempts(folder, again, tell)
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
    """Copy a finished run (site, record, brief, picture) to a new folder."""

    shutil.copytree(folder, to, ignore=shutil.ignore_patterns("browser", "started"))


# ------------------------------------------------------------- in Kosi's chat

def answer(text: str, steps: list[dict[str, Any]], emit: Any = None) -> dict[str, Any]:
    """Kosi's answer to an ask for a study website: the plan in words and one
    card. Nothing is built before the yes."""

    from .kosi_door import _say_plan, _step

    began = time.time()
    plan = {"tools": ["Study site"], "steps": ["1. Study site: read the brief"], "on": [True], "by": "word rules", "why": "you asked for a study website"}
    try:
        record = propose(text)
    except StudyError as exc:
        _say_plan(emit, plan)
        steps.append(_step("study_site.kos read the brief and can't plan a site from it yet", began, short="Read the brief", graph="Study site"))
        return {"plan": plan, "tool": "Study site", "chat": {"text": str(exc), "by": "words"}, "steps": steps}
    plan["steps"] = [f"{i}. {s}" for i, s in enumerate(record["plan"]["steps"], 1)]
    _say_plan(emit, plan)
    read = record["plan"]["read"]
    steps.append(_step(f"study_site.kos read {len(read['facts'])} facts and {len(read['wishes'])} wishes, and planned the site; nothing is built yet", began, short="Plan the site", graph="Study site"))
    return {"plan": plan, "tool": "Study site", "chat": {"text": record["plan"]["told"] + "\n\nShall I build it?", "by": "words"},
            "actions": [{"label": "Build the study site", "action": "site.build", "params": {"run": record["run"]}}], "steps": steps}


def result(record: dict[str, Any], root: Path | None = None) -> dict[str, Any]:
    folder = _folder(record["run"], root)
    word = {"passed": "Your study site is ready.", "unchecked": "Your study site is built, but not checked.", "failed": "The study site did not pass, so don't rely on it yet."}[record["state"]]
    return {"told": f"{word} {record['told']} {summed_up(record.get('account', []))} Open {folder / 'site' / 'index.html'}. The test record is {folder / 'record.json'}.",
            "state": record["state"], "run": record["run"], "site": str(folder / "site" / "index.html"), "record": str(folder / "record.json")}


def build_action() -> Any:
    """The gate's card for one waiting run."""

    from .kosi_gate import Action, GateError

    def one(value: Any) -> str:
        if not isinstance(value, str) or value not in waiting():
            raise GateError("That study site is not waiting for a yes.")
        return value

    def ask(params: dict[str, Any]) -> str:
        record = load(_folder(params["run"]))
        return (f"Build the study site “{record['plan']['read']['title']}”? It is written in its own new folder on this computer, "
                "opened in a hidden browser with no internet to check it, and mended once if a check fails. Nothing is published.")

    return Action("site.build", "Build the study site", {"run": one}, run=lambda p: result(build(p["run"])), describe=ask)


# ------------------------------------------------------------ command line

def command(args: Any) -> int:
    """`kosika study-site plan|build|replay`."""

    try:
        if args.study_command == "replay":
            source = args.record if args.record.is_dir() else args.record.parent
            told = replay(load(source), args.out, tell=print)
            print(told["told"])
            return 0 if told["same"] else 1
        text = args.brief.read_text(encoding="utf-8")
        if args.study_command == "plan":
            plan = _kos("study_plan", {"a": {"text": text}})
            print(plan["told"])
            for number, step in enumerate(plan["steps"], 1):
                print(f"{number}. {step}")
            return 0 if not plan["read"]["problem"] else 1
        record = propose(text, args.out)
        print(record["plan"]["told"])
        if not args.yes and input("Build it? Type yes: ").strip().lower() != "yes":
            print("Not built.")
            return 1
        record = build(record["run"], args.out, yes="--yes on the command line" if args.yes else "yes typed on the command line", tell=print)
        for attempt in record["attempts"]:
            for mend in attempt["mend"]:
                print(f"Mended after the check {mend['after']!r}: {mend['does']}")
            for check in attempt["checks"]:
                print(f"{'PASS' if check['passed'] else 'FAIL'}  {check['what']}: {check['saw']}")
        print(result(record, args.out)["told"])
        return 0 if record["state"] == "passed" else 1
    except (OSError, UnicodeDecodeError, StudyError) as exc:
        print(f"Not done: {exc}")
        return 2
