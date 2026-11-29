"""Learned routines: a passing run's tool steps, named and replayed with no model.

G20 from the growth plan. ``trace_replay`` already proves a recorded run can be
checked without asking a provider anything; a routine takes the next step and
keeps only what is worth repeating — the ordered tool calls and the arguments
they were given — so a known task can run again through the tools alone.

A routine is learned from a trace that passes replay validation, not from a
trace that merely exists: the run has to be complete and internally consistent
before its steps are worth keeping.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .trace_replay import replay_trace

ROUTINE_VERSION = 1


class RoutineError(ValueError):
    """A routine, or the trace it came from, cannot be used."""


class RoutineMismatch(RoutineError):
    """A replayed step did not produce the result the routine was learned with."""


@dataclass(frozen=True)
class RoutineStep:
    """One tool call, with the arguments it was given and what it returned."""

    name: str
    arguments: dict[str, Any]
    result: Any = None


@dataclass(frozen=True)
class Routine:
    """A named sequence of tool steps."""

    name: str
    steps: tuple[RoutineStep, ...]
    source_trace: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise RoutineError("A routine needs a name")
        if not self.steps:
            raise RoutineError("A routine needs at least one step")
        for step in self.steps:
            if not isinstance(step.name, str) or not step.name:
                raise RoutineError("A routine step needs a tool name")
            if not isinstance(step.arguments, dict):
                raise RoutineError("A routine step's arguments must be an object")

    def to_dict(self) -> dict[str, Any]:
        return {
            "routine_version": ROUTINE_VERSION,
            "name": self.name,
            "source_trace": self.source_trace,
            "steps": [
                {"name": step.name, "arguments": step.arguments, "result": step.result}
                for step in self.steps
            ],
        }

    @classmethod
    def from_dict(cls, payload: Any) -> "Routine":
        if not isinstance(payload, dict):
            raise RoutineError("A routine file must hold an object")
        if payload.get("routine_version") != ROUTINE_VERSION:
            raise RoutineError("Unsupported routine file version")
        steps = payload.get("steps")
        if not isinstance(steps, list):
            raise RoutineError("A routine file needs a list of steps")
        return cls(
            name=payload.get("name"),
            steps=tuple(
                RoutineStep(
                    name=step.get("name"),
                    arguments=step.get("arguments"),
                    result=step.get("result"),
                )
                for step in steps
                if isinstance(step, dict)
            ),
            source_trace=payload.get("source_trace"),
        )


def learn_from_trace(trace_path: str | Path, *, name: str) -> Routine:
    """Learn the tool steps of a completed run.

    The trace is validated by :func:`replay_trace` first, so a truncated,
    inconsistent or unfinished run is refused before any step is kept. Both
    shapes are read: direct agent traces, whose steps are ``agent_tool_call``
    events, and workflow traces, whose agent steps sit in the ``agent_return``
    messages as an assistant tool call followed by its tool result.
    """
    path = Path(trace_path)
    try:
        replay_trace(path)
    except (ValueError, OSError) as error:
        raise RoutineError(f"the trace is not a passing run: {error}") from error
    events = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    steps = _steps_from_events(events)
    if not steps:
        raise RoutineError("the trace has no tool steps to learn")
    return Routine(name=name, steps=tuple(steps), source_trace=str(path))


def _steps_from_events(events: list[Any]) -> list[RoutineStep]:
    steps: list[RoutineStep] = []
    for event in events:
        if event.get("event") == "agent_tool_call":
            steps.append(
                RoutineStep(
                    name=event["name"],
                    arguments=dict(event["arguments"]),
                    result=event.get("result"),
                )
            )
        elif event.get("event") == "agent_return":
            steps.extend(_steps_from_messages(event.get("messages") or []))
    return steps


def _steps_from_messages(messages: list[Any]) -> list[RoutineStep]:
    results: dict[str, Any] = {}
    for message in messages:
        if message.get("role") == "tool" and isinstance(message.get("tool_call_id"), str):
            results[message["tool_call_id"]] = _json_or_text(message.get("content"))
    steps: list[RoutineStep] = []
    for message in messages:
        if message.get("role") != "assistant":
            continue
        for call in message.get("tool_calls") or []:
            steps.append(
                RoutineStep(
                    name=call.get("name"),
                    arguments=dict(call.get("arguments") or {}),
                    result=results.get(call.get("id")),
                )
            )
    return steps


def _json_or_text(content: Any) -> Any:
    if not isinstance(content, str):
        return content
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return content


def save_routine(routine: Routine, path: str | Path) -> None:
    """Write a routine as JSON, byte-identical for identical routines."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(routine.to_dict(), indent=2, sort_keys=True) + "\n"
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=".kosika-routine-",
            delete=False,
        ) as stream:
            temporary = stream.name
            stream.write(payload)
        os.replace(temporary, destination)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def load_routine(path: str | Path) -> Routine:
    return Routine.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def replay_routine(
    routine: Routine,
    run_tool: Callable[[str, dict[str, Any]], Any],
    *,
    check_results: bool = True,
) -> list[Any]:
    """Run a routine's steps through ``run_tool``, with no model and no agent.

    When ``check_results`` is true, each step's result is compared with the one
    recorded at learning time: a routine that no longer produces what it was
    learned with is a mismatch, not a success.
    """
    results: list[Any] = []
    for index, step in enumerate(routine.steps, start=1):
        result = run_tool(step.name, dict(step.arguments))
        if check_results and step.result is not None and not _same_json(result, step.result):
            raise RoutineMismatch(
                f"step {index} ({step.name}) returned {result!r}, "
                f"not the recorded {step.result!r}"
            )
        results.append(result)
    return results


def _same_json(left: Any, right: Any) -> bool:
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(
        right, sort_keys=True, allow_nan=False
    )
