import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kosika import cli
from kosika.manifest import load_manifest
from kosika.model import ModelResponse, ModelToolCall, ScriptedModelProvider

ROOT = Path(__file__).parents[1]
SERVER = ROOT / "examples" / "mcp_host_server.py"
MANIFEST = ROOT / "examples" / "mcp_manifest.json"
MOCK_SOURCE = ROOT / "examples" / "test_host.kos"
LIVE_SOURCE = ROOT / "examples" / "test_host_live.kos"


class CliCoverageTests(unittest.TestCase):
    def call_cli(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["kosika", *arguments]),
            contextlib.redirect_stdout(output),
        ):
            result = cli.main()
        return result, output.getvalue()

    def call_cli_error(self, *arguments: str) -> tuple[int, str]:
        error = io.StringIO()
        with (
            patch.object(sys, "argv", ["kosika", *arguments]),
            contextlib.redirect_stderr(error),
        ):
            result = cli.main()
        return result, error.getvalue()

    def test_top_level_usage_lists_all_recent_commands(self) -> None:
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["kosika", "--help"]),
            contextlib.redirect_stdout(output),
            self.assertRaises(SystemExit) as caught,
        ):
            cli.main()
        self.assertEqual(caught.exception.code, 0)
        usage = output.getvalue().split("positional arguments:", 1)[0]
        self.assertIn("diagnostics-coverage", usage)
        self.assertIn("editor", usage)
        self.assertNotIn("city", usage)
        self.assertIn("benchmark", usage)
        self.assertIn("corpus", usage)

    def test_top_level_usage_covers_every_registered_command(self) -> None:
        """The usage list is derived, so it cannot omit a registered command.

        A spot-check list of names is what let `benchmark` and `corpus` ship
        invisible in `--help`; this asserts the whole registered set instead.
        """

        parser = cli.build_parser()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            parser.print_help()
        usage = output.getvalue().split("positional arguments:", 1)[0]
        action = next(
            item
            for item in parser._actions
            if isinstance(item, argparse._SubParsersAction)
        )
        for command in action.choices:
            self.assertIn(command, usage)

    def test_check_run_and_replay_commands(self) -> None:
        result, output = self.call_cli("check", str(MOCK_SOURCE))
        self.assertEqual(result, 0)
        self.assertIn("OK:", output)

        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.jsonl"
            journal = Path(directory) / "workflow.sqlite"
            result, output = self.call_cli(
                "run",
                str(MOCK_SOURCE),
                "--trace",
                str(trace),
                "--journal",
                str(journal),
                "--binding-id",
                "fixture-v1",
            )
            self.assertEqual(result, 0)
            self.assertIn("Trace:", output)
            self.assertTrue(trace.exists())

            result, output = self.call_cli("replay", str(trace))
            self.assertEqual(result, 0)
            self.assertIn("'mount': '/'", output)
            self.assertIn("'used_percent': 42.0", output)

    def test_run_result_json_round_trips_as_verified_workflow_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            program = root / "pipeline.kos"
            program.write_text(
                "record Value { value: Number }\n"
                "record Other { value: Number }\n"
                "fn increment(v: Value) -> Value { return {value: v.value + 1} }\n"
                "workflow produce(input: Value) -> Value { result = increment(input) }\n"
                "workflow consume(input: Value) -> Value { result = increment(input) }\n"
                "workflow wrong(input: Other) -> Other { result = {value: input.value} }\n",
                encoding="utf-8",
            )
            source_input = root / "input.json"
            source_input.write_text('{"input":{"value":3}}', encoding="utf-8")
            first_result = root / "first.json"
            code, _ = self.call_cli(
                "run",
                str(program),
                "--workflow",
                "produce",
                "--input",
                str(source_input),
                "--trace",
                str(root / "first.trace.jsonl"),
                "--result-json",
                str(first_result),
            )
            self.assertEqual(code, 0)
            envelope = json.loads(first_result.read_text(encoding="utf-8"))
            self.assertEqual(envelope["schema"], "kosika.run-result/v1")
            self.assertEqual(envelope["workflow"], "produce")
            self.assertEqual(envelope["inputs"], {"input": {"value": 3}})
            self.assertEqual(envelope["result"], {"value": 4})
            self.assertEqual(len(envelope["inputs_sha256"]), 64)
            self.assertEqual(len(envelope["result_sha256"]), 64)
            original_envelope = first_result.read_text(encoding="utf-8")

            next_result = root / "next.json"
            code, _ = self.call_cli(
                "run",
                str(program),
                "--workflow",
                "consume",
                "--input-result",
                str(first_result),
                "--trace",
                str(root / "next.trace.jsonl"),
                "--result-json",
                str(next_result),
            )
            self.assertEqual(code, 0)
            self.assertEqual(
                json.loads(next_result.read_text(encoding="utf-8"))["result"],
                {"value": 5},
            )
            code, error = self.call_cli_error(
                "run",
                str(program),
                "--workflow",
                "wrong",
                "--input-result",
                str(first_result),
            )
            self.assertEqual(code, 2)
            self.assertIn("source output type", error)

            envelope["result"]["value"] = 40
            first_result.write_text(json.dumps(envelope), encoding="utf-8")
            code, error = self.call_cli_error(
                "run",
                str(program),
                "--workflow",
                "consume",
                "--input-result",
                str(first_result),
            )
            self.assertEqual(code, 2)
            self.assertIn("digest does not match its typed result", error)

            envelope = json.loads(original_envelope)
            envelope["inputs"]["input"]["value"] = 99
            first_result.write_text(json.dumps(envelope), encoding="utf-8")
            code, error = self.call_cli_error(
                "run",
                str(program),
                "--workflow",
                "consume",
                "--input-result",
                str(first_result),
            )
            self.assertEqual(code, 2)
            self.assertIn("digest does not match its inputs", error)

    def test_agent_command_runs_with_deterministic_provider(self) -> None:
        provider = ScriptedModelProvider(
            [
                ModelResponse(tool_calls=(ModelToolCall("call-1", "check_disk", {}),)),
                ModelResponse(content="Disk usage is 42 percent."),
            ]
        )
        with patch.object(cli, "OpenAICompatibleProvider", return_value=provider):
            result, output = self.call_cli(
                "agent",
                str(MOCK_SOURCE),
                "--agent",
                "monitor",
                "--task",
                "Check the disk",
                "--model",
                "test-model",
            )
        self.assertEqual(result, 0)
        self.assertIn("Plan hash:", output)
        self.assertIn("Disk usage is 42 percent.", output)
        self.assertIn("Model steps: 2", output)
        self.assertEqual(len(provider.requests), 2)

    def test_agent_command_runs_typed_offline_fixtures(self) -> None:
        result, output = self.call_cli(
            "agent",
            str(ROOT / "examples" / "research_agent.kos"),
            "--agent",
            "researcher",
            "--input",
            str(ROOT / "examples" / "research_agent_input.json"),
            "--model-fixture",
            str(ROOT / "examples" / "research_agent_models.json"),
            "--tool-fixture",
            str(ROOT / "examples" / "research_agent_tools.json"),
        )
        self.assertEqual(result, 0)
        self.assertIn('"answer": "The notes schedule launch for June 1."', output)
        self.assertIn('"sources": [', output)
        self.assertIn("Model steps: 2", output)

    def test_agent_command_resumes_completed_journal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "agent.sqlite"
            first_provider = ScriptedModelProvider(
                [ModelResponse(content="durable result")]
            )
            with patch.object(
                cli, "OpenAICompatibleProvider", return_value=first_provider
            ):
                result, output = self.call_cli(
                    "agent",
                    str(MOCK_SOURCE),
                    "--agent",
                    "monitor",
                    "--task",
                    "Check the disk",
                    "--model",
                    "test-model",
                    "--journal",
                    str(journal),
                    "--binding-id",
                    "test-model-v1",
                )
            self.assertEqual(result, 0)
            self.assertIn("durable result", output)
            status_result, status_output = self.call_cli(
                "journal", str(journal), "--format", "json"
            )
            status = json.loads(status_output)
            self.assertEqual(status_result, 0)
            self.assertEqual(status["kind"], "agent")
            self.assertEqual(status["agent"]["state"], "completed")
            self.assertNotIn("durable result", status_output)
            text_result, text_output = self.call_cli("journal", str(journal))
            self.assertEqual(text_result, 0)
            self.assertIn("State: completed", text_output)

            resumed_provider = ScriptedModelProvider(
                [ModelResponse(content="must not be called")]
            )
            with patch.object(
                cli, "OpenAICompatibleProvider", return_value=resumed_provider
            ):
                result, output = self.call_cli(
                    "agent",
                    str(MOCK_SOURCE),
                    "--agent",
                    "monitor",
                    "--task",
                    "Check the disk",
                    "--model",
                    "test-model",
                    "--journal",
                    str(journal),
                    "--binding-id",
                    "test-model-v1",
                    "--resume",
                )
            self.assertEqual(result, 0)
            self.assertIn("durable result", output)
            self.assertEqual(resumed_provider.requests, [])

    def test_agent_command_uses_declared_deployment_without_model_flag(self) -> None:
        source = """
        record Request { prompt: Text }
        record Result { ok: Bool }
        model planner {
          input: Request
          output: Result
          deployment: "declared-model"
          parameters: { temperature: 0.1 max_output_tokens: 64 }
        }
        agent planner_agent { model: planner can: [] cannot: [] }
        """
        provider = ScriptedModelProvider([ModelResponse(content='{"ok": true}')])
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "planner.kos"
            input_path = Path(directory) / "request.json"
            trace_path = Path(directory) / "agent-trace.jsonl"
            source_path.write_text(source, encoding="utf-8")
            input_path.write_text('{"prompt": "Plan"}', encoding="utf-8")
            with patch.object(
                cli, "OpenAICompatibleProvider", return_value=provider
            ) as factory:
                result, output = self.call_cli(
                    "agent",
                    str(source_path),
                    "--agent",
                    "planner_agent",
                    "--input",
                    str(input_path),
                    "--trace",
                    str(trace_path),
                    "--task",
                    "Plan",
                )
            replay_result, replay_output = self.call_cli("replay", str(trace_path))
            self.assertEqual(replay_result, 0)
            self.assertIn("'ok': True", replay_output)
        self.assertEqual(result, 0)
        self.assertIn('"ok": true', output)
        factory.assert_called_once_with(
            "http://localhost:11434/v1",
            "declared-model",
            # A key set on this computer is passed on, so the test asks for the
            # same key the command would have found rather than for none.
            api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
        )
        self.assertEqual(provider.requests[0].temperature, 0.1)

    def test_agent_command_requires_both_approval_hashes(self) -> None:
        with (
            patch.object(
                sys,
                "argv",
                [
                    "kosika",
                    "agent",
                    str(MOCK_SOURCE),
                    "--agent",
                    "monitor",
                    "--task",
                    "Check",
                    "--model",
                    "test-model",
                    "--approval-plan-hash",
                    "old-plan-only",
                ],
            ),
            self.assertRaises(SystemExit) as incomplete_approval,
        ):
            cli.main()
        self.assertEqual(incomplete_approval.exception.code, 2)

    def test_agent_command_requires_model_configuration(self) -> None:
        with (
            patch.dict("os.environ", {}, clear=True),
            patch.object(
                sys,
                "argv",
                [
                    "kosika",
                    "agent",
                    str(MOCK_SOURCE),
                    "--agent",
                    "monitor",
                    "--task",
                    "Check the disk",
                ],
            ),
            self.assertRaises(SystemExit) as missing_model,
        ):
            cli.main()
        self.assertEqual(missing_model.exception.code, 2)

    def test_run_rejects_incomplete_live_mcp_arguments(self) -> None:
        with (
            patch.object(
                sys,
                "argv",
                [
                    "kosika",
                    "run",
                    str(MOCK_SOURCE),
                    "--mcp-server",
                    str(SERVER),
                ],
            ),
            self.assertRaises(SystemExit) as missing_manifest,
        ):
            cli.main()
        self.assertEqual(missing_manifest.exception.code, 2)

        with (
            patch.object(
                sys,
                "argv",
                [
                    "kosika",
                    "run",
                    str(MOCK_SOURCE),
                    "--mcp-manifest",
                    str(MANIFEST),
                ],
            ),
            self.assertRaises(SystemExit) as missing_server,
        ):
            cli.main()
        self.assertEqual(missing_server.exception.code, 2)

    def test_live_run_and_manifest_subcommands(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            generated = Path(directory) / "generated.json"
            result, output = self.call_cli(
                "manifest",
                "generate",
                "--mcp-server",
                str(SERVER),
                "--output",
                str(generated),
            )
            self.assertEqual(result, 0)
            self.assertIn("Generated manifest", output)
            self.assertEqual(load_manifest(generated), load_manifest(MANIFEST))

            result, output = self.call_cli(
                "manifest",
                "validate",
                str(generated),
                "--mcp-server",
                str(SERVER),
            )
            self.assertEqual(result, 0)
            self.assertIn("Valid manifest", output)

            result, output = self.call_cli(
                "manifest",
                "diff",
                str(generated),
                "--mcp-server",
                str(SERVER),
            )
            self.assertEqual(result, 0)
            self.assertIn("No drift", output)

            result, output = self.call_cli(
                "manifest",
                "diff",
                str(generated),
                "--mcp-server",
                str(SERVER),
                "--json",
            )
            self.assertEqual(result, 0)
            self.assertFalse(json.loads(output)["drift"])

            result, output = self.call_cli(
                "manifest",
                "check",
                str(generated),
                "--mcp-server",
                str(SERVER),
                "--json",
            )
            self.assertEqual(result, 0)
            self.assertFalse(json.loads(output)["drift"])

            drifted_data = json.loads(generated.read_text(encoding="utf-8"))
            drifted_data["server"]["version"] = "9.9.9"
            drifted = Path(directory) / "drifted.json"
            drifted.write_text(json.dumps(drifted_data), encoding="utf-8")
            result, output = self.call_cli(
                "manifest",
                "check",
                str(drifted),
                "--mcp-server",
                str(SERVER),
            )
            self.assertEqual(result, 1)
            self.assertIn("MCP manifest drift detected", output)

            trace = Path(directory) / "live-trace.jsonl"
            result, output = self.call_cli(
                "run",
                str(LIVE_SOURCE),
                "--trace",
                str(trace),
                "--mcp-server",
                str(SERVER),
                "--mcp-manifest",
                str(generated),
            )
            self.assertEqual(result, 0)
            self.assertNotIn("error", output.lower())
            trace_events = [
                json.loads(line)
                for line in trace.read_text(encoding="utf-8").splitlines()
            ]
            tool_return = next(
                event for event in trace_events if event["event"] == "tool_return"
            )
            self.assertEqual(tool_return["transport"], "stdio")

    def test_run_rejects_invalid_inputs_and_approval_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            invalid_input = root / "invalid-input.json"
            invalid_input.write_text("[]", encoding="utf-8")
            result, error = self.call_cli_error(
                "run", str(MOCK_SOURCE), "--input", str(invalid_input)
            )
            self.assertEqual(result, 2)
            self.assertIn("JSON object", error)

            journal = root / "journal.jsonl"
            result, error = self.call_cli_error(
                "run", str(MOCK_SOURCE), "--journal", str(journal)
            )
            self.assertEqual(result, 2)
            self.assertIn("journal with --binding-id", error)

            result, error = self.call_cli_error(
                "run", str(MOCK_SOURCE), "--binding-id", "worker"
            )
            self.assertEqual(result, 2)
            self.assertIn("journal with --binding-id", error)

            approval = root / "approval.json"
            approval.write_text(json.dumps({"plan_hash": "only-one"}), encoding="utf-8")
            result, error = self.call_cli_error(
                "run",
                str(MOCK_SOURCE),
                "--journal",
                str(journal),
                "--binding-id",
                "worker",
                "--approval-record",
                str(approval),
            )
            self.assertEqual(result, 2)
            self.assertIn("Approval record needs", error)

    def test_cli_rejects_an_invalid_model_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_fixture = root / "model.json"
            model_fixture.write_text(json.dumps({"writer": []}), encoding="utf-8")
            result, error = self.call_cli_error(
                "run",
                str(MOCK_SOURCE),
                "--model-fixture",
                str(model_fixture),
            )
            self.assertEqual(result, 2)
            self.assertIn("requires a nonempty list", error)


if __name__ == "__main__":
    unittest.main()
