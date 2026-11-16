"""A refused model call keeps its reason when its fallback takes over."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from kosika.checker import check
from kosika.controls import ControlledProvider
from kosika.model import ModelProviderError, ModelResponse
from kosika.parser import parse
from kosika.runtime import run

SOURCE = """
record Ask { text: Text }
record Said { text: Text }

model scribe {
  input: Ask
  output: Said as text
}

workflow main() -> Said {
  said = use_model scribe("say something") otherwise {text: "nothing"}
}
"""


class Refusing:
    def complete(self, request: Any) -> ModelResponse:
        raise ModelProviderError("Model provider returned HTTP 402: no credit")


class ProviderFallbackTests(unittest.TestCase):
    def run_it(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        program = parse(SOURCE)
        check(program)
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / "trace.jsonl"
            got = run(
                program,
                "main",
                trace,
                model_bindings={"scribe": ControlledProvider(Refusing())},
            )
            events = [
                json.loads(line)
                for line in trace.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        return got, events

    def test_the_fallback_still_answers(self) -> None:
        got, _ = self.run_it()
        self.assertEqual(got, {"text": "nothing"})

    def test_the_refusal_and_its_reason_are_in_the_trace(self) -> None:
        _, events = self.run_it()
        fell = [event for event in events if event.get("event") == "step_fell_back"]
        self.assertEqual(len(fell), 1, events)
        self.assertEqual(fell[0]["step"], "said")
        self.assertEqual(fell[0]["code"], "provider")
        self.assertIn("HTTP 402", fell[0]["message"])
