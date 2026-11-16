"""Tasks taken from this project's own commits.

A hand-written benchmark says what its author thought was hard. A commit
says what the project actually needed, and carries the tests that say
whether it worked. So each task here is one commit: the tree before it is
the project, its subject is the request, and its own test files are the
judge, put back after the attempt so the agent cannot pass by editing them.

What this measures is re-implementation, not recall: the agent is given the
words of a change that was made, in the tree it was made in, and has to
make the tests pass again. A model that has read this repository may
remember some of it, which is why a run reports the tasks it used and why
`--after` exists: tasks from commits newer than a model's training are the
honest ones.

    python history.py --limit 20
    python history.py --limit 20 --out hist_tasks.json
    python run.py --model NAME --tasks hist_tasks.json

A commit is only a task when it has both a code file and a test file, when
it is not a merge, and when it does not reach into the vendored folders
this project keeps as submodules.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

#: Paths a task may change that count as code.
CODE_ENDING = (".py", ".kos", ".ts", ".tsx", ".js", ".mjs", ".go")
#: Folders that are not this project's own work: submodules and stores.
SKIPPED_PARTS = (
    "external-integrations",
    "external_integrations",
    "node_modules",
    "archive",
    "archive-uKAxGY",
    "_trash",
    "dist",
    "build",
    ".venv",
    "__pycache__",
)
#: The parts of the tree a task's project is copied from. A task needs the
#: package and its tests; the rest is copied only when the commit touched it.
COPY_ROOTS = ("kosika", "native", "tests", "examples", "benchmarks", "pyproject.toml")
#: A task with more changed files than this is more than one task.
MAX_PATHS = 14
#: Test files a task is judged by.
MAX_TESTS = 6


def _git(repo: Path, *args: str, timeout: float = 60.0) -> subprocess.CompletedProcess:
    return subprocess.run(  # noqa: S603, S607 - git, asked to read only
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def commits(repo: Path, limit: int) -> list[tuple[str, int, str]]:
    """The newest commits that are not merges: hash, time, subject."""

    done = _git(
        repo,
        "log",
        "--no-merges",
        "-n",
        str(max(limit * 8, 50)),
        "--format=%H%x09%ct%x09%s",
    )
    if done.returncode != 0:
        raise SystemExit(f"git log failed: {done.stderr.strip()[:300]}")
    found: list[tuple[str, int, str]] = []
    for line in done.stdout.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3 or not parts[0]:
            continue
        found.append((parts[0], int(parts[1]), parts[2]))
    return found


def changed(repo: Path, commit: str) -> list[str]:
    """The paths one commit changed."""

    done = _git(repo, "show", "--name-only", "--format=", commit)
    if done.returncode != 0:
        return []
    return [
        name.strip()
        for name in done.stdout.splitlines()
        if name.strip() and not any(part in SKIPPED_PARTS for part in name.split("/"))
    ]


def is_test(path: str) -> bool:
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    parts = path.replace("\\", "/").lower().split("/")
    return (
        name.startswith("test_")
        or name.endswith(("_test.py", "_test.go"))
        or ".test." in name
        or ".spec." in name
        or "tests" in parts
    )


def copy_paths(paths: list[str]) -> list[str]:
    """Which parts of the tree a task's project is copied from."""

    roots = {
        path.split("/", 1)[0]
        for path in paths
        if path.split("/", 1)[0] in COPY_ROOTS
    }
    kept = [root for root in COPY_ROOTS if root in roots]
    for always in ("kosika", "tests"):
        if (REPO / always).is_dir() and always not in kept:
            kept.append(always)
    return kept


def language(code: list[str]) -> str:
    """What the commit wrote in: one language, or several."""

    kinds = set()
    for path in code:
        if path.endswith(".kos"):
            kinds.add("kosika")
        elif path.endswith(".py"):
            kinds.add("python")
        elif path.endswith((".ts", ".tsx")):
            kinds.add("typescript")
        elif path.endswith((".js", ".mjs")):
            kinds.add("javascript")
        elif path.endswith(".go"):
            kinds.add("go")
    return kinds.pop() if len(kinds) == 1 else "mixed"


def task_for(repo: Path, commit: str, subject: str) -> dict[str, object] | None:
    """One commit as a task, or None when it is not one a coder can be given."""

    paths = changed(repo, commit)
    if not paths or len(paths) > MAX_PATHS:
        return None
    code = [path for path in paths if path.endswith(CODE_ENDING)]
    tests = [path for path in paths if is_test(path) and path.endswith(".py")]
    if not code or not tests:
        return None
    said = subject.strip()
    if not said:
        return None
    if said.endswith("."):
        said = said[:-1]
    return {
        "id": "hist-" + commit[:8],
        "language": language(code),
        "folder": "hist-" + commit[:8],
        "from_commit": commit,
        "copy": copy_paths(paths),
        "task": (
            f"{said}. The change belongs in {', '.join(code[:6])}."
            if len(code) > 1
            else f"{said}. The change belongs in {code[0]}."
        ),
        "checks": [
            [
                "python",
                "{repo}/benchmarks/coder/history_check.py",
                commit,
                *tests[:MAX_TESTS],
            ]
        ],
    }


def tasks(repo: Path, limit: int) -> list[dict[str, object]]:
    """The newest commits that are tasks, up to `limit` of them."""

    found: list[dict[str, object]] = []
    for commit, _when, subject in commits(repo, limit):
        task = task_for(repo, commit, subject)
        if task is not None:
            found.append(task)
        if len(found) >= limit:
            break
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--repo", type=Path, default=REPO, help="The project to read.")
    parser.add_argument("--limit", type=int, default=20, help="Tasks to make.")
    parser.add_argument(
        "--out",
        type=Path,
        default=HERE / "hist_tasks.json",
        help="Where the task file is written, for run.py --tasks.",
    )
    parser.add_argument(
        "--format", choices=("text", "json"), default="text", help="What to print."
    )
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be 1 or more")
    found = tasks(args.repo, args.limit)
    if not found:
        print("No commit here is a task: each needs a code file and a test file.")
        return 1
    args.out.write_text(json.dumps(found, indent=1), encoding="utf-8")
    if args.format == "json":
        print(json.dumps(found, indent=2))
    else:
        print(f"{len(found)} tasks from {args.repo}, written to {args.out}")
        for task in found:
            print(f"  {task['id']}  {task['language']:10} {str(task['task'])[:110]}")
        print("")
        print(f"Run them with: python run.py --model NAME --tasks {args.out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
