"""One round of Nexus improving Kosika by itself.

    python -m kosika.nexus_round work       read, choose, write, test
    python -m kosika.nexus_round publish    save on nexus/work, merge, write the summary

A round reads open libraries (nexus_sources.py), takes small functions that
come with published examples, and parts of Kosika that are still Python
(nexus_own.py), has Nexus's own mind write them in Kosika
(nexus_mind.py: the model writes, Kosika tests), and keeps one only when both
engines give every example, a third of which the model never saw.
What is kept goes to std/found.kos on the branch nexus/work. It is added to
studio only when it changes nothing but the files in MINE and when "Kosika
checks" and "Windows installer" pass on that very commit, as branch protection
asks of everyone. A studio that moved meanwhile is left alone until next round.

What a round may do is decided in app_assets/nexus_round.kos, asked before
every act, and only while nexus/permission.json on studio says that its owner
gave the permission. That file changes only by a merge, so a round cannot
give itself anything. Closing the issue "Nexus's work log" on
GitHub stops the rounds; opening it again lets them go on.

A model's program is only ever run by Kosika, and only when it is one plain
function: no tool, agent, model, import or memory, so it can reach nothing.
"""

from __future__ import annotations

import datetime as dt
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
from pathlib import Path
from typing import Any, Callable

from . import builtin_methods, nexus_own, nexus_sources, nexus_worker
from .ast import Program
from .nexus_sources import literal

ROOT = Path(__file__).resolve().parent.parent
RULES = Path(__file__).with_name("app_assets") / "nexus_round.kos"
FOUND = "kosika/std/found.kos"
COPY = "native/std/found.kos"
JOURNAL = "nexus/journal.jsonl"
SHELF = "nexus/shelf.json"
PERMISSION = "nexus/permission.json"
#: The only files a round may change. publish() refuses anything else.
MINE = (FOUND, COPY, JOURNAL, SHELF, "tests/hash_baseline.json")
#: What a round does; the permission must name exactly these.
NEEDS = ("read_web", "write_code", "run_tests", "push_branch", "merge_own", "send_summary")
TRIES = 6  # nobody waits at a window, so it may try more often
THINKING = 8 * 60.0  # seconds for one function
BRANCH = "nexus/work"
#: What the laptop tried (nexus_laptop.py): one file on a branch of its own.
LAPTOP = "nexus/laptop"
LAPTOP_FILE = "nexus/laptop.jsonl"
#: Kosika's own checks; all of them must pass on a commit before it is merged.
CHECKS = ("kosika-manifest-check.yml", "desktop.yml")
PATIENCE = 60 * 60  # seconds to wait for them
LOG = "Nexus's work log"
HEAD = """// std/found.kos: small functions Nexus found in open libraries, and parts of
// Kosika that were Python, written again in Kosika.
//
//   import "std/found.kos"
//
// Each one gives every example of its original, in both of Kosika's engines. Only the idea and the examples come from the original; the
// link above each function leads there.
"""

Think = Callable[[str], tuple[str, str]]  # an ask -> (program, what went wrong)


class Refused(PermissionError):
    """The rules do not allow an act."""


def rule(workflow: str, given: dict[str, Any]) -> dict[str, Any]:
    from .modules import load_program
    from .runtime import run

    with tempfile.TemporaryDirectory(prefix="nexus-rule-") as scratch:
        return run(_rules(load_program), workflow, Path(scratch) / "run.jsonl", inputs={"a": given})


@functools.cache
def _rules(load: Callable[[Path], Program]) -> Program:
    return load(RULES)


def permitted(root: Path = ROOT) -> bool:
    """Whether its owner gave the permission: the file as it stands on studio,
    which only a merge changes, never the copy in a working folder."""

    ran = subprocess.run(["git", "show", f"origin/studio:{PERMISSION}"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    try:
        said = json.loads(ran.stdout) if ran.returncode == 0 else {}
        return said.get("given") is True and set(said["may"]) == set(NEEDS)
    except (ValueError, AttributeError, KeyError, TypeError):
        return False


def may(action: str, given: bool) -> None:
    """Ask the rules, and stop when they say no."""

    if rule("may", {"action": action, "given": given}) != {"ok": True}:
        raise Refused(f"Nexus may not {action.replace('_', ' ')}" + ("" if given else ": nobody gave it permission yet"))


# ------------------------------------------------------------- choosing

def _same(a: Any, b: Any) -> bool:
    return literal(a) == literal(b)


def already(find: dict[str, Any]) -> str:
    """The built-in method that gives every example already, or ""."""

    first = find["takes"][0]["type"]
    for method in builtin_methods._candidates(first):
        if len(method.parameters) != len(find["takes"]) - 1:
            continue
        try:
            if all(_same(builtin_methods.call(method, list(c["args"][0]) if isinstance(c["args"][0], tuple) else c["args"][0],
                                              {name: value for (name, _), value in zip(method.parameters, c["args"][1:])}), c["gives"])
                   for c in find["values"]):
                return f"{first}.{method.name}()"
        except Exception:  # a method that cannot take these values is not it
            continue
    return ""


def taken_names(root: Path = ROOT) -> set[str]:
    """Names a new std function may not use: those of any std module and of
    the built-in methods."""

    names = {m.name for m in builtin_methods.METHODS}
    for path in (root / "kosika" / "std").glob("*.kos"):
        names |= set(re.findall(r"(?m)^\s*(?:fn|record|workflow|enum|shape|model|tool|agent|memory|choice)\s+(\w+)", path.read_text(encoding="utf-8")))
    return names


def offered(finds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Finds as the rules see them."""

    return [{"name": f["name"], "about": f["about"], "own": f.get("own") is True} for f in finds]


def shelve(shelf: list[dict[str, Any]], known: set[str], pages: list[tuple[str, str]],
           fetch: nexus_sources.Get) -> tuple[list[str], list[str]]:
    """Read pages and put their finds on the shelf. Returns the pages that
    were read, and what Kosika already has."""

    def one(page: tuple[str, str]) -> list[dict[str, Any]] | None:
        try:
            return nexus_sources.finds_in(fetch(nexus_sources.RAW + page[0]), nexus_sources.page_of(page[0]), page[1])
        except nexus_sources.NotRead:
            return None  # it is read again another day

    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(one, pages))
    has: list[str] = []
    for finds in got:
        for find in finds or []:
            if find["name"] in known:
                continue
            known.add(find["name"])
            there = already(find)
            if there:
                has.append(f"{find['name']} as {there}")
                continue
            shelf.append({k: v for k, v in find.items() if k != "values"})
    return [page[0] for page, finds in zip(pages, got) if finds is not None], has


# ------------------------------------------------------------- building

def head_of(find: dict[str, Any]) -> str:
    return f"{find['name']}({', '.join(p['name'] + ': ' + p['type'] for p in find['takes'])}) -> {find['gives']}"


def exam(find: dict[str, Any], cases: list[dict[str, Any]]) -> str:
    lines = [f"  expect {find['name']}({', '.join(c['args'])}) == {c['gives']}" for c in cases]
    return f'test "{find["name"].replace("_", " ")}" {{\n' + "\n".join(lines) + "\n}\n"


def split(cases: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The examples the model sees, and every third one, which it does not."""

    return [c for i, c in enumerate(cases) if i % 3 != 2], cases[2::3]


def plain_function(source: str, find: dict[str, Any]) -> str:
    """The one function in a program, without comments; raises ValueError when
    the program holds anything else."""

    from .parser import parse

    code = nexus_worker.without_tests(source)
    code = "".join(bit if i % 2 == 0 or bit.startswith('"') else "" for i, bit in enumerate(nexus_worker.QUOTED.split(code)))
    code = "\n".join(line.rstrip() for line in code.splitlines() if line.strip())
    program = parse(code)
    extra = [f.name for f in fields(Program) if f.name not in ("functions", "tests") and getattr(program, f.name)]
    if extra or len(program.functions) != 1:
        raise ValueError("it is not one plain function")
    if " ".join(nexus_worker.heads_of(code).get(find["name"], "").split()) != "fn " + head_of(find):
        raise ValueError("it changed the function's first line")
    if len(code) > 4000:
        raise ValueError("it is too long")
    return code


def engines(program: str, native: str | None) -> str:
    """"" when both engines pass the program's tests, else what one said."""

    with tempfile.TemporaryDirectory(prefix="nexus-try-") as scratch:
        path = Path(scratch) / "try.kos"
        path.write_text(program, encoding="utf-8", newline="\n")
        for name, engine in (("Python", [sys.executable, "-m", "kosika.cli"]), ("Go", [native or ""])):
            if not engine[0]:
                return "the Go engine is not here"
            try:
                ran = subprocess.run([*engine, "test", str(path)], cwd=scratch, capture_output=True, text=True, encoding="utf-8",
                                     errors="replace", timeout=60, env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"})
            except subprocess.TimeoutExpired:
                return f"it did not finish in the {name} engine"
            if ran.returncode:
                said = [line for line in (ran.stdout + ran.stderr).splitlines() if "expected" in line or "failed:" in line.lower()]
                return f"{name} engine: " + (said[0].strip()[:200] if said else "its tests fail")
    return ""


def build(find: dict[str, Any], think: Think, native: str | None) -> tuple[str, str]:
    """(the function's code, "") or ("", why it was thrown away)."""

    shown, hidden = split(find["cases"])
    program, trouble = think(f"Write a Kosika program with one function, {head_of(find)}. {find['about']} "
                             f"It must pass these tests:\n\n{exam(find, shown)}")
    if trouble:
        return "", trouble
    try:
        code = plain_function(program, find)
    except Exception as exc:  # a program that does not parse is thrown away, whatever it is
        return "", str(exc).splitlines()[0][:200]
    for cases, why in ((shown, "it fails a published example"), (hidden, "it fails an example it had not seen")):
        said = engines(code + "\n\n" + exam(find, cases), native)
        if said:
            return "", f"{why} ({said})"
    return code, ""


def by_nexus(told: Callable[[str], None] = lambda _: None) -> Think:
    """Nexus's own mind, on the model that writes Kosika best here. NEXUS_URL
    names another local server that speaks as Ollama does."""

    from . import nexus_mind

    def think(ask: str) -> tuple[str, str]:
        runner, chosen = nexus_mind.python(), nexus_mind.model("write")
        if runner is None or chosen is None:
            raise RuntimeError(nexus_mind.ready().get("why") or "no model answered")
        if os.environ.get("NEXUS_URL"):
            chosen = {**chosen, "base_url": os.environ["NEXUS_URL"]}
        tries: list[dict[str, Any]] = []
        try:
            nexus_mind.think(ask, [], chosen, runner, told, tries.append, tries=TRIES, patience=THINKING)
        except RuntimeError as exc:
            if "Connection" in str(exc):  # the model is gone: no fault of the find, which stays on the shelf
                raise RuntimeError("the model stopped answering") from exc
            return "", str(exc)[:200]
        last = tries[-1] if tries else {"state": "", "text": ""}
        if last["state"] == "passed":
            return str(last["text"]), ""
        faults = [str(f.get("message")) for f in last.get("faults") or []]
        return "", f"{TRIES} tries did not pass" + (f" ({faults[0][:160]})" if faults else "")

    return think


def plain(text: str, most: int) -> str:
    """A stranger's words as one safe line: no names that would ring someone
    on GitHub, no links or markup."""

    line = " ".join(re.sub(r"https?://\S+", "", text).split())
    line = re.sub(r"[@#<>`|*]", " ", line)
    line = " ".join(line.split())
    return line if len(line) <= most else line[:most].rsplit(" ", 1)[0] + " ..."


def add_to(text: str, built: list[dict[str, Any]]) -> str:
    """std/found.kos with new functions at its end and in its export list."""

    names = re.search(r"(?m)^export \[([^\]]*)\]\n", text)
    old = [n.strip() for n in names[1].split(",") if n.strip()] if names else []
    listed = "export [" + ", ".join(old + [b["name"] for b in built]) + "]\n"
    text = text.replace(names[0], listed) if names else HEAD + "\n" + listed
    for b in built:
        text = text.rstrip("\n") + f"\n\n// {b['name']}: {b['about']}\n// After {b['link']} ({b['licence']})\n{b['code']}\n\n{b['exam']}"
    return text


# ------------------------------------------------------------- one round

def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def journal(root: Path = ROOT) -> list[dict[str, Any]]:
    return [json.loads(line) for line in _read(root / JOURNAL).splitlines() if line.strip()]


def shown(root: Path, at: str, name: str) -> str:
    """A file as it stands on a branch, "" when it is not there."""

    ran = subprocess.run(["git", "show", f"{at}:{name}"], cwd=root, capture_output=True)
    return ran.stdout.decode("utf-8", "replace") if ran.returncode == 0 else ""


def laptop_rows(root: Path = ROOT) -> list[dict[str, str]]:
    """What the laptop tried, as data: a line without its three texts is skipped."""

    rows = []
    for line in shown(root, "origin/" + LAPTOP, LAPTOP_FILE).splitlines():
        try:
            row = json.loads(line)
            rows.append({k: row[k] for k in ("name", "program", "why")})
        except (ValueError, KeyError, TypeError):
            continue
    return [r for r in rows if all(isinstance(v, str) for v in r.values())]


def work(root: Path = ROOT, *, given: bool | None = None, think: Think | None = None, fetch: nexus_sources.Get = nexus_sources.get,
         native: str | None = None, most: int = 3, read: int = 60, least_shelf: int = 25,
         now: dt.datetime | None = None, model: str = "", sanjaya: str = "", own: Callable[[], list[dict[str, Any]]] = nexus_own.finds, told: Callable[[str], None] = print) -> dict[str, Any]:
    """One round in this checkout. It changes only the files in MINE."""

    given = permitted(root) if given is None else given
    now = now or dt.datetime.now(dt.timezone.utc)
    began, past, trouble = time.time(), journal(root), ""
    shelf: list[dict[str, Any]] = json.loads(_read(root / SHELF) or "[]")
    before = {page for r in past for page in r["read"]}
    known = (taken_names(root) | {f["name"] for f in shelf} | {x["name"] for r in past for x in [*r["built"], *r["left"]]})
    pages: list[str] = []
    has: list[str] = []
    papers: list[dict[str, str]] = []
    built: list[dict[str, Any]] = []
    left: list[dict[str, str]] = []
    newest = dict(past[-1]["versions"]) if past else {}
    news: list[str] = []

    may("read_web", given)
    if sum(not f.get("own") for f in shelf) < least_shelf:
        try:
            pages, has = shelve(shelf, known, nexus_sources.pages(before, read, fetch), fetch)
        except nexus_sources.NotRead as exc:
            news.append(f"I could not read the list of libraries: {exc}.")
        told(f"read {len(pages)} pages; {len(shelf)} finds on the shelf")
    # Kosika's own parts, with today's answers: one that waits on the shelf gets them anew.
    parts = {f["name"]: {k: v for k, v in f.items() if k != "values"} for f in own()}
    shelf = [f for f in (parts.pop(f["name"], None) if f.get("own") else f for f in shelf) if f]
    shelf += [f for name, f in parts.items() if name not in known]
    try:
        papers = nexus_sources.papers(fetch)
    except nexus_sources.NotRead as exc:
        news.append(f"I could not read new papers: {exc}.")
    told_before = [i["link"] for r in past for i in r["ideas"]]
    ideas = rule("ideas", {"papers": [{**p, "title": plain(p["title"], 160)} for p in papers], "seen": told_before, "most": 2})["ideas"]
    if sanjaya:
        try:
            said, unread = nexus_sources.feeds(sanjaya)
            ideas += rule("ideas", {"papers": [{**p, "title": plain(p["title"], 160)} for p in said], "seen": told_before, "most": 2})["ideas"]
            if unread:
                news.append(f"I could not read the news of {', '.join(plain(u, 60) for u in unread[:5])}.")
        except nexus_sources.NotRead as exc:
            news.append(f"I could not read the news: {exc}.")
    for name, version in nexus_sources.versions(fetch).items():
        if newest.get(name, version) != version:
            news.append(f"New version of {name}, which I use: {version} (was {newest[name]}).")
        newest[name] = version

    def tried(find: dict[str, Any], why: str, think: Think) -> str:
        """Build one find and book what came of it."""

        code, wrong = build(find, think, native)
        shelf.remove(find)
        if wrong:
            left.append({"name": find["name"], "why": plain(wrong, 200), "link": find["link"]})
        else:
            built.append({"name": find["name"], "about": plain(find["about"], 160), "why": why, "link": find["link"], "licence": find["licence"],
                          "examples": len(find["cases"]), "hidden": len(split(find["cases"])[1]), "code": code, "exam": exam(find, find["cases"])})
        return wrong

    if native is None:
        from .engines import native_binary

        native = str(native_binary() or "")
    there = []
    for one in laptop_rows(root)[-200:]:
        find = next((f for f in shelf if f["name"] == one["name"]), None)
        if find is None:
            continue
        may("run_tests", given)
        # A program from the laptop sits the whole exam again, as if a model had just written it.
        why = rule("choose", {"finds": offered([find]), "most": 1})["picks"]
        tried(find, why[0]["why"] if why else "came from the laptop", lambda _, one=one: (one["program"], "" if one["program"] else one["why"] or "nothing came back"))
        there.append(find["name"])
    if there:
        news.append(f"Written on the laptop, and tested again here: {', '.join(there[:12])}.")
    picks = rule("choose", {"finds": offered(shelf), "most": most})["picks"]
    chosen = [(shelf[int(p["at"])], p["why"]) for p in picks]
    if chosen:
        may("write_code", given)
        may("run_tests", given)
        think = think or by_nexus()
    for find, why in chosen:
        started = time.time()
        try:
            assert think is not None
            wrong = tried(find, why, think)
        except RuntimeError as exc:
            trouble = str(exc)[:200]
            break
        told(f"{find['name']}: {wrong or 'kept'} ({time.time() - started:.0f} s)")
    if built:
        fresh = add_to(_read(root / FOUND), built)
        # All of them together, once more, exactly as the file will stand.
        said = engines(fresh, native)
        if said:
            trouble, built = f"the functions pass alone but not together ({said}), so none was kept", []
        else:
            for name in (FOUND, COPY):
                (root / name).write_text(fresh, encoding="utf-8", newline="\n")
    row = {"at": now.isoformat(timespec="seconds"), "model": model, "seconds": round(time.time() - began), "read": pages, "built": built,
           "left": left, "has": has, "ideas": ideas, "news": news, "versions": newest, "trouble": trouble}
    (root / "nexus").mkdir(exist_ok=True)
    (root / SHELF).write_text(json.dumps(shelf, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    with (root / JOURNAL).open("a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def summary(row: dict[str, Any], saved: str | None = None) -> dict[str, str]:
    """The round in plain words, by nexus_round.kos. saved is what became of it."""

    if saved is None:
        saved = f"What I built is saved on my own branch, {BRANCH}. Nothing was merged." if row["built"] else ""

    at = dt.datetime.fromisoformat(row["at"])
    return rule("tell", {"day": f"{at.day} {at:%B}", "read": len(row["read"]), "has": row["has"], "ideas": row["ideas"], "news": row["news"],
                         "built": [{k: b[k] for k in ("name", "about", "why", "link", "examples", "hidden")} for b in row["built"]],
                         "left": [{"name": x["name"], "why": x["why"]} for x in row["left"]], "trouble": row["trouble"],
                         "saved": saved})


# ------------------------------------------------- the week and the month

def due(last: dt.datetime | None, now: dt.datetime) -> list[tuple[str, dt.datetime, dt.datetime]]:
    """The weeks (Monday to Sunday) and months that ended between the last
    round and this one: what to call it, its first moment and the one after it.
    Only the newest of each, however long the rounds were away."""

    if last is None:
        return []
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    monday, first = today - dt.timedelta(days=today.weekday()), today.replace(day=1)
    ends = [("week", monday - dt.timedelta(days=7), monday), ("month", (first - dt.timedelta(days=1)).replace(day=1), first)]
    return [(kind, start, end) for kind, start, end in ends if last < end <= now]


def span_name(kind: str, start: dt.datetime, end: dt.datetime) -> str:
    if kind == "month":
        return f"{start:%B %Y}"
    sunday = end - dt.timedelta(days=1)
    return f"{start.day}{'' if start.month == sunday.month else f' {start:%B}'} to {sunday.day} {sunday:%B}"


def review(rows: list[dict[str, Any]], kind: str, start: dt.datetime, end: dt.datetime, has: str, others: list[str] | None = None) -> dict[str, str]:
    """A week or a month in plain words, by nexus_round.kos. has is
    std/found.kos as Kosika has it now: only what is in there counts as changed."""

    mine = [r for r in rows if start <= dt.datetime.fromisoformat(r["at"]) < end]
    built = [{k: b[k] for k in ("name", "about", "why", "link", "examples", "hidden")} for r in mine for b in r["built"]]
    inside = set(re.findall(r"(?m)^fn (\w+)", has))

    def day(row: dict[str, Any]) -> str:
        at = dt.datetime.fromisoformat(row["at"])
        return f"{at.day} {at:%B}"

    return rule("review", {"kind": kind, "name": span_name(kind, start, end), "rounds": len(mine), "read": sum(len(r["read"]) for r in mine),
                           "merged": [b for b in built if b["name"] in inside], "waiting": [b["name"] for b in built if b["name"] not in inside],
                           "left": [{"name": x["name"], "why": x["why"]} for r in mine for x in r["left"]], "ideas": [i for r in mine for i in r["ideas"]],
                           "news": [n for r in mine for n in r["news"]], "stops": [f"{day(r)}: {plain(r['trouble'], 160)}" for r in mine if r["trouble"]],
                           "others": others or []})


def merged_by_others(start: dt.datetime, end: dt.datetime, root: Path = ROOT) -> list[str]:
    """The titles of the pull requests that reached studio in that time."""

    log = _do("git", "log", "--first-parent", "--merges", f"--since={start.isoformat()}", f"--until={end.isoformat()}", "--format=%s%x1f%b%x1e", "origin/studio", root=root)
    titles = []
    for one in log.split("\x1e"):
        subject, _, body = one.strip().partition("\x1f")
        if subject.startswith("Merge pull request #") and body.strip():
            titles.append(plain(body.strip().splitlines()[0], 120))
    return titles


# ------------------------------------------------------------- on GitHub

def _do(*command: str, root: Path = ROOT, given: str | None = None) -> str:
    ran = subprocess.run(command, cwd=root, input=given, capture_output=True, text=True, encoding="utf-8")
    if ran.returncode:
        raise RuntimeError(f"{' '.join(command[:3])}: {(ran.stderr or ran.stdout).strip()[:300]}")
    return ran.stdout


def log_issue(repo: str) -> dict[str, Any] | None:
    """The work log, opened by GitHub's own robot, or None."""

    rows = json.loads(_do("gh", "api", f"repos/{repo}/issues?creator=github-actions[bot]&state=all&per_page=100"))
    return next((r for r in rows if r["title"] == LOG and "pull_request" not in r), None)


def stopped(repo: str) -> bool:
    issue = log_issue(repo)
    return issue is not None and issue["state"] == "closed"


def changed(root: Path = ROOT) -> list[str]:
    out = _do("git", "status", "--porcelain", "-z", "--untracked-files=all", root=root)
    return [row[3:] for row in out.split("\0") if row]


def ahead(root: Path = ROOT) -> list[str]:
    """The files in which this commit differs from studio."""

    return _do("git", "diff", "--name-only", "origin/studio", "HEAD", root=root).split()


def only_mine(root: Path = ROOT) -> str:
    """"" when merging this commit changes nothing but Nexus's own work."""

    other = [name for name in ahead(root) if name not in MINE]
    if other:
        return f"it would change files that are not mine ({', '.join(other[:3])})"
    was, now = ({k: v for k, v in json.loads(_do("git", "show", f"{at}:{MINE[-1]}", root=root)).items() if k not in (FOUND, COPY)}
                for at in ("origin/studio", "HEAD"))
    return "" if was == now else "it would change the recorded hash of a program that is not mine"


def checked(repo: str, sha: str, wait: Callable[[float], None] = time.sleep) -> str:
    """Run Kosika's checks on the branch; "" when every one passed on sha."""

    for name in CHECKS:
        _do("gh", "api", f"repos/{repo}/actions/workflows/{name}/dispatches", "--input", "-", given=json.dumps({"ref": BRANCH}))
    for _ in range(PATIENCE // 60):
        wait(60)
        for name in CHECKS:
            runs = json.loads(_do("gh", "api", f"repos/{repo}/actions/workflows/{name}/runs?event=workflow_dispatch&head_sha={sha}&per_page=1"))["workflow_runs"]
            if not runs or runs[0]["head_sha"] != sha or runs[0]["status"] != "completed":
                break
            if runs[0]["conclusion"] != "success":
                return f"{runs[0]['name']} did not pass"
        else:
            return ""
    return "the checks did not finish in time"


def merge(repo: str, root: Path = ROOT, wait: Callable[[float], None] = time.sleep) -> str:
    """Add this commit to studio; "" when it is there, else why it is not.
    The push is never forced, so GitHub refuses it when studio moved on or when
    a required check has not passed."""

    may("merge_own", permitted(root))
    why = only_mine(root) or checked(repo, _do("git", "rev-parse", "HEAD", root=root).strip(), wait)
    if why:
        return why
    _do("git", "fetch", "-q", "origin", "studio", root=root)
    may("merge_own", permitted(root))  # the checks take a while: it may have been taken back
    if stopped(repo):
        return "the work log was closed meanwhile"
    try:
        _do("git", "push", "-q", "origin", "HEAD:refs/heads/studio", root=root)
    except RuntimeError:
        return "Kosika changed while the checks ran, or GitHub refused it"
    return ""


def publish(repo: str, owner: str, root: Path = ROOT, wait: Callable[[float], None] = time.sleep) -> str:
    """Save the round on nexus/work, merge it when something was built, and
    tell its owner in the work log."""

    given = permitted(root)
    may("push_branch", given)
    may("send_summary", given)
    if stopped(repo):
        raise Refused("the work log is closed, so the rounds are stopped")
    other = [name for name in changed(root) if name not in MINE]
    if other:
        raise Refused(f"the round changed files that are not mine: {', '.join(other[:5])}")
    row = journal(root)[-1]
    told, saved = summary(row), ""
    _do("git", "add", "--", *(name for name in MINE if (root / name).exists()), root=root)
    _do("git", "commit", "-q", "-m", told["title"], "-m", "Written by Nexus in an unattended round; see nexus/journal.jsonl.", root=root)
    _do("git", "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}", root=root)
    if FOUND in ahead(root):  # this round's functions, or an earlier round's that still wait
        try:
            why = merge(repo, root, wait)
        except (Refused, RuntimeError) as exc:
            why = plain(str(exc), 200)
        saved = (f"What I built is not in Kosika yet: {why}. It waits on my own branch, {BRANCH}, and I try again next round." if why else
                 "All of Kosika's checks passed, so I merged what I built into Kosika.")
        told = summary(row, saved)
    body = f"@{owner} **{told['title']}**\n\n{told['text']}\n\n[See the code](https://github.com/{repo}/commit/{_do('git', 'rev-parse', 'HEAD', root=root).strip()})"
    rows = journal(root)
    at = [dt.datetime.fromisoformat(r["at"]) for r in rows]
    for kind, start, end in due(at[-2] if len(at) > 1 else None, at[-1]):
        whole = review(rows, kind, start, end, _do("git", "show", f"origin/studio:{FOUND}", root=root), merged_by_others(start, end, root))
        body += f"\n\n---\n\n### {whole['title']}\n\n{whole['text']}"
    issue = log_issue(repo)
    if issue is None:
        first = ("Nexus writes here after each round: what it read, built and threw away.\n\n**To stop the rounds, close this issue.** "
                 "Open it again to let them go on. Comments here are not read as orders.")
        issue = json.loads(_do("gh", "api", f"repos/{repo}/issues", "--input", "-", given=json.dumps({"title": LOG, "body": first})))
    _do("gh", "api", f"repos/{repo}/issues/{issue['number']}/comments", "--input", "-", given=json.dumps({"body": body}))
    return told["title"]


def main(arguments: list[str]) -> int:
    act = arguments[0] if arguments else ""
    repo, owner = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_REPOSITORY_OWNER", "")
    try:
        if act == "ready":  # said to the workflow, which does nothing on "no"
            print("yes" if permitted() and not stopped(repo) else "no")
        elif act == "work":
            row = work(model=os.environ.get("NEXUS_MODEL", "").removeprefix("ollama:"), most=6, sanjaya=os.environ.get("NEXUS_NEWS", ""))
            print("\n".join(summary(row).values()))
        elif act == "publish":
            print(publish(repo, owner))
        else:
            print(__doc__)
            return 2
    except (Refused, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
