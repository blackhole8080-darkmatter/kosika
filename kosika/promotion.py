"""A run the program accepted, written down as a task it must keep passing.

The second rung of what this project can learn. A trace already holds the
model's answers and what the program made of them, but not the inputs the run
was given — a trace is written to be replayed, not re-run. Given those inputs,
a finished run becomes a learning task (`kosika.learning-tasks/v1`), which
`kosika learn-eval` runs twice: cold, with the answers written in, and warm,
from what the lessons kept. An edit that breaks either one fails there instead
of at the next real request.

Promoting is deliberately narrow. It takes a trace that finished, whose run
never asked for approval it did not get, whose model answers are records, and
it refuses rather than guesses when the answer is not there. Naming the same
trace twice is how a run that repeated itself is pinned: every trace given
must have produced the same result, or nothing is written.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Sequence

from .learning_evaluation import TASKS_SCHEMA, _read_tasks

#: Fixtures a task may hold for one model, as `learn-eval` allows.
MAX_RESPONSES = 16
_TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_UNFINISHED = ("run_failed", "run_cancelled", "run_paused")


class PromotionError(ValueError):
    """A trace cannot stand as a task, or the task it makes does not read."""


def _slug(text: str) -> str:
    """A task id from a workflow name: safe, lowercase, and stable."""

    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:56] or "task"


def _events(path: Path) -> list[dict[str, Any]]:
    try:
        items = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, ValueError) as exc:
        raise PromotionError(f"Cannot read trace {path.name}: {exc}") from exc
    if any(not isinstance(item, dict) for item in items):
        raise PromotionError(f"Trace {path.name} is not a JSON object stream")
    return items


def read_run(trace: str | Path) -> dict[str, Any]:
    """The workflow, the result and the model answers of one finished run.

    Answers are kept in the order they were given, per model, because that is
    the order a cold run asks for its fixtures in.
    """

    path = Path(trace)
    events = _events(path)
    unfinished = next(
        (event for event in events if event.get("event") in _UNFINISHED), None
    )
    if unfinished is not None:
        raise PromotionError(
            f"{path.name} did not finish ({unfinished.get('event')}), so it "
            "proves nothing to keep"
        )
    completed = [event for event in events if event.get("event") == "run_complete"]
    if not completed:
        raise PromotionError(f"{path.name} has no completed run in it")
    last = completed[-1]
    result = last.get("result")
    if not isinstance(result, dict):
        raise PromotionError(f"{path.name} finished without a record to expect")
    answers: dict[str, list[dict[str, Any]]] = {}
    learned = 0
    for event in events:
        if event.get("event") != "model_return":
            continue
        if isinstance(event.get("learned"), dict):
            learned += 1
        model = str(event.get("model") or "")
        answer = event.get("result")
        if not model or not isinstance(answer, dict):
            raise PromotionError(f"{path.name} has a model answer that is not a record")
        answers.setdefault(model, []).append(answer)
    if not answers:
        raise PromotionError(f"{path.name} asked no model, so there is nothing to pin")
    for model, values in answers.items():
        if len(values) > MAX_RESPONSES:
            raise PromotionError(
                f"{path.name} asked {model} {len(values)} times; a task holds "
                f"at most {MAX_RESPONSES} answers per model"
            )
    workflow = str(last.get("workflow") or "")
    if not workflow:
        raise PromotionError(f"{path.name} does not say which workflow ran")
    return {
        "workflow": workflow,
        "result": result,
        "answers": answers,
        "learned": learned,
        "trace": path.name,
    }


def promoted_task(
    traces: Sequence[str | Path], inputs: dict[str, Any], *, task_id: str = ""
) -> dict[str, Any]:
    """The task a set of traces of the same request makes, or why it cannot."""

    if not isinstance(inputs, dict):
        raise PromotionError("The inputs of a run must be a JSON object")
    if not traces:
        raise PromotionError("No trace was given")
    runs = [read_run(trace) for trace in traces]
    workflows = {run["workflow"] for run in runs}
    if len(workflows) != 1:
        raise PromotionError(
            "The traces are of different workflows: " + ", ".join(sorted(workflows))
        )
    results = {json.dumps(run["result"], sort_keys=True) for run in runs}
    if len(results) != 1:
        raise PromotionError(
            "The traces of the same request finished with different results, "
            "so there is nothing settled to pin"
        )
    workflow = runs[0]["workflow"]
    name = task_id or _slug(workflow)
    if not _TASK_ID.fullmatch(name):
        raise PromotionError(
            f"{name!r} is not a task id: letters, digits, dots, dashes and "
            "underscores, up to 64 of them"
        )
    return {
        "workflow": workflow,
        "task": {
            "id": name,
            "inputs": inputs,
            "expected": runs[0]["result"],
            "responses": runs[0]["answers"],
        },
        "learned": sum(run["learned"] for run in runs),
        "traces": len(runs),
    }


def promote(
    traces: Sequence[str | Path],
    inputs: dict[str, Any],
    out: str | Path,
    *,
    task_id: str = "",
) -> dict[str, Any]:
    """Write the task and read it back with the reader `learn-eval` uses.

    A file that its own reader refuses is not left behind: a broken fixture
    that looks kept is worse than none.
    """

    made = promoted_task(traces, inputs, task_id=task_id)
    payload = {
        "schema": TASKS_SCHEMA,
        "workflow": made["workflow"],
        "tasks": [made["task"]],
    }
    path = Path(out)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        workflow, tasks = _read_tasks(path)
    except (OSError, ValueError) as exc:
        path.unlink(missing_ok=True)
        raise PromotionError(f"The task written back does not read: {exc}") from exc
    return {
        "path": str(path),
        "workflow": workflow,
        "task": tasks[0],
        "learned": made["learned"],
        "traces": made["traces"],
    }


def promote_to_text(written: dict[str, Any]) -> str:
    """The result as a few aligned lines a person can read."""

    task = written["task"]
    models = ", ".join(
        f"{name} x{len(values)}" for name, values in task["responses"].items()
    )
    return "\n".join(
        (
            f"{'traces read':<16}: {written['traces']}",
            f"{'workflow':<16}: {written['workflow']}",
            f"{'task':<16}: {task['id']}",
            f"{'answers pinned':<16}: {models}",
            f"{'from lessons':<16}: {written['learned']}",
            f"{'wrote':<16}: {written['path']}",
        )
    )
