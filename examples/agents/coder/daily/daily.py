"""Kosika's daily development: the coder takes the next request in todo.md.

    python daily.py              # the next open request
    python daily.py --dry-run    # say which request it would take

Each run works on a fresh copy of Kosika as this checkout has it, in
~/Aryan_Private/kosika-daily/DATE-N, never in the checkout itself: a run is
judged against the code that was actually checked out, so a fix on this
machine is what a rerun tests. The coder runs there with every one of its
steps allowed, because nothing it does can leave that copy. What it changed
is saved beside the copy as change.patch,
with report.md: the request, what the coder said, and what was checked
afterwards (the test files it wrote, and go vet for the Go engine). A
change reaches Kosika only when its owner reads it and applies it:

    git apply ~/Aryan_Private/kosika-daily/DATE-N/change.patch

The model is the virtual model router (examples/virtual_models), started
here when it is not already running, so a day's free allowance used up on
one model moves the work to the next free one, and at last to a model on
this computer, instead of stopping it.

In todo.md, an open request is a line "- [ ] ...". A run marks the line it
took "- [x]" when the checks passed and "- [!]" when they did not, with the
date and the folder, so the next run takes the next request and a failed one
is not tried again until its line is opened once more.
"""

from __future__ import annotations

import argparse
import datetime
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))

from kosika.app import App, AppError  # noqa: E402
from kosika.model import OpenAICompatibleProvider  # noqa: E402

TODO = HERE / "todo.md"
WORK = Path.home() / "Aryan_Private" / "kosika-daily"
COPIED = [
    "kosika",
    "native",
    "examples",
    "tests/test_short_methods.py",
    "KOSIKA.md",
]
ROUTER = REPO / "examples" / "virtual_models" / "learning_router.py"
PORT = int(os.environ.get("KOSIKA_ROUTER_PORT", "8791"))


def next_request(lines: list[str]) -> int | None:
    for number, line in enumerate(lines):
        if line.startswith("- [ ] "):
            return number
    return None


def copy_checkout(folder: Path) -> None:
    """Kosika as this checkout has it: the code the run is judged against.

    This archived the remote's `studio` branch, which had fallen 62 commits
    behind the work done here, so a run tested code that did not hold the fix
    it was meant to try. What is archived is `HEAD`, the commits, never the
    working tree: edits under way on this machine stay out of a run.
    """

    tar = subprocess.run(
        ["git", "archive", "--format=tar", "HEAD", *COPIED],
        cwd=REPO,
        capture_output=True,
        check=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
        archive.extractall(folder, filter="data")


def keep_answers(since: float) -> None:
    """Tell the router the change passed, so it keeps the answers it gave
    since `since` and gives them again at once if asked the same (see
    examples/virtual_models/smarter.py). Not in a swarm: there the other
    coders' answers, which may not pass, came in the same minutes."""
    import urllib.request

    try:
        request = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/kosika/passed",
                                         data=json.dumps({"since": since}).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as answer:
            print("kept", json.load(answer).get("kept", 0), "answers that passed")
    except OSError:
        pass


def refuse_answers(since: float) -> None:
    """Tell the router the change did not pass, so it forgets the answers it
    gave since `since`, and any answer it had kept that this run was handed.

    Without this, one run judged as passing when it was not replays the same
    wrong answer for ever: the request is marked done on it, and the retry
    asks no model at all (see examples/virtual_models/smarter.py).
    """
    import urllib.request

    try:
        request = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/kosika/failed",
                                         data=json.dumps({"since": since}).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as answer:
            print("forgot", json.load(answer).get("forgotten", 0), "answers that did not pass")
    except OSError:
        pass


def router_up() -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", PORT)) == 0


def router_files() -> tuple[Path, Path]:
    """The router's log and ledger, under ~/.kosika as they always were.

    When that folder cannot be written (`CodexSandboxUsers:(RX)` here, so a
    router started under a sandbox answered every request with a
    `PermissionError` and failed a whole swarm in seconds), they go beside the
    runs instead, where every run already writes. One name per port keeps two
    swarms on two ports apart.
    """

    home = Path.home() / ".kosika"
    log = home / "virtual-router.jsonl"
    ledger = home / "router-ledger.json"
    if PORT != 8791:
        log = home / f"virtual-router-{PORT}.jsonl"
        ledger = home / f"router-ledger-{PORT}.json"
    try:
        home.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8"):
            pass
    except OSError:
        WORK.mkdir(parents=True, exist_ok=True)
        return WORK / f"router-{PORT}.jsonl", WORK / f"router-{PORT}-ledger.json"
    return log, ledger


def start_router() -> subprocess.Popen | None:
    """One router for this port, whoever asks first.

    A swarm starts its members within the same second, and each of them used
    to start a router of its own when it did not see one yet. Two routers then
    opened one log, and the one serving answered every request by failing to
    write it (`PermissionError` on virtual-router.jsonl), which reached the
    coder as `RemoteDisconnected` and failed the run in seconds. A lock decides
    who starts one, the others wait for it to answer, and a router is returned
    only to the process that started it, which is the only one that stops it.
    """

    if router_up():
        return None
    lock = WORK / f"router-{PORT}.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(600):
        try:
            lock.mkdir()
            break
        except FileExistsError:
            if router_up():
                return None
            try:
                stale = time.time() - lock.stat().st_mtime > 60
            except OSError:
                stale = False
            if stale:
                shutil.rmtree(lock, ignore_errors=True)
                continue
            time.sleep(0.1)
    else:
        raise SystemExit(f"the model router on port {PORT} did not come up")
    try:
        if router_up():
            return None
        env = dict(os.environ)
        for name in ("GROQ_API_KEY", "OPENROUTER_API_KEY"):
            env.setdefault(name, user_variable(name))
        log, ledger = router_files()
        process = subprocess.Popen(
            [
                sys.executable,
                str(ROUTER),
                "--port",
                str(PORT),
                "--log",
                str(log),
                "--ledger",
                str(ledger),
            ],
            env=env,
        )
        for _ in range(40):
            if router_up():
                return process
            time.sleep(0.25)
        process.terminate()
        raise SystemExit("the model router did not start")
    finally:
        shutil.rmtree(lock, ignore_errors=True)


def user_variable(name: str) -> str:
    """A key kept as a Windows user variable, which a new shell may not have."""
    if os.name != "nt":
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return ""


def run_coder(folder: Path, agents: Path, text: str) -> dict:
    shutil.copytree(
        HERE.parent,
        agents / "coder",
        ignore=shutil.ignore_patterns("memory", "runs", "daily"),
    )

    def binder(program):
        return {
            model.name: OpenAICompatibleProvider(
                f"http://127.0.0.1:{PORT}/v1",
                "kosika-virtual",
                api_key="none",
                protocol="openai",
                timeout=600,
            )
            for model in program.models
            if model.provider is None
        }

    app = App(
        agents,
        bind_models=binder,
        model_label="kosika-virtual",
        allow_folder=folder,
        allow_shell=True,
    )
    agent = next(key for key in app.agents() if key.startswith("coder/"))
    started = time.monotonic()
    job = app.start(agent, {"text": text})
    last = None
    while job.state in ("running", "waiting") and time.monotonic() - started < 3600:
        state = job.state
        if state != last:
            asked = (job.request or {}).get("tool", "")
            print(
                f"  {round(time.monotonic() - started)}s {state}"
                + (f", asking {asked}" if asked else ""),
                flush=True,
            )
            last = state
        if state == "waiting":
            try:
                app.decide(job.id, True)
            except AppError:
                # It stopped waiting between the look and the answer: the
                # run carries on either way, and this keeps watching.
                pass
        time.sleep(0.5)
    return {
        "state": job.state,
        "seconds": round(time.monotonic() - started),
        "said": getattr(job, "text", "") or "",
        "error": job.error or "",
    }


DEVELOP = HERE / "develop.kos"


KEEP = HERE / "keep.kos"


def offer_to_keep(place: Path, text: str, today: str) -> None:
    """Start keep.kos for a run that passed: it makes a branch daily/RUN from
    studio in a worktree of its own, applies the change, commits it and keeps
    it as a training example in WORK/approved, each step waiting for the
    person's yes (WORK/asks, answerable from the phone). It never pushes:
    push stays false until the person decides otherwise. Without keep.kos
    beside this file, nothing happens."""
    if not KEEP.exists():
        return
    asks = WORK / "asks"
    asks.mkdir(exist_ok=True)
    kept = place / "kept.json"
    kept.write_text(json.dumps({"k": {"repo": str(REPO).replace("\\", "/"), "work": str(WORK).replace("\\", "/"),
                                      "run": place.name, "request": text, "passed": True, "date": today,
                                      "push": False}}), encoding="utf-8")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([sys.executable, "-m", "kosika.cli", "run", str(KEEP), "--input", str(kept),
                      "--allow-folder", str(WORK), "--allow-shell", "--approve-in", str(asks)],
                     cwd=WORK, env={**os.environ, "PYTHONPATH": str(REPO)}, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("keep.kos is waiting for your yes in", asks)


def judge_in_kosika(place: Path, text: str, files: list[str], ran: dict, today: str) -> dict:
    """Run develop.kos on a finished coder run: the checks, the verdict,
    report.md and a line in kosika-daily/coders.kl. Its steps change files
    and start programs, so it asks before each; this driver, the person's
    stand-in for the day, says yes, as it does for the coder."""
    agents = place / "_judge"
    agents.mkdir(exist_ok=True)
    shutil.copy(DEVELOP, agents / "develop.kos")
    # develop.kos asks no model; the app is told so by a binder that binds none.
    app = App(agents, bind_models=lambda program: {}, model_label="none", allow_folder=WORK, allow_shell=True)
    agent = next(key for key in app.agents() if key.startswith("develop"))
    done = {"request": text, "run": place.name, "files": files, "state": ran["state"],
            "said": ran["said"] or ran["error"], "seconds": ran["seconds"], "date": today}
    job = app.start(agent, {"inputs": {"d": done}})
    started = time.monotonic()
    while job.state in ("running", "waiting") and time.monotonic() - started < 900:
        if job.state == "waiting":
            app.decide(job.id, True)
        time.sleep(0.3)
    result = getattr(job, "result", None) or {}
    if job.state != "done" or "passed" not in result:
        raise SystemExit(f"develop.kos could not judge {place.name}: {job.state} {job.error}")
    return result


def changed_files(before: Path, after: Path) -> list[str]:
    names = []
    for path in sorted(after.rglob("*")):
        if (
            not path.is_file()
            or "__pycache__" in path.parts
            or path.suffix in (".exe", ".jsonl")
        ):
            continue
        relative = path.relative_to(after)
        old = before / relative
        # A file written back with other line ends, or not changed at all,
        # is not a change.
        if not old.exists() or old.read_bytes().replace(
            b"\r\n", b"\n"
        ) != path.read_bytes().replace(b"\r\n", b"\n"):
            names.append(relative.as_posix())
    return names


def checked(after: Path, files: list[str]) -> list[tuple[str, bool, str]]:
    """The checks a person can trust without reading the model's words."""
    results = []
    tests = [f for f in files if f.startswith("tests/") and f.endswith(".py")]
    if tests:
        ran = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
            cwd=after,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        results.append(
            (
                "pytest " + " ".join(tests),
                ran.returncode == 0,
                (ran.stdout + ran.stderr)[-1500:],
            )
        )
    if any(f.endswith(".go") for f in files) and shutil.which("go"):
        ran = subprocess.run(
            ["go", "-C", "native", "vet", "."],
            cwd=after,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        results.append(
            (
                "go vet (the Go engine compiles)",
                ran.returncode == 0,
                (ran.stdout + ran.stderr)[-1500:],
            )
        )
    return results


#: Every change that passed its checks, as a training example for a Kosika
#: coder model: what was asked, each changed file before and after. Only
#: what passed is kept, so the examples teach what works.
EXAMPLES = WORK / "examples.jsonl"


def save_example(request: str, before: Path, after: Path, files: list[str]) -> None:
    def text_of(path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n") if path.exists() else ""

    example = {
        "request": request,
        "files": [{"path": name, "before": text_of(before / name), "after": text_of(after / name)} for name in files],
        "at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    with EXAMPLES.open("a", encoding="utf-8") as out:
        out.write(json.dumps(example) + "\n")


#: A request a swarm member has taken and is working on.
TAKEN = "- [~] "


def mark_line(text: str, mark: str, note: str = "") -> None:
    """Mark the line holding `text`, open or taken, in todo.md as it is now:
    several swarm members write it, so each reads it again just before, under
    a lock file."""
    lock = TODO.with_suffix(".lock")
    for _ in range(600):
        try:
            lock.mkdir()
            break
        except FileExistsError:
            time.sleep(0.1)
    try:
        lines = TODO.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if line[6:].split(" (20")[0].strip() == text and line[:6] in ("- [ ] ", TAKEN):
                lines[i] = mark + text + note
                break
        TODO.write_text("\n".join(lines) + "\n", encoding="utf-8")
    finally:
        lock.rmdir()


def swarm(size: int) -> None:
    """Several coders at once, one request each, sharing the virtual model
    pool. Each works in its own copy and is checked on its own; nothing waits
    for the others but the end of the run."""
    lines = TODO.read_text(encoding="utf-8").splitlines()
    open_ones = [line[6:].strip() for line in lines if line.startswith("- [ ] ")][:size]
    if not open_ones:
        print("Nothing is open in todo.md.")
        return
    for text in open_ones:
        mark_line(text, TAKEN)
    router = start_router()
    started = time.monotonic()
    alone = dict(os.environ, KOSIKA_SWARM="1") if len(open_ones) > 1 else dict(os.environ)
    members = [subprocess.Popen([sys.executable, __file__, "--todo", str(TODO), "--take", text], env=alone) for text in open_ones]
    for member in members:
        member.wait()
    if router is not None:
        router.terminate()
    print(f"Swarm of {len(members)}: {round(time.monotonic() - started)} s for all of them together.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--swarm", type=int, default=0, help="run this many coders at once, one request each")
    parser.add_argument("--take", help="(a swarm member) work on this request, already marked as taken")
    parser.add_argument("--todo", help="take requests from this file instead of todo.md (the scorecard uses its own copy)")
    args = parser.parse_args()
    if args.todo:
        global TODO
        TODO = Path(args.todo).resolve()
    if args.swarm:
        swarm(args.swarm)
        return
    lines = TODO.read_text(encoding="utf-8").splitlines()
    if args.take:
        text = args.take
    else:
        number = next_request(lines)
        if number is None:
            print("Nothing is open in todo.md.")
            return
        text = lines[number][len("- [ ] ") :].strip()
    if args.dry_run:
        print("Next:", text)
        return

    today = datetime.date.today().isoformat()
    count = 1
    while True:
        place = WORK / f"{today}-{count}"
        try:
            place.mkdir(parents=True)
            break
        except FileExistsError:
            count += 1
    # What it was asked, for the live board (swarm_watch.py) while it works.
    (place / "request.txt").write_text(text, encoding="utf-8")
    # A Go build folder of its own: coders of a swarm building at once in
    # one shared folder lock each other out ("Access is denied").
    os.environ["GOCACHE"] = str(place / ".gocache")
    # And a temporary folder of its own: Go builds in TEMP, which a coder
    # started from some Pythons may not write ("Access is denied").
    (place / ".tmp").mkdir(exist_ok=True)
    for name in ("GOTMPDIR", "TMP", "TEMP"):
        os.environ[name] = str(place / ".tmp")
    before, after = place / "before", place / "kosika"
    before.mkdir(parents=True)
    copy_checkout(before)
    shutil.copytree(before, after)

    router = start_router()
    try:
        ran = run_coder(after, place / "_agents", text)
    finally:
        if router is not None:
            router.terminate()

    # What running the tests and the engines left behind is not the change:
    # compiled Python, traces and built engines stay out of the patch.
    for left in [*after.rglob("__pycache__"), *after.rglob(".pytest_cache")]:
        shutil.rmtree(left, ignore_errors=True)
    for left in [*after.rglob("*.jsonl"), *after.rglob("*.exe")]:
        if not (before / left.relative_to(after)).exists():
            left.unlink(missing_ok=True)
    files = changed_files(before, after)
    diff = subprocess.run(
        ["git", "diff", "--no-index", "--no-prefix", "before", "kosika"],
        cwd=place,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout
    diff = diff.replace("--- before/", "--- a/").replace("+++ kosika/", "+++ b/")
    diff = (
        "\n".join(
            line.replace("diff --git before/", "diff --git a/")
            .replace("diff --git kosika/", "diff --git a/", 1)
            .replace(" kosika/", " b/", 1)
            if line.startswith("diff --git")
            else line
            for line in diff.splitlines()
        )
        + "\n"
    )
    (place / "change.patch").write_text(diff, encoding="utf-8", newline="\n")
    # The verdict, the report and the record of the run are Kosika's:
    # develop.kos runs the checks and decides; this only hands it the facts.
    judged = judge_in_kosika(place, text, files, ran, today)
    passed = judged["passed"]
    with (place / "report.md").open("a", encoding="utf-8") as report:
        report.write("\n\nTo bring it into Kosika: `git apply " + str(place / "change.patch") + "`\n")
    (place / "run.json").write_text(
        json.dumps({**ran, "files": files, "passed": passed}, indent=1),
        encoding="utf-8",
    )
    # The answers this run was given are only worth keeping if it passed; a
    # run that failed takes them back, so that the next try asks a model
    # rather than being handed the same answer again.
    since = time.time() - float(ran["seconds"]) - 5
    if passed:
        save_example(text, before, after, files)
        if not os.environ.get("KOSIKA_SWARM"):
            keep_answers(since)
        offer_to_keep(place, text, today)
    elif not os.environ.get("KOSIKA_SWARM"):
        refuse_answers(since)
    shutil.rmtree(before, ignore_errors=True)

    mark_line(text, "- [x] " if passed else "- [!] ", f" ({today}, {place.name})")
    print(("PASSED " if passed else "DID NOT PASS ") + text)
    print(place / "report.md")


if __name__ == "__main__":
    main()
