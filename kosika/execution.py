"""Whole-run cooperative controls; never interrupt or retry in-flight effects."""

from __future__ import annotations

import math
import threading
import time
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
    # Tokens the models may use in the whole run, as the providers report
    # them. None means no token limit. Set by a workflow's `budget N tokens`.
    max_tokens: int | None = None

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
        if self.max_tokens is not None and (
            type(self.max_tokens) is not int or not 1 <= self.max_tokens <= 100_000_000
        ):
            raise ValueError("max_tokens must be an integer from 1 to 100000000")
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
        elif kind == "tokens":
            current = values["max_tokens"]
            values["max_tokens"] = (
                int(amount) if current is None else min(current, int(amount))
            )
        else:
            values[f"max_{kind}"] = min(values[f"max_{kind}"], int(amount))
    return ExecutionLimits(**values)


class ExecutionControl:
    def __init__(self, limits: ExecutionLimits, cancel: threading.Event | None = None):
        self.limits = limits
        self.cancel = cancel if cancel is not None else threading.Event()
        self.started = time.monotonic()
        # The lessons of learning steps, when the host keeps any.
        self.lessons: Any = None
        # What `step` units have made this run; see kosika.remembered.
        self.remembered: Any = None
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
        # Tokens the models have used so far, as their providers report them.
        # Counted only when the run has a token limit.
        self.tokens = 0
        self.scope: tuple[str, ...] = ()
        self.failure_stack: list[str] = []

    def checkpoint(self) -> None:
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
        self.counts[kind] += 1

    def count_tokens(self, response: ModelResponse, limit: int) -> None:
        """Add what one answer cost. A run with a token limit stops when the
        limit is reached, so it can pass it by at most the one answer that
        crosses it. An answer that does not say what it cost stops the run:
        a limit that cannot be counted is not a limit."""

        usage = response.usage
        total = None if usage is None else usage.total_tokens
        if total is None and usage is not None:
            if usage.prompt_tokens is not None and usage.completion_tokens is not None:
                total = usage.prompt_tokens + usage.completion_tokens
        if type(total) is not int or total < 0:
            raise ExecutionError(
                "usage_unknown",
                "The model did not say how many tokens it used, so the token budget cannot be kept",
            )
        self.tokens += total
        if self.tokens > limit:
            raise ExecutionError(
                "budget", f"token budget of {limit} exceeded: {self.tokens} used"
            )

    def restore(self, used: dict[str, Any]) -> None:
        """Restore counters at a durable checkpoint."""
        for kind in self.counts:
            value = used.get(kind, 0)
            maximum = getattr(self.limits, f"max_{kind}")
            if type(value) is not int or not 0 <= value <= maximum:
                raise ExecutionError("journal_invalid", f"Invalid {kind} checkpoint")
            self.counts[kind] = value

    def snapshot(self) -> dict[str, Any]:
        limits = asdict(self.limits)
        if limits["max_tokens"] is None:
            # Left out when unset, so a trace that never used a token limit
            # reads as it always has.
            del limits["max_tokens"]
        return {
            "limits": limits,
            "used": dict(self.counts),
            "function_stack": list(self.failure_stack),
            "elapsed_seconds": max(0.0, time.monotonic() - self.started),
        }

    def provider(self, provider: ModelProvider) -> ModelProvider:
        if isinstance(provider, _ExecutionProvider) and provider.control is self:
            return provider
        return _ExecutionProvider(provider, self)


class _ExecutionProvider:
    def __init__(self, provider: ModelProvider, control: ExecutionControl):
        self.provider, self.control = provider, control

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.control.consume("model_calls")
        limit = self.control.limits.max_tokens
        if limit is not None and self.control.tokens >= limit:
            raise ExecutionError("budget", f"token budget of {limit} is used up")
        result = self.provider.complete(request)
        self.control.checkpoint()
        if limit is not None:
            self.control.count_tokens(result, limit)
        return result
