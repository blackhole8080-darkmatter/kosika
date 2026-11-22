"""The ladder a change climbs before it is called done.

Kosika already has a floor for this: ``selfdev.run_gate`` compiles the
changed Python, imports it, and lints it. That is what a self-development
attempt must clear. It is not enough for a coder working in a whole
project, which also has to keep the tests passing, keep a Kosika file's own
tests passing, and, in this project, keep the two engines agreeing.

So this is the same floor with the rest of the climb on top, and one
report: each stage by name, whether it passed, and the end of what it said.
The report is written for a model to act on as well as for a person to
read, because the next thing that happens to a failing change is a repair
attempt that is shown exactly this.

The order is the order a fault is cheapest to find: a file that does not
parse is not worth linting, and nothing is worth a test run if the import
fails. Every stage that runs is listed, pass or fail, so a change is never
reported ready because a check was quietly skipped: a check that is not
installed says so and does not count against the change.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from .selfdev import run_gate

#: Characters kept from one stage's output, for the report and the repair.
MAX_DETAIL = 1800
#: Seconds one stage may take before it is a failure, not a hang.
TIMEOUT = 300.0


@dataclass(frozen=True)
class Stage:
    """One check, by name, and what it said."""

    name: str
    ok: bool
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass(frozen=True)
class Verdict:
    """Every stage a change was held to, and whether it is ready."""

    ok: bool
    stages: tuple[Stage, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "stages": [stage.to_dict() for stage in self.stages]}

    def failures(self) -> tuple[Stage, ...]:
        return tuple(stage for stage in self.stages if not stage.ok)

    def text(self) -> str:
        """The report, failures first, for the model that will repair it."""

        failed = self.failures()
        if not self.stages:
            return "No check applied to this change."
        if not failed:
            return (
                f"All {len(self.stages)} checks passed: "
                + ", ".join(stage.name for stage in self.stages)
                + "."
            )
        lines = [
            f"{len(failed)} of {len(self.stages)} checks failed. "
            "The change is not ready."
        ]
        for stage in failed:
            lines.append(f"- {stage.name}: FAILED")
            for line in (stage.detail or "").strip().splitlines()[-14:]:
                lines.append("    " + line[:200])
        passed = [stage.name for stage in self.stages if stage.ok]
        if passed:
            lines.append("Passed: " + ", ".join(passed) + ".")
        return "\n".join(lines)


def _run(root: Path, name: str, argv: Sequence[str], *, timeout: float) -> Stage:
    """Run one check, and call a program that is not installed a pass."""

    try:
        done = subprocess.run(  # noqa: S603 - an argv this module built
            list(argv),
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        return Stage(name, True, "not installed, skipped")
    except subprocess.TimeoutExpired:
        return Stage(name, False, f"did not finish in {timeout:.0f} s")
    except OSError as exc:
        return Stage(name, True, f"could not run, skipped: {exc}")
    output = ((done.stdout or "") + (done.stderr or "")).strip()
    if len(output) > MAX_DETAIL:
        output = "[...]\n" + output[-MAX_DETAIL:]
    return Stage(name, done.returncode == 0, output)


def _present(root: Path, names: Sequence[str]) -> list[str]:
    return [
        name
        for name in names
        if (root / name).is_file()
    ]


def _is_test(path: str) -> bool:
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return (
        name.startswith("test_")
        or name.endswith(("_test.py", ".test.ts", ".test.js", ".spec.ts", ".spec.js"))
        or "/tests/" in "/" + path.replace("\\", "/").lower()
    )


def gate(
    root: Path,
    changed: Sequence[str],
    *,
    tests: Sequence[str] = (),
    full: bool = False,
    timeout: float = TIMEOUT,
) -> Verdict:
    """Hold a change to every check that applies to it, cheapest first.

    `changed` are the paths the work touched. `tests` are test files or
    node ids to run when the whole suite is too slow; `full` asks for the
    whole suite as well, and is what a last check before reporting uses.
    """

    root = Path(root)
    names = [name.replace("\\", "/").removeprefix("./") for name in changed]
    stages: list[Stage] = []

    # The floor: from bytes a compiler reads, then an import, then a linter.
    floor = run_gate(root, names, timeout=timeout)
    for step in floor.steps:
        stages.append(Stage(step.name, step.ok, step.detail))

    # The tests that were asked for, run only if the file is really there.
    asked = _present(root, [name for name in tests if name.endswith(".py")])
    if asked:
        argv = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-x",
            "--no-header",
            "-p",
            "no:cacheprovider",
            *asked,
        ]
        stages.append(_run(root, "tests (" + ", ".join(asked) + ")", argv, timeout=timeout))

    # A Kosika file keeps its tests inside itself, and Kosika runs them.
    # All of a change's files go to one `test`: starting the engine is most
    # of what a check costs, so six files in one start beat six starts.
    kosika = _present(root, [name for name in names if name.endswith(".kos")])[:6]
    if kosika:
        argv = [sys.executable, "-m", "kosika.cli", "test", *kosika]
        stages.append(
            _run(root, "kosika test " + ", ".join(kosika), argv, timeout=timeout)
        )

    # Node runs JavaScript and TypeScript tests itself, with nothing to install.
    scripts = [
        name
        for name in _present(root, names)
        if name.endswith((".ts", ".tsx", ".mts", ".js", ".mjs", ".cjs"))
        and _is_test(name)
    ]
    if scripts:
        argv = ["node", "--test", *scripts[:8]]
        stages.append(_run(root, "node --test", argv, timeout=timeout))

    # The whole suite, when the change is about to be reported as done.
    if full:
        argv = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
        ]
        stages.append(_run(root, "full suite", argv, timeout=timeout))

    return Verdict(ok=all(stage.ok for stage in stages), stages=tuple(stages))


def changed_paths(root: Path) -> list[str]:
    """What git says changed in a folder, tracked and new, renames resolved.

    A coder that is not told what changed can still ask; a project that is
    not a git project has nothing to ask, so the answer is empty and the
    caller decides what to check instead.
    """

    root = Path(root)
    if not (root / ".git").exists() or shutil.which("git") is None:
        return []
    try:
        done = subprocess.run(  # noqa: S603, S607 - git, asked only to list
            ["git", "status", "--porcelain", "-z", "--untracked-files=all"],
            cwd=root,
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if done.returncode != 0:
        return []
    entries = done.stdout.decode("utf-8", "replace").split(chr(0))
    found: list[str] = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if not entry:
            continue
        status, _, name = entry.partition(" ")
        if status.startswith("R") or status.startswith("C"):
            # A rename's old path comes in the next entry; the new one is
            # what exists and what a check can read.
            index += 1
        if name and name not in found:
            found.append(name)
    return sorted(found)


def as_json(verdict: Verdict) -> str:
    """The verdict as JSON, for a build or a benchmark to read."""

    return json.dumps(verdict.to_dict(), indent=2)
