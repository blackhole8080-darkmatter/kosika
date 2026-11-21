from __future__ import annotations

import copy
import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from kosika import cli
from kosika.artifact_calls import bind_artifact_model
from kosika.controls import ControlledProvider, ExecutionError, ModelLimits
from kosika.execution import ExecutionControl, ExecutionLimits, current_model_execution
from kosika.model import ChatMessage, ModelProviderError, ModelRequest, ModelTool
from kosika.model_artifacts import KosikaArtifactStore
from kosika.modules import load_program
from kosika.run_results import write_run_result_json
from kosika.runtime import replay, run

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/virtual_models/tiny_char_model.kos"
EXAMPLE = ROOT / "examples/virtual_models/sample_artifact.kos"
INPUTS = {"input": {"prefix": "a", "tokens": 7}}


class ArtifactCallTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = KosikaArtifactStore(self.root)
        self.artifact = json.loads(SOURCE.with_suffix(".artifact.json").read_text())[
            "result"
        ]
        self.export = self.root / "export.json"
        self.write_export(self.artifact)
        self.digest = self.store.register("tiny", self.export, SOURCE)
        self.program = load_program(EXAMPLE)
        self.trace = self.root / "trace.jsonl"
        self.bindings = self.bind()
        self.provider = self.bindings["local_sampler"]

    def write_export(self, artifact: dict) -> None:
        write_run_result_json(self.export, load_program(SOURCE), "main", {}, artifact)

    def bind(self, **overrides):
        options = dict(
            root=self.root,
            name="tiny",
            digest=self.digest,
            policy_hash=self.store.policy_hash,
        )
        options.update(overrides)
        return bind_artifact_model(self.program, "local_sampler", **options)

    def execute(self, workflow="main", **kwargs):
        return run(
            self.program,
            workflow,
            self.trace,
            inputs=INPUTS,
            model_bindings=self.bindings,
            **kwargs,
        )

    def events(self):
        return [json.loads(line) for line in self.trace.read_text().splitlines()]

    def test_typed_call_returns_pins_and_replays_without_storage(self) -> None:
        self.bindings["local_sampler"] = ControlledProvider(self.provider)
        result = self.execute()
        self.assertEqual(
            result,
            {
                "generated": "abababab",
                "snapshot_digest": self.digest,
                "policy_hash": self.store.policy_hash,
            },
        )
        used = self.events()[-1]["execution"]["used"]
        self.assertEqual(used["model_calls"], 1)
        self.assertEqual(used["tool_calls"], 0)
        self.assertGreater(used["loop_iterations"], 0)
        self.assertGreater(used["function_calls"], 0)
        self.assertGreater(used["steps"], 1)
        self.assertIsNone(current_model_execution())
        with patch.object(
            self.provider.store,
            "sample_pinned",
            side_effect=AssertionError("replay called store"),
        ):
            self.assertEqual(replay(self.trace), result)

    def test_two_calls_are_orchestrated_by_kosika_and_charge_parent_model_budget(
        self,
    ) -> None:
        self.assertEqual(self.execute("twice")["generated"], "abababababababa")
        self.assertEqual(self.events()[-1]["execution"]["used"]["model_calls"], 2)
        with self.assertRaises(ExecutionError) as caught:
            self.execute("twice", limits=ExecutionLimits(max_model_calls=1))
        self.assertEqual(caught.exception.code, "budget")
        self.assertEqual(self.events()[-1]["error"]["code"], "budget")

    def test_parent_loop_function_and_step_budgets_cannot_reset_in_model(self) -> None:
        for limits in (
            ExecutionLimits(max_loop_iterations=1),
            ExecutionLimits(max_function_calls=1),
            ExecutionLimits(max_steps=1),
        ):
            with (
                self.subTest(limits=limits),
                self.assertRaises(ExecutionError) as caught,
            ):
                self.execute(limits=limits)
            self.assertEqual(caught.exception.code, "budget")
            self.assertIsNone(current_model_execution())
        self.execute()
        used = self.events()[-1]["execution"]["used"]["loop_iterations"]
        with self.assertRaises(ExecutionError):
            self.execute("twice", limits=ExecutionLimits(max_loop_iterations=used))

    def test_stricter_per_call_budget_is_not_weakened_by_large_parent_budget(
        self,
    ) -> None:
        from kosika import model_artifacts

        with (
            patch.object(
                model_artifacts,
                "ARTIFACT_LIMITS",
                ExecutionLimits(max_loop_iterations=1),
            ),
            self.assertRaises(ExecutionError) as caught,
        ):
            self.execute()
        self.assertEqual(caught.exception.code, "budget")

    def test_cancellation_and_deadline_reach_inflight_kosika_inference(self) -> None:
        for mode in ("cancel", "deadline"):
            cancel = threading.Event()
            snapshot = self.provider.store._snapshot

            def after_snapshot(*args, **kwargs):
                result = snapshot(*args, **kwargs)
                if mode == "cancel":
                    cancel.set()
                else:
                    control = args[2]
                    control.parent.started -= 10
                return result

            with (
                self.subTest(mode=mode),
                patch.object(
                    self.provider.store, "_snapshot", side_effect=after_snapshot
                ),
                self.assertRaises(ExecutionError) as caught,
            ):
                self.execute(cancel=cancel, limits=ExecutionLimits(deadline_seconds=5))
            expected = "cancelled" if mode == "cancel" else "deadline"
            self.assertEqual(caught.exception.code, expected)
            self.assertEqual(self.events()[-1]["error"]["code"], expected)
            self.assertIsNone(current_model_execution())

    def test_binding_does_not_follow_changed_active_revision(self) -> None:
        changed = copy.deepcopy(self.artifact)
        changed["evaluation"]["note"] = "replacement active revision"
        self.write_export(changed)
        new_digest = self.store.register("tiny", self.export, SOURCE)
        self.assertNotEqual(new_digest, self.digest)
        self.assertEqual(self.execute()["snapshot_digest"], self.digest)
        missing = self.bind(digest="0" * 64)
        with self.assertRaises(ModelProviderError):
            run(self.program, "main", self.trace, inputs=INPUTS, model_bindings=missing)

    def test_pin_mismatch_and_tampering_fail_closed(self) -> None:
        for pins in (
            {"policy_hash": "0" * 64},
            {"digest": "../outside"},
            {"name": "../outside"},
        ):
            with self.subTest(pins=pins), self.assertRaises(ValueError):
                self.bind(**pins)
        path = self.store.root / "tiny/revisions" / f"{self.digest}.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ModelProviderError):
            self.execute()
        self.assertEqual(self.events()[-1]["event"], "run_failed")
        self.assertIsNone(current_model_execution())

    def test_wrong_types_and_agent_grants_are_refused_before_model_execution(
        self,
    ) -> None:
        source = EXAMPLE.read_text()
        wrong = self.root / "wrong.kos"
        wrong.write_text(
            source.replace(
                'import "std/artifact_call.kos"',
                "record ArtifactSampleRequest { prefix: Text tokens: Number }\nrecord ArtifactSampleResponse { generated: Text }",
            )
        )
        with self.assertRaisesRegex(ValueError, "exact sampling"):
            bind_artifact_model(
                load_program(wrong),
                "local_sampler",
                root=self.root,
                name="tiny",
                digest=self.digest,
                policy_hash=self.store.policy_hash,
            )
        agent_source = self.root / "agent.kos"
        agent_source.write_text(source + "\nagent forbidden { model: local_sampler }\n")
        with self.assertRaisesRegex(ValueError, "workflow-only"):
            bind_artifact_model(
                load_program(agent_source),
                "local_sampler",
                root=self.root,
                name="tiny",
                digest=self.digest,
                policy_hash=self.store.policy_hash,
            )
        with self.assertRaisesRegex(ValueError, "undeclared"):
            bind_artifact_model(
                self.program,
                "unknown",
                root=self.root,
                name="tiny",
                digest=self.digest,
                policy_hash=self.store.policy_hash,
            )
        with self.assertRaises(PermissionError):
            self.provider.complete(ModelRequest(messages=()))

    def test_sampler_refuses_chat_tools_retries_and_smaller_output_cap(self) -> None:
        request = ModelRequest(
            messages=(
                ChatMessage("system", "schema"),
                ChatMessage("user", json.dumps(INPUTS["input"])),
            ),
            json_object=True,
            schema=self.provider.output_schema,
        )
        invalid = (
            replace(request, tools=(ModelTool("shell", "forbidden", {}),)),
            replace(request, json_object=False),
            replace(request, schema={}),
            replace(
                request, messages=(*request.messages, ChatMessage("user", "retry"))
            ),
            replace(request, model="remote-model"),
            replace(request, temperature=0.5),
            replace(request, stop=("stop",)),
            replace(request, max_output_tokens=1),
        )
        wrapped = ExecutionControl(ExecutionLimits()).provider(self.provider)
        for bad in invalid:
            with (
                self.subTest(request=bad),
                patch.object(
                    self.provider.store,
                    "sample_pinned",
                    side_effect=AssertionError("inference reached"),
                ),
                self.assertRaises(ModelProviderError),
            ):
                wrapped.complete(bad)
            self.assertIsNone(current_model_execution())

        response = wrapped.complete(replace(request, max_output_tokens=7))
        self.assertEqual(json.loads(response.content or "")["generated"], "abababab")
        self.assertIsNone(current_model_execution())

    def test_local_deadline_covers_validation_and_inference_without_reset(self) -> None:
        clock = [0.0]
        original = self.provider.store._execute
        controls = []

        def phase(workflow, value, control=None):
            controls.append(control)
            if workflow == "infer_artifact":
                clock[0] = 6.0
            result = original(workflow, value, control)
            if workflow == "validate_artifact":
                clock[0] = 4.5
            return result

        with (
            patch("kosika.execution.time.monotonic", side_effect=lambda: clock[0]),
            patch.object(self.provider.store, "_execute", side_effect=phase),
            self.assertRaises(ExecutionError) as caught,
        ):
            self.execute(limits=ExecutionLimits(deadline_seconds=30))
        self.assertEqual(caught.exception.code, "deadline")
        self.assertEqual(len(controls), 2)
        self.assertIs(controls[0], controls[1])
        self.assertEqual(self.events()[-1]["error"]["code"], "deadline")
        self.assertIsNone(current_model_execution())

    def test_provider_configuration_cannot_widen_sampling_grant(self) -> None:
        model = self.program.models[0]
        for changed in (
            replace(model, plain=True),
            replace(model, deployment="remote"),
            replace(model, instruction="write code"),
            replace(model, config=(("base", "remote"),)),
        ):
            with (
                self.subTest(model=changed),
                self.assertRaisesRegex(ValueError, "workflow-only"),
            ):
                bind_artifact_model(
                    replace(self.program, models=[changed]),
                    "local_sampler",
                    root=self.root,
                    name="tiny",
                    digest=self.digest,
                    policy_hash=self.store.policy_hash,
                )

    def test_invalid_input_is_rejected_without_inference(self) -> None:
        for value in (
            {"prefix": "a", "tokens": True},
            {"prefix": "a", "tokens": 1, "extra": 1},
        ):
            with (
                self.subTest(value=value),
                patch.object(
                    self.provider.store,
                    "sample_pinned",
                    side_effect=AssertionError("called"),
                ),
                self.assertRaises(ValueError),
            ):
                run(
                    self.program,
                    "main",
                    self.trace,
                    inputs={"input": value},
                    model_bindings=self.bindings,
                )
        for value in (
            {"prefix": "a", "tokens": 129},
            {"prefix": "a" * 129, "tokens": 1},
            {"prefix": "a", "tokens": 1.5},
        ):
            with (
                self.subTest(value=value),
                self.assertRaises((ModelProviderError, ExecutionError)),
            ):
                run(
                    self.program,
                    "main",
                    self.trace,
                    inputs={"input": value},
                    model_bindings=self.bindings,
                )

    def test_no_implicit_authority_and_no_false_token_accounting(self) -> None:
        with self.assertRaises(PermissionError):
            run(self.program, "main", self.trace, inputs=INPUTS)
        self.bindings["local_sampler"] = ControlledProvider(
            self.provider, ModelLimits(max_tokens=10)
        )
        with self.assertRaises(ExecutionError) as caught:
            self.execute()
        self.assertEqual(caught.exception.code, "usage_unknown")
        self.assertIsNone(current_model_execution())

    def cli_run(self, *extra):
        input_path = self.root / "input.json"
        input_path.write_text(json.dumps(INPUTS))
        args = [
            "kosika",
            "run",
            str(EXAMPLE),
            "--input",
            str(input_path),
            "--trace",
            str(self.trace),
            "--vmos-root",
            str(self.root),
            *extra,
        ]
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.argv", args), redirect_stdout(out), redirect_stderr(err):
            code = cli.main()
        return code, out.getvalue(), err.getvalue()

    def test_cli_explicit_grant_and_conflicting_provider_modes(self) -> None:
        grant = [
            "--artifact-model",
            "local_sampler",
            "tiny",
            self.digest,
            self.store.policy_hash,
        ]
        code, output, error = self.cli_run(*grant)
        self.assertEqual(code, 0, error)
        self.assertIn("abababab", output)
        for extra in (
            ["--model", "must-not-be-contacted"],
            ["--env", "missing"],
            ["--model-fixture", "missing.json"],
        ):
            with self.subTest(extra=extra):
                code, _, error = self.cli_run(*grant, *extra)
                self.assertEqual(code, 2)
                self.assertTrue(
                    "exclusive" in error or "cannot be used with --env" in error
                )
