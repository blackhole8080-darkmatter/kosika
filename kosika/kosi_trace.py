"""A coder run's trace, for Kosi's wider view: read only.

The orb shows a run trace at a glance (kosi_think_art.kos). This is the same
idea laid out wide for one coder run: each step the run really took, and,
behind each, exactly what the run kept on disk:

    Request          request.txt, word for word
    Coder worked     what the coder said, and how long it took (report.md)
    <file>           that file's part of change.patch, the exact diff
    <check>          the check's output (report.md keeps it for a failed check)
    Keep             kept, waiting for your Keep, or not offered

Where the run kept nothing, the step says "Not run" (or says what is
missing), never a guess. Nothing here writes, runs or asks a model, and the
trace offers no action: Keep's status is a step, and Keep itself stays in
the Coders part, where it asks the approval gate for a card.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

NOT_RUN = "Not run"
MOST = 200_000  # characters of one step's text shown


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _sections(report: str) -> dict[str, str]:
    """report.md's '## name' sections, by name, as written by develop.kos."""

    out: dict[str, str] = {}
    name, lines = "", []  # type: str, list[str]
    for line in report.splitlines():
        if line.startswith("## "):
            if name:
                out[name] = "\n".join(lines).strip()
            name, lines = line[3:].strip(), []
        elif name:
            lines.append(line)
    if name:
        out[name] = "\n".join(lines).strip()
    return out


def _diffs(patch: str) -> dict[str, str]:
    """change.patch cut into one diff per file, by its path."""

    out: dict[str, str] = {}
    for part in re.split(r"(?m)^(?=diff --git )", patch):
        head = re.match(r"diff --git a/(\S+) b/(\S+)", part)
        if head:
            out[head.group(2)] = part.rstrip("\n")
    return out


def _step(sid: str, label: str, state: str, kind: str, text: str) -> dict[str, str]:
    return {"id": sid, "label": label, "state": state, "kind": kind, "text": text[:MOST]}


def run_trace(folder: Path, waiting: bool | None = None) -> dict[str, Any]:
    """Every step one coder run took, with what it kept. waiting: whether the
    run waits for your Keep (coders.waiting); None reads it from the folder."""

    request = _read(folder / "request.txt")
    report = _read(folder / "report.md")
    patch = _read(folder / "change.patch")
    kept = _read(folder / "kept.txt")
    sections = _sections(report) if report else {}
    steps = [_step("request", "Request", "ok" if request else "", "text",
                   request.strip() if request else NOT_RUN + ": the run kept no request.txt")]

    if report is None:
        steps.append(_step("coder", "Coder at work", "", "text", NOT_RUN + " yet: the run has no report, so it is still working or stopped early."))
        return {"run": folder.name, "title": (request or folder.name).strip()[:200], "passed": None, "steps": steps}

    third = report.splitlines()[2] if len(report.splitlines()) > 2 else ""
    passed = "passed its checks" in third
    said = sections.get("What the coder said", "")
    steps.append(_step("coder", "Coder worked", "ok", "text", (third + "\n\n" + said).strip() or NOT_RUN))

    files = [line[2:].strip() for line in sections.get("Files changed", "").splitlines() if line.startswith("- ")]
    files = [f for f in files if f != "(none)"]
    diffs = _diffs(patch) if patch else {}
    if not files:
        steps.append(_step("files", "Files changed", "bad", "text", "The coder changed no file."))
    for i, name in enumerate(files):
        diff = diffs.get(name) or next((d for p, d in diffs.items() if p.endswith(name) or name.endswith(p)), None)
        steps.append(_step(f"file{i}", name, "ok" if diff else "", "diff",
                           diff if diff else NOT_RUN + ": change.patch has no diff for this file."))

    checks = [line[2:].strip() for line in sections.get("Checked afterwards", "").splitlines() if line.startswith("- ")]
    for i, line in enumerate(checks):
        if line == "nothing to check":
            steps.append(_step("check", "Checks", "", "output", NOT_RUN + ": no test or Go file changed, so nothing was checked."))
            continue
        ok = line.startswith("PASS ")
        name = line.split(" ", 1)[1] if " " in line else line
        kept_out = sections.get(name, "")
        fenced = re.search(r"```[^\n]*\n(.*?)\n?```", kept_out, re.S)  # develop.kos fences the output
        out = (fenced.group(1) if fenced else kept_out).strip()
        text = out if out else ("Passed. The run keeps a check's output only when it fails." if ok else NOT_RUN + ": the report kept no output.")
        steps.append(_step(f"check{i}", name, "ok" if ok else "bad", "output", text))
    if not passed:
        why = next((l[len("Why it did not pass: "):] for l in report.splitlines() if l.startswith("Why it did not pass: ")), "")
        steps.append(_step("verdict", "Did not pass", "bad", "text", why or "did not pass"))

    if kept is not None:
        steps.append(_step("keep", "Kept", "ok", "text", kept.strip() or "Kept."))
    else:
        wait = waiting if waiting is not None else (passed and bool(patch and patch.strip()))
        steps.append(_step("keep", "Waiting for Keep" if wait else "Not kept", "" if wait else "bad", "text",
                           "Waits for your Keep in Coders, where it asks first: a card shows exactly what it does, and it runs once on your yes."
                           if wait else "Not offered: only a run that passed and changed something can be kept."))
    return {"run": folder.name, "title": (request or folder.name).strip()[:200], "passed": passed, "steps": steps}


def trace(run: str, work: Path | None = None) -> dict[str, Any]:
    """The trace of the run named run, found only among the coder runs in the
    work folder (a name, never a path)."""

    from . import coders

    work = work or coders.work_folder()
    folder = next((p for p in coders._runs(work) if p.name == run), None)
    if folder is None:
        return {"run": run, "error": "No coder run called " + repr(run)}
    waiting = None
    try:
        waiting = run in {r["run"] for r in coders.waiting(work)}
    except Exception:
        pass
    return run_trace(folder, waiting)
