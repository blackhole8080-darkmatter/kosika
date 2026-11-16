"""A trace says why a model call failed, so a refusal is never a quiet zero."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def benchmark():
    spec = importlib.util.spec_from_file_location(
        "coder_benchmark", ROOT / "benchmarks" / "coder" / "run.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TraceTests(unittest.TestCase):
    def trace(self, *events: str) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "run.jsonl"
        path.write_text("\n".join(events) + "\n", encoding="utf-8")
        return path

    def test_a_provider_refusal_is_read_from_the_trace(self) -> None:
        module = benchmark()
        path = self.trace(
            '{"event": "run_start"}',
            '{"event": "step_fell_back", "step": "answer", '
            '"code": "provider", "message": "Model provider returned HTTP 402"}',
        )
        self.assertEqual(
            module.provider_failure(path), "Model provider returned HTTP 402"
        )

    def test_a_fallback_for_another_reason_is_not_a_refusal(self) -> None:
        module = benchmark()
        path = self.trace(
            '{"event": "run_start"}',
            '{"event": "step_fell_back", "step": "answer", '
            '"code": "checkpoint_mismatch", "message": "the trace moved"}',
        )
        self.assertEqual(module.provider_failure(path), "")

    def test_a_run_that_never_asked_a_model_says_so(self) -> None:
        module = benchmark()
        path = self.trace(
            '{"event": "run_start"}',
            '{"event": "run_complete", "execution": {"used": {"model_calls": 0}}}',
        )
        self.assertEqual(module.model_calls(path), 0)
        self.assertEqual(module.provider_failure(path), "")

    def test_a_missing_trace_is_unknown_not_zero(self) -> None:
        module = benchmark()
        missing = Path(tempfile.gettempdir()) / "kosika-no-such-trace.jsonl"
        self.assertEqual(module.model_calls(missing), -1)
        self.assertEqual(module.provider_failure(missing), "")
