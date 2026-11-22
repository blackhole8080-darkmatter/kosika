"""A refused model call keeps its reason when its fallback takes over."""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from kosika.checker import check
from kosika.controls import ControlledProvider
from kosika.durable import ExecutionSession
from kosika.model import ModelProviderError, ModelResponse, ScriptedModelProvider
from kosika.parser import parse
from kosika.runtime import run
from kosika.trace_replay import replay_events

# The native engine, when this machine has one, so the same trace is replayed
# by both. `KOSIKA_NATIVE` names it when it is not on PATH.
NATIVE = os.environ.get("KOSIKA_NATIVE") or shutil.which("kosika-native")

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

# A step whose fallback answers, then a step that runs after it: what a
# journal has to keep when the run is resumed.
SESSION_SOURCE = """
record Claim { text: Text }
record Verdict { ok: Bool note: Text }

model writer { input: Claim output: Verdict }
model second { input: Claim output: Verdict }

fn pass(claim: Claim) -> Verdict {
  return {ok: true note: "by code"}
}

workflow guarded(claim: Claim) -> Verdict {
  answer = use_model writer(text: claim.text) otherwise pass(claim)
}

workflow main(claim: Claim) -> Verdict {
  kept = use_model writer(text: claim.text) otherwise pass(claim)
  later = use_model second(text: claim.text)
}
"""


class Refusing:
    def complete(self, request: Any) -> ModelResponse:
        raise ModelProviderError("Model provider returned HTTP 402: no credit")


class Refused(BaseHTTPRequestHandler):
    """A model server that cannot answer: every request is a 500."""

    def do_POST(self) -> None:
        body = b'{"error": "no model here"}'
        self.send_response(500)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


class CrashingSession(ExecutionSession):
    """Dies reaching a step, as a process would, leaving the journal as it was."""

    def start(self, scope: tuple[str, ...], mutation: str | None, arguments: Any):
        if scope[-1] == "later":
            raise RuntimeError("simulated crash before 'later'")
        return super().start(scope, mutation, arguments)


def trace_events(trace: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in trace.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def fell_back_events(trace: Path) -> list[dict[str, Any]]:
    return [
        event for event in trace_events(trace) if event.get("event") == "step_fell_back"
    ]


def answer(note: str) -> ModelResponse:
    return ModelResponse(content=json.dumps({"ok": True, "note": note}))


def stopped() -> ScriptedModelProvider:
    """A provider that cannot answer, wrapped as a host wraps a live one: the
    failure is `ExecutionError("provider")`, not the scripted provider's own."""

    return ControlledProvider(ScriptedModelProvider([]))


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

    def test_its_trace_replays(self) -> None:
        got, events = self.run_it()
        self.assertEqual(replay_events(events), got)

    @unittest.skipUnless(NATIVE, "no native engine on this machine")
    def test_the_same_trace_replays_in_each_engine(self) -> None:
        got, events = self.run_it()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "provider_fallback.jsonl"
            path.write_text(
                "".join(json.dumps(event) + "\n" for event in events),
                encoding="utf-8",
            )
            replayed = subprocess.run(
                [NATIVE, "replay", str(path)], capture_output=True, text=True
            )
        self.assertEqual(replayed.returncode, 0, replayed.stderr)
        self.assertEqual(ast.literal_eval(replayed.stdout.strip()), got)

    @unittest.skipUnless(NATIVE, "no native engine on this machine")
    def test_a_native_run_resumes_without_its_model_server(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            program = folder / "job.kos"
            program.write_text(SESSION_SOURCE, encoding="utf-8")
            given = folder / "claim.json"
            given.write_text(
                json.dumps({"claim": {"text": "a claim"}}), encoding="utf-8"
            )
            journal = folder / "run.json"
            server = HTTPServer(("127.0.0.1", 0), Refused)
            threading.Thread(target=server.serve_forever, daemon=True).start()

            def drive(trace: Path) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [
                        NATIVE,
                        "run",
                        str(program),
                        "--workflow",
                        "guarded",
                        "--input",
                        str(given),
                        "--journal",
                        str(journal),
                        "--binding-id",
                        "provider-fallback",
                        "--model",
                        "gpt",
                        "--model-url",
                        f"http://127.0.0.1:{server.server_address[1]}/v1",
                        "--trace",
                        str(trace),
                    ],
                    capture_output=True,
                    text=True,
                )

            try:
                first = drive(folder / "first.jsonl")
            finally:
                server.shutdown()
                server.server_close()
            self.assertEqual(first.returncode, 0, first.stderr)
            # The server is down: only the journal can answer this step now.
            second = drive(folder / "resumed.jsonl")
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertIn("by code", second.stdout)
            # The resumed run says why the step fell back, in the provider's
            # own words: the journal kept them.
            self.assertEqual(
                fell_back_events(folder / "first.jsonl"),
                fell_back_events(folder / "resumed.jsonl"),
            )
            self.assertEqual(
                [event["step"] for event in fell_back_events(folder / "resumed.jsonl")],
                ["answer"],
            )
            # The reference reads the native trace it left, reason and all.
            self.assertEqual(
                replay_events(trace_events(folder / "resumed.jsonl"))["note"],
                "by code",
            )
            replayed = subprocess.run(
                [NATIVE, "replay", str(folder / "resumed.jsonl")],
                capture_output=True,
                text=True,
            )
        self.assertEqual(replayed.returncode, 0, replayed.stderr)

    def resumed_after_a_provider_stop(
        self,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], ScriptedModelProvider, dict]:
        """Run until `kept` falls back, then resume from its journal: the
        answer, the resumed run's trace, the model `kept` would ask, and what
        the first run left in the journal."""

        program = parse(SESSION_SOURCE)
        check(program)
        journal = Path(tempfile.mkdtemp()) / "run.sqlite"
        first = CrashingSession(str(journal), binding_id="provider-fallback")
        with self.assertRaises(RuntimeError):
            run(
                program,
                "main",
                None,
                inputs={"claim": {"text": "a claim"}},
                model_bindings={"writer": stopped(), "second": stopped()},
                session=first,
            )
        states = {tuple(row["step"]): row["state"] for row in first.inspect()}

        again = ScriptedModelProvider([answer("a model answer")])
        later = ScriptedModelProvider([answer("the second answer")])
        trace = Path(tempfile.mkdtemp()) / "resumed.jsonl"
        out = run(
            program,
            "main",
            trace,
            inputs={"claim": {"text": "a claim"}},
            model_bindings={"writer": again, "second": later},
            session=ExecutionSession(str(journal), binding_id="provider-fallback"),
        )
        events = [
            json.loads(line)
            for line in trace.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return out, events, again, states

    def test_a_resumed_run_keeps_the_step_whose_model_failed(self) -> None:
        out, _, again, states = self.resumed_after_a_provider_stop()
        self.assertEqual(states[("main", "kept")], "completed")
        self.assertEqual(out["note"], "the second answer")
        self.assertEqual(again.requests, [], "the kept step's model was asked again")

    def test_a_resumed_run_says_why_the_step_fell_back(self) -> None:
        out, events, _, _ = self.resumed_after_a_provider_stop()
        fell = [event for event in events if event.get("event") == "step_fell_back"]
        self.assertEqual(len(fell), 1, events)
        self.assertEqual(fell[0]["step"], "kept")
        self.assertEqual(fell[0]["code"], "provider")
        self.assertIn("no response left", fell[0]["message"])
        self.assertEqual(replay_events(events), out)
