from __future__ import annotations

import copy
import itertools
import json
import math
import tempfile
import unittest
from pathlib import Path
from typing import Any

from kosika.ast import Program
from kosika.controls import ExecutionError
from kosika.execution import ExecutionLimits
from kosika.modules import load_program
from kosika.runtime import replay, run

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/virtual_models/code_ranker"


class CodeRankerTests(unittest.TestCase):
    program: Program
    fixture: dict[str, Any]

    @classmethod
    def setUpClass(cls) -> None:
        cls.program = load_program(EXAMPLE / "ranker.kos")
        cls.fixture = json.loads((EXAMPLE / "rank.input.json").read_text())["input"]

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.trace = Path(temporary.name) / "trace.jsonl"
        self.value = copy.deepcopy(self.fixture)

    def execute(self, workflow="rank", value=None, limits=None):
        return run(
            self.program,
            workflow,
            self.trace,
            inputs={"input": self.value if value is None else value},
            limits=limits
            or ExecutionLimits(max_loop_iterations=50_000, deadline_seconds=5),
        )

    def test_exact_vectors_and_bounded_outputs(self) -> None:
        result = self.execute("features", self.value["request"])
        self.assertEqual(result["rows"][0]["values"], [1, 0, 1, 1, 0, 1, 0, 9 / 2000])
        self.assertEqual(result["rows"][1]["values"], [0, 0, 0, 0, 0, 1, 0, 12 / 2000])
        for row in result["rows"]:
            self.assertEqual(len(row["values"]), 8)
            self.assertTrue(
                all(math.isfinite(x) and 0 <= x <= 1 for x in row["values"])
            )

    def test_path_test_and_non_definition_channels_have_exact_values(self) -> None:
        request = self.value["request"]
        candidate = request["candidates"][0]
        candidate.update(path="tests/load_test.py", is_test=True, defines_unit=False)
        result = self.execute("features", request)
        expected = [1, 0.5, 1, 1, 1, 0, 0, 9 / 2000]
        self.assertEqual(result["rows"][0]["values"], expected)
        candidate["id"] = "different-identity"
        self.assertEqual(
            self.execute("features", request)["rows"][0]["values"], expected
        )

    def test_zero_fixture_ties_are_stable_across_permutations(self) -> None:
        expected = self.execute()
        self.assertEqual(expected["status"], "fixture_untrained")
        self.assertEqual([item["score"] for item in expected["ranked"]], [0.5, 0.5])
        for candidates in itertools.permutations(self.value["request"]["candidates"]):
            self.value["request"]["candidates"] = list(candidates)
            self.assertEqual(self.execute(), expected)

    def test_known_fixture_weight_changes_score_but_is_not_training(self) -> None:
        self.value["model"]["net"]["layers"][0]["weights"][0][0] = 4
        result = self.execute()
        self.assertEqual(result["status"], "fixture_untrained")
        self.assertGreater(result["ranked"][0]["score"], result["ranked"][1]["score"])
        self.assertEqual(result["ranked"][0]["id"], "loader")
        self.assertTrue(all(0 <= item["score"] <= 1 for item in result["ranked"]))

    def test_named_priority_cannot_be_overruled_by_model_score(self) -> None:
        self.value["model"]["net"]["layers"][0]["weights"][0][0] = 1000
        self.value["request"]["named_files"] = ["src/trace.py"]
        result = self.execute()
        self.assertEqual(result["ranked"][0]["id"], "trace")
        self.assertTrue(result["ranked"][0]["named_priority"])
        self.assertLess(result["ranked"][0]["score"], result["ranked"][1]["score"])
        self.value["request"]["named_files"] = ["src/loader.py"]
        features = self.execute("features", self.value["request"])
        self.assertEqual(features["rows"][1]["values"][6], 1)

    def test_candidate_ids_are_not_features_and_labels_are_not_input_fields(
        self,
    ) -> None:
        first = self.execute("features", self.value["request"])
        self.value["request"]["candidates"][0]["id"] = "completely-different"
        second = self.execute("features", self.value["request"])
        self.assertEqual(first["rows"][0]["values"], second["rows"][0]["values"])
        for field in ("label", "split", "verified", "task_id", "relevant_ids"):
            request = copy.deepcopy(self.value["request"])
            request[field] = "forbidden"
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.execute("features", request)

    def test_model_shape_state_and_numeric_bounds_fail_closed(self) -> None:
        cases = []
        for key, value in (("schema", "wrong"), ("state", "trained")):
            item = copy.deepcopy(self.fixture)
            item["model"][key] = value
            cases.append(item)
        for width in (0, 7, 9):
            item = copy.deepcopy(self.fixture)
            item["model"]["net"]["layers"][0]["weights"][0] = [0] * width
            cases.append(item)
        item = copy.deepcopy(self.fixture)
        item["model"]["net"]["layers"] = []
        cases.append(item)
        for number in (True, float("nan"), float("inf"), 1001):
            item = copy.deepcopy(self.fixture)
            item["model"]["net"]["layers"][0]["weights"][0][0] = number
            cases.append(item)
        for index, item in enumerate(cases):
            with (
                self.subTest(index=index),
                self.assertRaises((ValueError, RuntimeError)),
            ):
                self.execute(value=item)

    def test_request_and_metadata_bounds_fail_closed(self) -> None:
        original = self.value["request"]
        cases = []
        for query in (" ", "x" * 257):
            item = copy.deepcopy(original)
            item["query"] = query
            cases.append(item)
        for candidates in (
            [],
            [original["candidates"][0]] * 5,
            [original["candidates"][0]] * 2,
        ):
            item = copy.deepcopy(original)
            item["candidates"] = candidates
            cases.append(item)
        for field, value in (
            ("text", " "),
            ("text", "x" * 2001),
            ("symbols", ["x"] * 17),
            ("imports", ["x.py"] * 17),
            ("is_test", "false"),
        ):
            item = copy.deepcopy(original)
            item["candidates"][0][field] = value
            cases.append(item)
        for field, value in (
            ("requested_symbols", ["x"] * 9),
            ("named_files", ["x.py"] * 5),
        ):
            item = copy.deepcopy(original)
            item[field] = value
            cases.append(item)
        for index, item in enumerate(cases):
            with (
                self.subTest(index=index),
                self.assertRaises((ValueError, RuntimeError)),
            ):
                self.execute("features", item)

    def test_logical_paths_cannot_escape_and_do_not_access_sources(self) -> None:
        for path in (
            "../outside.py",
            "/outside.py",
            "C:/outside.py",
            "src\\outside.py",
            "src//outside.py",
        ):
            item = copy.deepcopy(self.value["request"])
            item["candidates"][0]["path"] = path
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                self.execute("features", item)
        self.assertEqual(self.program.tools, [])
        self.assertEqual(self.program.models, [])
        self.assertEqual(self.program.agents, [])

    def test_fixture_weights_survive_json_roundtrip_and_trace_replays(self) -> None:
        expected = self.execute()
        self.assertEqual(replay(self.trace), expected)
        self.assertEqual(
            self.execute(value=json.loads(json.dumps(self.value))), expected
        )
        events = [json.loads(line) for line in self.trace.read_text().splitlines()]
        self.assertEqual(events[-1]["execution"]["used"]["model_calls"], 0)
        self.assertEqual(events[-1]["execution"]["used"]["tool_calls"], 0)

    def test_manifest_requests_rank_with_fixture_only_and_no_authority(self) -> None:
        from examples.virtual_models.code_ranker.dataset import load_dataset

        dataset = load_dataset(EXAMPLE / "dataset.manifest.json", ROOT)
        seen = 0
        for split in ("train", "dev", "test"):
            for item in dataset.requests(split):
                with self.subTest(task_id=item["task_id"]):
                    result = self.execute(
                        value={"request": item["request"], "model": self.value["model"]}
                    )
                    self.assertEqual(result["status"], "fixture_untrained")
                    self.assertEqual(
                        [row["id"] for row in result["ranked"]],
                        sorted(row["id"] for row in result["ranked"]),
                    )
                    self.assertTrue(
                        all(row["score"] == 0.5 for row in result["ranked"])
                    )
                    last = json.loads(self.trace.read_text().splitlines()[-1])
                    self.assertEqual(last["execution"]["used"]["model_calls"], 0)
                    self.assertEqual(last["execution"]["used"]["tool_calls"], 0)
                    seen += 1
        self.assertEqual(seen, 24)

    def test_feature_work_respects_execution_budget(self) -> None:
        with self.assertRaises(ExecutionError) as caught:
            self.execute(limits=ExecutionLimits(max_loop_iterations=1))
        self.assertEqual(caught.exception.code, "budget")
        last = json.loads(self.trace.read_text().splitlines()[-1])
        self.assertEqual(last["event"], "run_failed")
        self.assertEqual(last["error"]["code"], "budget")
