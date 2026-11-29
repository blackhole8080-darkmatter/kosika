"""G20: a passing run becomes a named routine that replays with no model."""

import json
import tempfile
import unittest
from pathlib import Path

from examples import document_assistant
from examples.document_assistant import run_assistant
from kosika.routines import (
    Routine,
    RoutineError,
    RoutineMismatch,
    learn_from_trace,
    load_routine,
    replay_routine,
    save_routine,
)

DOCS = Path(document_assistant.__file__).parent / "documents"


def passing_trace(directory: str) -> Path:
    trace = Path(directory) / "trace.jsonl"
    run_assistant("approval", DOCS, trace)
    return trace


class RoutineTests(unittest.TestCase):
    def test_learns_a_named_routine_from_a_passing_run(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            trace = passing_trace(directory)
            routine = learn_from_trace(trace, name="answer-with-docs")
        self.assertEqual(routine.name, "answer-with-docs")
        self.assertTrue(routine.steps, "the run used at least one tool")
        self.assertEqual(routine.steps[0].name, "search_docs")
        self.assertIsInstance(routine.steps[0].arguments, dict)

    def test_a_routine_replays_through_tools_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            routine = learn_from_trace(passing_trace(directory), name="answer")
        calls = []

        def run_tool(name, arguments):
            calls.append((name, arguments))
            index = len(calls) - 1
            return routine.steps[index].result

        results = replay_routine(routine, run_tool)
        self.assertEqual(len(calls), len(routine.steps))
        self.assertEqual(len(results), len(routine.steps))
        self.assertEqual(calls[0][0], "search_docs")

    def test_a_step_that_changed_is_a_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            routine = learn_from_trace(passing_trace(directory), name="answer")
        with self.assertRaises(RoutineMismatch):
            replay_routine(routine, lambda name, arguments: {"hits": []})

    def test_a_routine_survives_a_round_trip_byte_for_byte(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            routine = learn_from_trace(passing_trace(directory), name="answer")
            first = Path(directory) / "routines" / "answer.json"
            second = Path(directory) / "routines" / "answer-copy.json"
            save_routine(routine, first)
            save_routine(load_routine(first), second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(load_routine(first), routine)

    def test_a_trace_that_does_not_pass_replay_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            trace = passing_trace(directory)
            lines = trace.read_text(encoding="utf-8").splitlines()
            trace.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
            with self.assertRaises(RoutineError):
                learn_from_trace(trace, name="answer")

    def test_a_run_without_tools_has_nothing_to_learn(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            trace = passing_trace(directory)
            events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
            for event in events:
                if event.get("event") != "agent_return":
                    continue
                for message in event.get("messages") or []:
                    message["tool_calls"] = []
            trace.write_text(
                "\n".join(json.dumps(event, sort_keys=True) for event in events) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(RoutineError):
                learn_from_trace(trace, name="answer")

    def test_a_routine_needs_a_name_and_a_step(self) -> None:
        with self.assertRaises(RoutineError):
            Routine(name="", steps=())
        with self.assertRaises(RoutineError):
            Routine(name="empty", steps=())


if __name__ == "__main__":
    unittest.main()
