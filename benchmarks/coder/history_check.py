"""Put a commit's own tests back, then run them.

    python history_check.py <commit> tests/test_x.py ...

A history task's folder is the commit's parent, so the tests it holds are
the ones from before the change. The commit's versions are written over
them first: a change that edits the tests instead of making them pass is
then judged on the real ones, as a hidden test would judge it.

The exit status is pytest's, so run.py scores the task without knowing how
it is judged.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

#: benchmarks/coder/history_check.py -> the project it belongs to.
REPO = Path(__file__).resolve().parents[2]


def restore(commit: str, path: str) -> bool:
    """Put the commit's version of one file into the attempt's folder."""

    done = subprocess.run(  # noqa: S603, S607 - git, asked to read one file
        ["git", "-C", str(REPO), "show", f"{commit}:{path}"],
        capture_output=True,
        timeout=60,
    )
    if done.returncode != 0:
        return False
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(done.stdout)
    return True


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: history_check.py <commit> <test path> ...")
        return 2
    commit, *paths = sys.argv[1:]
    kept = [path for path in paths if restore(commit, path)]
    if not kept:
        print("none of the commit's test files could be restored")
        return 1
    ran = subprocess.run(  # noqa: S603 - this interpreter's pytest
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-x",
            "--no-header",
            "-p",
            "no:cacheprovider",
            *kept,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    said = ((ran.stdout or "") + (ran.stderr or "")).strip().splitlines()
    print("\n".join(said[-25:]))
    return ran.returncode


if __name__ == "__main__":
    sys.exit(main())
