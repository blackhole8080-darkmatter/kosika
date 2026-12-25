"""Nexus's rounds on the laptop, beside the ones on GitHub.

GitHub takes the best finds on the shelf once a day, whether the laptop is on
or not. This takes the ones after those, so the two never write the same
function. Each try is saved on the branch nexus/laptop as soon as it is done:
one file, one line a try. Nothing here reaches Kosika by itself. The next
round on GitHub runs every program from the laptop through the whole exam
again, in both engines, and only that round merges (nexus_round.py).

    python -m kosika.nexus_laptop          one turn, if the laptop has room
    python -m kosika.nexus_laptop look     only say whether it would run, and on what

A turn does nothing without the permission in studio, when the work log on
GitHub is closed, on battery, when memory is short, or while Kosika's
smallest model is being trained (or another job named in KOSIKA_BUSY runs).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from . import nexus_round
from .nexus_round import LAPTOP, LAPTOP_FILE, ROOT, SHELF, Think

MODEL = "qwen3:4b-instruct"  # Apache 2.0, so what it writes may also teach Kosika's own models
ROOM = int(4.5 * 1024**3)  # to load the model and leave something for the person
LEAST = 1024**3  # what must stay free once the model is loaded
#: One talk at a time, and no longer than it needs: Ollama keeps memory for
#: every talk it might hold, which on a laptop set to four took over 4 GB.
SMALL = {"OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_CONTEXT_LENGTH": "8192"}
#: As many as GitHub's round takes: the laptop's turn starts after them.
FIRST = 6
MOST = 4
MINI = Path("~/.kosika/models/mini")  # where Kosika's smallest model is trained, every three hours
MINE = Path("~/.kosika/nexus-laptop.lock")  # there while a turn runs, for other jobs to see
STALE = 12 * 3600  # seconds after which a busy file was forgotten
ISSUES = "https://api.github.com/repos/blackhole8080-darkmatter/kosika/issues?creator=github-actions%5Bbot%5D&state=all&per_page=100"


def closed() -> bool:
    """Whether the work log is closed, read as anyone can. No answer counts as closed."""

    try:
        with urllib.request.urlopen(urllib.request.Request(ISSUES, headers={"User-Agent": "kosika-nexus"}), timeout=15) as said:
            rows = json.load(said)
        return any(r["title"] == nexus_round.LOG and r["state"] == "closed" for r in rows if "pull_request" not in r)
    except (OSError, ValueError, KeyError, TypeError):
        return True


def on_battery() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    class Power(ctypes.Structure):
        _fields_ = [("line", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                    ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]

    power = Power()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power))) and power.line == 0


def loaded() -> bool:
    """Whether the model is in memory already, so that it needs no more room."""

    from . import nexus_mind

    try:
        return MODEL in {one["name"] for one in nexus_mind._ollama("/api/ps").get("models") or []}
    except (OSError, ValueError, KeyError, TypeError):
        return False


def room() -> str:
    """"" when the laptop has room for a turn now, else why not."""

    from . import nexus_mind

    if on_battery():
        return "the laptop is on battery"
    busy = [(Path(name), STALE) for name in os.environ.get("KOSIKA_BUSY", "").split(os.pathsep) if name]
    for path, seconds in [*busy, (MINI / "running.lock", STALE), (MINI / "status.json", 300)]:
        path = path.expanduser()
        if path.exists() and time.time() - path.stat().st_mtime < seconds:
            return "another job is using a model"
    free = nexus_mind._free()
    if free is not None and free < (LEAST if loaded() else ROOM):
        return f"only {free / 1024**3:.1f} GB of memory is free"
    return ""


@contextmanager
def ollama() -> Iterator[str]:
    """Ollama for one turn, and "" or why it cannot serve. When it was off, it
    is started for the turn and stopped after it."""

    from . import kosi_voice

    def up() -> bool:
        try:
            with urllib.request.urlopen(kosi_voice.OLLAMA + "/api/version", timeout=3):
                return True
        except OSError:
            return False

    mine = None
    if not up():
        program = shutil.which("ollama")
        if not program:
            yield "Ollama is not here"
            return
        mine = subprocess.Popen([program, "serve"], env={**os.environ, **SMALL}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(60):
            if up():
                break
            time.sleep(1)
    try:
        yield "" if up() and MODEL in kosi_voice._installed() else f"the model {MODEL} is not on this laptop"
    finally:
        if mine is not None:
            if sys.platform == "win32":  # the model runs in a child of its own
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(mine.pid)], capture_output=True)
            else:
                mine.terminate()
            mine.wait(30)


def picks(root: Path = ROOT) -> list[dict[str, Any]]:
    """The finds for this turn: the best ones after GitHub's, none tried here before."""

    shelf = json.loads(nexus_round.shown(root, "origin/" + nexus_round.BRANCH, SHELF) or "[]")
    tried = {row["name"] for row in nexus_round.laptop_rows(root)}
    best = nexus_round.rule("choose", {"finds": [{"name": f["name"], "about": f["about"]} for f in shelf], "most": FIRST + MOST + len(tried & {f["name"] for f in shelf})})["picks"]
    return [f for f in (shelf[int(p["at"])] for p in best[FIRST:]) if f["name"] not in tried][:MOST]


def clean(text: str) -> str:
    """Words that may stand in public: no folder of this laptop in them."""

    return nexus_round.plain(re.sub(r"(?:[A-Za-z]:\\|/(?:home|Users|tmp)/)\S*", "", text), 200)


def save(row: dict[str, Any], root: Path = ROOT) -> None:
    """Add one line to nexus/laptop.jsonl on the branch nexus/laptop. Only that
    file is on it, and no file in this checkout is touched."""

    env = {**os.environ, **{f"GIT_{who}_{what}": said for who in ("AUTHOR", "COMMITTER")
                            for what, said in (("NAME", "Nexus"), ("EMAIL", "41898282+github-actions[bot]@users.noreply.github.com"))}}

    def git(*command: str, given: str | None = None) -> str:
        ran = subprocess.run(["git", *command], cwd=root, input=given.encode() if given is not None else None, capture_output=True, env=env)
        if ran.returncode:
            raise RuntimeError(f"git {command[0]}: {clean(ran.stderr.decode('utf-8', 'replace'))}")
        return ran.stdout.decode("utf-8")

    git("fetch", "-q", "origin", "+refs/heads/nexus/*:refs/remotes/origin/nexus/*")
    old = nexus_round.shown(root, "origin/" + LAPTOP, LAPTOP_FILE)
    blob = git("hash-object", "-w", "--stdin", given=old + json.dumps(row, ensure_ascii=False) + "\n").strip()
    folder, name = LAPTOP_FILE.split("/")
    inner = git("mktree", given=f"100644 blob {blob}\t{name}\n").strip()
    tree = git("mktree", given=f"040000 tree {inner}\t{folder}\n").strip()
    parent = ["-p", git("rev-parse", "origin/" + LAPTOP).strip()] if old else []
    commit = git("commit-tree", tree, *parent, "-m", f"Nexus tried {row['name']} on the laptop").strip()
    git("push", "-q", "origin", f"{commit}:refs/heads/{LAPTOP}")
    git("update-ref", f"refs/remotes/origin/{LAPTOP}", commit)


def turn(root: Path = ROOT, *, given: bool | None = None, think: Think | None = None, native: str | None = None,
         ready: Callable[[], str] = room, told: Callable[[str], None] = print) -> list[dict[str, Any]]:
    """One turn: up to MOST functions, each saved when it is done. It stops
    between two functions as soon as the laptop has no more room."""

    given = nexus_round.permitted(root) if given is None else given
    for act in ("write_code", "run_tests", "push_branch"):
        nexus_round.may(act, given)
    if native is None:
        from .engines import native_binary

        native = str(native_binary() or "")
    os.environ.setdefault("NEXUS_MODEL", "ollama:" + MODEL)
    think, rows = think or nexus_round.by_nexus(), []
    for find in picks(root):
        why = ready()
        if why:
            told(f"I stop here: {why}")
            break
        began = time.time()
        code, wrong = nexus_round.build(find, think, native)
        row = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "name": find["name"], "program": code, "why": clean(wrong),
               "model": os.environ["NEXUS_MODEL"].removeprefix("ollama:"), "seconds": round(time.time() - began)}
        save(row, root)
        told(f"{find['name']}: {row['why'] or 'right'} ({row['seconds']} s)")
        rows.append(row)
    return rows


def main(arguments: list[str]) -> int:
    try:
        nexus_round._do("git", "fetch", "-q", "origin", "studio", "+refs/heads/nexus/*:refs/remotes/origin/nexus/*")
        why = "" if nexus_round.permitted() else "there is no permission in studio"
        why = why or ("the work log is closed, or GitHub did not answer" if closed() else "") or room()
        if arguments == ["look"]:
            print(why or "it would run", "on", ", ".join(f["name"] for f in picks()))
        elif why:
            print(f"No turn now: {why}.")
        else:
            lock = MINE.expanduser()
            lock.parent.mkdir(parents=True, exist_ok=True)
            lock.write_text(str(os.getpid()), encoding="utf-8")
            try:
                with ollama() as missing:
                    if missing:
                        print(f"No turn now: {missing}.")
                    else:
                        turn()
            finally:
                lock.unlink(missing_ok=True)
    except (nexus_round.Refused, RuntimeError, OSError) as exc:
        print(clean(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
