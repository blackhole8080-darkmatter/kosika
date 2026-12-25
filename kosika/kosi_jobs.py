"""Kosi as the manager: which standing jobs the agents have, your one yes to
each, what they did, and one summary of it (kosika/app_assets/kosi_jobs.kos).

    offer("nexus-improves", who="Nexus", does="...", may=["read_web", ...])
    allowed("nexus-improves", "push_branch")   -> {"ok": bool, "why": text}
    report("nexus-improves", key="round-1", did="...", proof="...")
    summary("2026-12-24")                      -> {"text", "short", ...}

One yes covers a job until you stop it, and only for the exact terms on its
card. Change the terms and the yes no longer counts. A job may only name
steps from STEPS. Merging (but for BY_FILE, which only a merged file gives), deleting, paying, posting, signing in and keys
are not steps, so no job can be given them; those keep asking each time.

The yes is given on a card of the approval gate (kosi_gate.py), or, for a
job that runs on GitHub while this computer sleeps, by the file you merged
(MERGED). That file is read as it stands on the main branch, never from the
working folder, so a program that edits its own copy gives itself nothing.

This says whether a step is covered. It cannot stop a program that never
asks: each agent's own limits (sites, folders, tools) still do that.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

JOBS_KOS = Path(__file__).parent / "app_assets" / "kosi_jobs.kos"
CALLS = 20_000

#: Every step a standing job may be given, in the words its card uses.
STEPS = {
    "read_web": "read public web pages",
    "write_code": "write code in its own copy",
    "run_tests": "run tests",
    "push_branch": "push its work to its own branch on GitHub",
    "merge_own": "merge its own files into Kosika once every check passes",
    "open_pr": "open a pull request for you to review",
    "send_summary": "send you a summary",
}
NEVER = "It may not merge, delete, pay, post, sign in or use keys."

#: Jobs whose yes is a file you merged: job -> (branch, file in the repo).
MERGED = {"nexus-improves": ("origin/studio", "nexus/permission.json")}
#: Steps only a merged file can give, never a card.
BY_FILE = ("merge_own",)

STATES = ("done", "found", "stuck")
MOST_LETTERS = 800
MOST_NEEDS = 5
MOST_SHOWN = 60  # reports in one summary

_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,48}")
_KEYLIKE = re.compile(r"(gsk_|ghp_|gho_|ghs_|github_pat_|sk-|KGAT_|AKIA)[A-Za-z0-9_-]{8,}|-----BEGIN")
_lock = threading.Lock()


def folder() -> Path:
    from .kosi_door import kosi_home

    return kosi_home() / "jobs"


def _words(value: Any, most: int, name: str) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > most:
        raise ValueError(f"{name} is longer than {most} letters")
    if _KEYLIKE.search(text):
        raise ValueError(f"{name} holds something that looks like a key")
    return text


def _read(path: Path) -> dict[str, Any]:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.new")
    fresh.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(fresh, path)


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _moment(when: str) -> str:
    """This computer's time of a moment told as ISO, or now."""

    if not when:
        return _now()
    # Python 3.10 does not read the Z that others write for +00:00
    told = dt.datetime.fromisoformat(re.sub(r"Z$", "+00:00", when)).astimezone()
    if told > dt.datetime.now().astimezone() + dt.timedelta(minutes=5):
        raise ValueError("when is ahead of now")
    return told.replace(tzinfo=None).isoformat(timespec="seconds")


def digest(terms: dict[str, Any]) -> str:
    said = json.dumps({k: terms.get(k) for k in ("id", "who", "does", "may", "every")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(said.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- the jobs


def offer(job: str, *, who: str, does: str, may: list[str], every: str = "day") -> dict[str, Any]:
    """Put a standing job on the board. Nothing is allowed by this: it waits
    for your yes. Offering the same terms again changes nothing."""

    try:
        if not isinstance(job, str) or not _ID.fullmatch(job):
            raise ValueError("a job's id is small letters, digits and -")
        steps = sorted(set(may)) if isinstance(may, (list, tuple)) and all(isinstance(m, str) for m in may) else []
        wrong = [m for m in steps if m not in STEPS or (m in BY_FILE and job not in MERGED)]
        if wrong or not steps:
            raise ValueError("a job may only be given: " + ", ".join(m for m in STEPS if m not in BY_FILE or job in MERGED) + (f" (not {', '.join(wrong)})" if wrong else ""))
        terms = {"id": job, "who": _words(who, 40, "who"), "does": _words(does, 300, "does"), "may": steps, "every": _words(every, 40, "every")}
        if not terms["who"] or not terms["does"]:
            raise ValueError("a job needs who does it and what it does")
    except ValueError as exc:
        return {"ok": False, "why": str(exc)}
    path = folder() / f"{job}.offer.json"
    if digest(_read(path)) != digest(terms):
        _write(path, {**terms, "offered": _now()})
    return {"ok": True, "state": standing(job)["state"]}


def _merged(job: str) -> dict[str, Any] | None:
    """The yes you merged for this job, or None when there is none."""

    from .agents_home import KOSIKA_HOME

    branch, name = MERGED[job]
    try:
        made = subprocess.run(["git", "show", f"{branch}:{name}"], cwd=KOSIKA_HOME, capture_output=True, text=True, encoding="utf-8", timeout=10)
        got = json.loads(made.stdout) if made.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    may = got.get("may") if isinstance(got, dict) else None
    if not isinstance(may, list) or got.get("job") != job or got.get("given") is not True or not may or any(not isinstance(m, str) or m not in STEPS for m in may):
        return None
    return got


def standing(job: str) -> dict[str, Any]:
    """Where a job stands: {"state": "missing" | "waiting" | "allowed" |
    "stopped", "terms", "why", "where", "stop"}."""

    terms = _read(folder() / f"{job}.offer.json") if isinstance(job, str) and _ID.fullmatch(job) else {}
    if terms.get("id") != job:
        return {"state": "missing", "terms": {}, "why": "no such job is on the board"}
    if job in MERGED:
        given = _merged(job)
        if given is None:
            return {"state": "waiting", "terms": terms, "where": "github", "why": "you have not merged its yes"}
        if sorted(set(given["may"])) != terms["may"]:
            return {"state": "waiting", "terms": terms, "where": "github", "why": "the job asks for other steps than the yes you merged"}
        stop = str(given.get("stop") or "")
        return {"state": "allowed", "terms": terms, "where": "github", "why": "by the yes you merged", "stop": stop if stop.startswith("https://") else ""}
    answer = _read(folder() / f"{job}.yes.json")
    if answer.get("stopped"):
        return {"state": "stopped", "terms": terms, "why": "you stopped it"}
    if not answer:
        return {"state": "waiting", "terms": terms, "why": "it waits for your yes"}
    if answer.get("digest") != digest(terms):
        return {"state": "waiting", "terms": terms, "why": "its terms changed after your yes"}
    return {"state": "allowed", "terms": terms, "why": "you said yes on " + str(answer.get("at", ""))[:10]}


def allowed(job: str, step: str) -> dict[str, Any]:
    """Whether your yes covers this step of this job, right now."""

    now = standing(job)
    if now["state"] != "allowed":
        return {"ok": False, "why": now["why"]}
    if step not in now["terms"]["may"]:
        return {"ok": False, "why": f"your yes does not cover {STEPS.get(step, str(step)[:40])}"}
    return {"ok": True, "why": now["why"]}


def jobs() -> list[dict[str, Any]]:
    return [standing(p.name[: -len(".offer.json")]) for p in sorted(folder().glob("*.offer.json"))]


def card_words(terms: dict[str, Any]) -> str:
    return (f"Let {terms['who']} do this job from now on, without asking each time? {terms['does']} It runs every {terms['every']}. It may "
            + ", ".join(STEPS[m] for m in terms["may"]) + f". {NEVER} You can stop it at any time.")


def gate_actions() -> list[Any]:
    """The two cards about a job: your one yes to its exact terms, and stop."""

    from .kosi_gate import Action, GateError

    def here(state: str) -> Callable[[Any], str]:
        def check(value: Any) -> str:
            if not isinstance(value, str) or value in MERGED or standing(value)["state"] not in state.split():
                raise GateError("That job is not one you can answer here now.")
            return value
        return check

    def terms_of(p: dict[str, Any]) -> dict[str, Any]:
        terms = standing(p["job"])["terms"]
        if not terms or digest(terms) != p["terms"]:
            raise GateError("The job's terms changed after the card was made, so nothing was allowed. Open Jobs again.")
        return terms

    def seal(value: Any) -> str:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{16}", value):
            raise GateError("The card must name the job's exact terms.")
        return value

    def allow(p: dict[str, Any]) -> dict[str, Any]:
        terms = terms_of(p)
        _write(folder() / f"{p['job']}.yes.json", {"job": p["job"], "digest": digest(terms), "at": _now()})
        return {"told": f"{terms['who']} may do this job from now on. Stop it from Jobs at any time."}

    def stop(p: dict[str, Any]) -> dict[str, Any]:
        _write(folder() / f"{p['job']}.yes.json", {"job": p["job"], "stopped": True, "at": _now()})
        return {"told": "Stopped. It does nothing more until you allow it again."}

    return [
        Action("job.allow", "Allow this job", {"job": here("waiting stopped"), "terms": seal}, run=allow,
               describe=lambda p: card_words(terms_of(p)), touches=("the web and GitHub, only as its steps say",)),
        Action("job.stop", "Stop this job", {"job": here("allowed")}, run=stop,
               describe=lambda p: f"Stop this job of {standing(p['job'])['terms']['who']}? It does nothing more until you allow it again."),
    ]


# -------------------------------------------------------------- the reports


def _reports() -> list[dict[str, Any]]:
    try:
        lines = (folder() / "reports.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:  # a line cut short when the computer stopped
            continue
        if isinstance(row, dict) and row.get("job"):
            rows.append(row)
    return rows


def reported(job: str, key: str) -> bool:
    return any(r["job"] == job and r.get("key") == key for r in _reports())


def report(job: str, *, key: str, did: str, state: str = "done", proof: str = "", link: str = "", needs: list[str] | None = None,
           when: str = "") -> dict[str, Any]:
    """What an agent did, counted once per key. Never raises, so a report
    cannot stop the work it is about. Without proof it is told as not checked.
    `when` is for work done earlier than it is told: a moment, ISO, not ahead."""

    try:
        now = standing(job)
        if now["state"] == "missing":
            raise ValueError(now["why"])
        if state not in STATES:
            raise ValueError("state is one of: " + ", ".join(STATES))
        wants = list(needs or [])
        if len(wants) > MOST_NEEDS:
            raise ValueError(f"at most {MOST_NEEDS} things may need you in one report")
        if link and not re.fullmatch(r"https://[^\s<>\"]{3,300}", str(link)):
            raise ValueError("a link starts with https://")
        row = {"job": job, "who": now["terms"]["who"], "key": _words(key, 80, "key"), "did": _words(did, MOST_LETTERS, "did"), "state": state,
               "proof": _words(proof, 200, "proof"), "link": str(link), "needs": [n for n in (_words(w, 200, "needs") for w in wants) if n],
               "allowed": now["state"] == "allowed", "at": _moment(when)}
        if not row["key"] or not row["did"]:
            raise ValueError("a report needs a key and what was done")
        with _lock:
            if any(r["job"] == job and r.get("key") == row["key"] for r in _reports()):
                return {"ok": True, "again": True}
            folder().mkdir(parents=True, exist_ok=True)
            with (folder() / "reports.jsonl").open("a", encoding="utf-8") as out:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
    except (ValueError, OSError, TypeError) as exc:
        return {"ok": False, "why": str(exc)}
    _tell_the_room(row)
    return {"ok": True, "again": False}


def _tell_the_room(row: dict[str, Any]) -> None:
    """One line in the agents' room, when there is one."""

    try:
        from . import agent_room  # type: ignore[attr-defined]

        agent_room.say(row["who"], row["did"], to="Kosi", about=row["job"].replace("-", " "),
                       kind={"done": "did", "stuck": "stuck"}.get(row["state"], "says"), proof=row["proof"] or row["link"])
    except Exception:  # no room, or a full one: the board has it
        pass


# -------------------------------------------------------------- the summary


def _on_github(job: dict[str, Any]) -> str:
    return " Its yes is a file you merge on GitHub." if job.get("where") == "github" else ""


def summary(day: str | None = None, who: str = "") -> dict[str, Any]:
    """One summary across every job: {"text", "short", "needs", "count"}."""

    from .kosi_door import run_kos

    today = dt.date.today()
    day = day or today.isoformat()
    rows = [r for r in _reports() if str(r.get("at", "")).startswith(day)]
    if who:
        rows = [r for r in rows if str(r.get("who", "")).lower() == who.lower()]
    left = max(0, len(rows) - MOST_SHOWN)
    keep = ("who", "did", "state", "proof", "link", "needs", "allowed")
    waiting = [f"{j['terms']['who']}: {j['terms']['does']}{_on_github(j)}" for j in jobs() if j["state"] == "waiting"] if day == today.isoformat() else []
    name = {today.isoformat(): "today", (today - dt.timedelta(days=1)).isoformat(): "yesterday"}.get(day, "on " + day)
    got = run_kos(JOBS_KOS, "kosi_jobs_summary", {"j": {"day": day, "name": name, "who": who, "waiting": waiting,
                                                        "done": [{k: r[k] for k in keep} for r in rows[left:]]}}, calls=CALLS)
    if left and "error" not in got:
        got["text"] += f"\n\n{left} earlier report(s) are not shown."
    return got


def wish(text: str) -> dict[str, Any]:
    """Whether an ask is a question about what the agents did."""

    from .kosi_door import run_kos

    people = sorted({j["terms"]["who"] for j in jobs()} | {"Nexus"})
    return run_kos(JOBS_KOS, "kosi_jobs_wish", {"a": {"text": text, "people": people}}, calls=CALLS)


def _answer_here(job: dict[str, Any]) -> dict[str, Any] | None:
    """The card a job can be answered with in Kosi's window, if any."""

    if job.get("where") == "github":  # answered by merging, not by a card
        return None
    if job["state"] == "allowed":
        return {"label": "Stop", "action": "job.stop", "params": {"job": job["terms"]["id"]}}
    return {"label": "Allow", "action": "job.allow", "params": {"job": job["terms"]["id"], "terms": digest(job["terms"])}}


def asking() -> list[dict[str, Any]]:
    """The jobs that wait for your yes, for the briefing."""

    return [{"who": j["terms"]["who"], "does": j["terms"]["does"] + _on_github(j),
             "action": _answer_here(j)} for j in jobs() if j["state"] == "waiting"]


def panel() -> dict[str, Any]:
    """The Jobs part of Kosi's window."""

    items: list[dict[str, Any]] = []
    for job in jobs():
        terms = job["terms"]
        item: dict[str, Any] = {"title": f"{terms['who']}: {terms['does']}", "state": {"allowed": "on", "stopped": "off"}.get(job["state"], ""),
                                "detail": job["why"][:1].upper() + job["why"][1:] + ". May " + ", ".join(STEPS[m] for m in terms["may"]) + "."}
        if job.get("where") == "github":
            item["detail"] += " Runs on GitHub." + (f" Stop it here: {job['stop']}" if job.get("stop") else "")
        if _answer_here(job):
            item["action"] = _answer_here(job)
        items.append(item)
    for row in reversed(_reports()[-20:]):
        detail = " · ".join(x for x in (row["at"][:16].replace("T", " "), row["proof"] or ("not checked" if row["state"] == "done" else row["state"]), row["link"]) if x)
        items.append({"title": f"{row['who']}: {row['did']}", "detail": detail,
                      "state": "failed" if row["state"] == "stuck" else "passed" if row["state"] == "done" and row["proof"] else ""})
    got = summary()
    return {"told": str(got.get("short") or got.get("error") or ""), "items": items}
