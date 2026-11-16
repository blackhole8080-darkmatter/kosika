"""Whole-run cooperative controls; never interrupt or retry in-flight effects."""

from __future__ import annotations

import math
import threading
import time
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from typing import Any

from .controls import ExecutionError
from .model import ModelProvider, ModelRequest, ModelResponse


@dataclass(frozen=True)
class ExecutionLimits:
    max_function_calls: int = 10_000
    max_steps: int = 10_000
    max_model_calls: int = 64
    max_tool_calls: int = 256
    deadline_seconds: float | None = None
    # Passes through `for`, `repeat`, and `while` bodies, counted over the
    # whole run. This is what keeps a loop without its own limit bounded.
    max_loop_iterations: int = 1_000_000

    def __post_init__(self) -> None:
        for name in (
            "max_function_calls",
            "max_steps",
            "max_model_calls",
            "max_tool_calls",
            "max_loop_iterations",
        ):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= 1_000_000:
                raise ValueError(f"{name} must be an integer from 1 to 1000000")
        if self.deadline_seconds is not None and (
            type(self.deadline_seconds) not in (int, float)
            or not math.isfinite(self.deadline_seconds)
            or self.deadline_seconds <= 0
        ):
            raise ValueError("deadline_seconds must be finite and positive")


def within_budget(
    limits: ExecutionLimits, budget: tuple[tuple[str, int | float], ...]
) -> ExecutionLimits:
    """The limits for a run of a workflow that declares `budget`.

    A program's budget can only lower a limit. Whoever runs the program keeps
    every limit they set; the stricter of the two always applies.
    """

    values = asdict(limits)
    for kind, amount in budget:
        if kind == "seconds":
            current = values["deadline_seconds"]
            values["deadline_seconds"] = (
                float(amount) if current is None else min(current, float(amount))
            )
        else:
            values[f"max_{kind}"] = min(values[f"max_{kind}"], int(amount))
    return ExecutionLimits(**values)


class ExecutionControl:
    def __init__(
        self,
        limits: ExecutionLimits,
        cancel: threading.Event | None = None,
        *,
        parent: ExecutionControl | None = None,
    ):
        self.limits = limits
        self.parent = parent
        self.cancel = cancel if cancel is not None else threading.Event()
        self.started = time.monotonic()
        # The lessons of learning steps, when the host keeps any.
        self.lessons: Any = None
        # The Mind layer's hooks, when the host brings one; see kosika.mind.
        self.mind: Any = None
        self.counts = dict.fromkeys(
            (
                "function_calls",
                "steps",
                "model_calls",
                "tool_calls",
                "loop_iterations",
            ),
            0,
        )
        self.scope: tuple[str, ...] = ()
        self.failure_stack: list[str] = []

    def checkpoint(self) -> None:
        if self.parent is not None:
            self.parent.checkpoint()
        if self.cancel.is_set():
            raise ExecutionError("cancelled", "Execution was cancelled")
        if (
            self.limits.deadline_seconds is not None
            and time.monotonic() - self.started >= self.limits.deadline_seconds
        ):
            raise ExecutionError("deadline", "Execution deadline exceeded")

    def consume(self, kind: str) -> None:
        self.checkpoint()
        maximum = getattr(self.limits, f"max_{kind}")
        if self.counts[kind] >= maximum:
            label = (
                "Pure function call"
                if kind == "function_calls"
                else kind.replace("_", " ")
            )
            raise ExecutionError("budget", f"{label} budget exceeds {maximum}")
        if self.parent is not None:
            self.parent.consume(kind)
        self.counts[kind] += 1

    def restore(self, used: dict[str, Any]) -> None:
        """Restore counters at a durable checkpoint."""
        for kind in self.counts:
            value = used.get(kind, 0)
            maximum = getattr(self.limits, f"max_{kind}")
            if type(value) is not int or not 0 <= value <= maximum:
                raise ExecutionError("journal_invalid", f"Invalid {kind} checkpoint")
            self.counts[kind] = value

    def snapshot(self) -> dict[str, Any]:
        return {
            "limits": asdict(self.limits),
            "used": dict(self.counts),
            "function_stack": list(self.failure_stack),
            "elapsed_seconds": max(0.0, time.monotonic() - self.started),
        }

    def provider(self, provider: ModelProvider) -> ModelProvider:
        if isinstance(provider, _ExecutionProvider) and provider.control is self:
            return provider
        return _ExecutionProvider(provider, self)


_MODEL_EXECUTION: ContextVar[ExecutionControl | None] = ContextVar(
    "kosika_model_execution", default=None
)


def current_model_execution() -> ExecutionControl | None:
    """Scoped to a runtime model call, including its accounting wrappers."""
    return _MODEL_EXECUTION.get()


class _ExecutionProvider:
    def __init__(self, provider: ModelProvider, control: ExecutionControl):
        self.provider, self.control = provider, control

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.control.consume("model_calls")
        token = _MODEL_EXECUTION.set(self.control)
        try:
            result = self.provider.complete(request)
            self.control.checkpoint()
            return result
        finally:
            _MODEL_EXECUTION.reset(token)
