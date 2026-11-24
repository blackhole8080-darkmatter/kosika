"""Fixture-only validation; no model fitting and no real label promotion."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from examples.virtual_models.code_ranker import dataset as subject
from kosika.execution import ExecutionControl, ExecutionLimits
from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "examples/virtual_models/code_ranker/dataset.manifest.json"


class DatasetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "checkout"
        self.root.mkdir()
        self.document: dict[str, Any] = json.loads(MANIFEST.read_text(encoding="utf-8"))
        # The shipped manifest records whatever reviews have been done so far.
        # Every test here mutates one structure at a time, so each starts from
        # an unreviewed copy; only the actual-checkout test looks at the
        # shipped review state itself.
        self.document["verification_records"] = []
        for task in self.document["tasks"]:
            task["labels"]["status"] = "PROPOSED"
            task["labels"]["verification_id"] = None
        for relative in {u["path"] for u in self.document["units"]}:
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
        self.path = self.base / "dataset.json"

    def write(self, rehash: bool = True) -> Path:
        if rehash:
            self.document["content_sha256"] = subject.manifest_content_hash(
                self.document
            )
        self.path.write_text(json.dumps(self.document), encoding="utf-8")
        return self.path

    def load(self) -> subject.Dataset:
        return subject.load_dataset(self.write(), self.root)

    def rejected(self, message: str = ".*") -> None:
        with self.assertRaisesRegex(subject.DatasetError, message):
            self.load()

    def refresh(self, relative: str) -> None:
        """Refresh only synthetic test source records after deliberate mutation."""
        data = (self.root / relative).read_bytes().replace(b"\r\n", b"\n")
        text = data.decode("utf-8")
        tree = ast.parse(text)
        functions = subject._functions(tree)
        for unit in self.document["units"]:
            if unit["path"] != relative:
                continue
            node = functions[unit["symbol"]]
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            source = "".join(
                text.splitlines(keepends=True)[start - 1 : node.end_lineno]
            )
            unit.update(
                source_id=relative + "::" + unit["symbol"],
                owner_group=subject.owner_group(relative),
                source_sha256=hashlib.sha256(data).hexdigest(),
                line_start=start,
                line_end=node.end_lineno,
                source_text=source,
                exact_quote=source,
                body_sha256=subject.body_fingerprint(source),
                imports=subject._imports(tree),
                is_test=subject._is_test(relative),
            )

    def replace_dev_body(self, near: bool = False) -> None:
        train = self.document["units"][
            3
        ]  # coder-context _score has literals and branches
        tree = ast.parse(train["source_text"])
        function = tree.body[0]
        assert isinstance(function, ast.FunctionDef)
        function.name = "_short"
        if near:
            docstring = (
                function.body[0].value
                if function.body
                and isinstance(function.body[0], ast.Expr)
                and isinstance(function.body[0].value, ast.Constant)
                and isinstance(function.body[0].value.value, str)
                else None
            )
            constants = [
                node
                for node in ast.walk(function)
                if isinstance(node, ast.Constant)
                and node is not docstring
                and type(node.value) in (int, str)
            ]
            assert constants
            constant = constants[-1]
            constant.value = (
                17 if isinstance(constant.value, int) else constant.value + " changed"
            )
        replacement = ast.unparse(tree) + "\n"
        unit = self.document["units"][7]  # skills._tokens is in dev's own file
        unit["symbol"] = "_short"
        relative = unit["path"]
        path = self.root / relative
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        lines[unit["line_start"] - 1 : unit["line_end"]] = [replacement]
        path.write_text("".join(lines), encoding="utf-8")
        self.refresh(relative)

    def test_actual_checkout_counts_and_source_grounding(self) -> None:
        result = subject.load_dataset(MANIFEST, ROOT)
        shipped = json.loads(MANIFEST.read_text(encoding="utf-8"))
        statuses = [task["labels"]["status"] for task in shipped["tasks"]]
        self.assertEqual(
            result.counts,
            {
                "tasks": 24,
                "candidates_per_task": 4,
                "pairs": 96,
                "units": 12,
                "splits": {"train": 12, "dev": 4, "test": 8},
                "proposed": statuses.count("PROPOSED"),
                "verified": statuses.count("VERIFIED"),
            },
        )
        self.assertEqual(result.counts["proposed"] + result.counts["verified"], 24)
        # A review may be recorded against the shipped manifest, but each one
        # must be bound to its own task, and only a reviewed task carries one.
        self.assertEqual(
            {record["task_id"] for record in shipped["verification_records"]},
            {
                task["task_id"]
                for task in shipped["tasks"]
                if task["labels"]["status"] == "VERIFIED"
            },
        )
        self.assertLess(MANIFEST.stat().st_size, subject.MAX_BYTES)
        self.assertEqual(len({u["path"] for u in self.document["units"]}), 12)
        split_by_path = {
            unit["path"]: next(
                task["split"]
                for task in self.document["tasks"]
                if unit["id"] in task["candidate_ids"]
            )
            for unit in self.document["units"]
        }
        self.assertEqual(len(set(split_by_path.values())), 3)
        self.assertEqual(len(split_by_path), len(self.document["units"]))
        for unit in self.document["units"]:
            self.assertLessEqual(len(unit["source_text"]), 2000)
            self.assertIn(unit["exact_quote"], unit["source_text"])

    def test_request_shapes_no_labels_or_partition_metadata(self) -> None:
        result = self.load()
        forbidden = {
            "labels",
            "relevant_ids",
            "rationale",
            "split",
            "group",
            "verification_id",
            "task_id",
            "status",
            "features",
        }
        for split, count in subject.SPLIT_COUNTS.items():
            requests = result.requests(split)
            self.assertEqual(len(requests), count)
            for item in requests:
                self.assertEqual(set(item), {"task_id", "request"})
                request = item["request"]
                self.assertEqual(
                    set(request),
                    {
                        "query",
                        "candidates",
                        "requested_symbols",
                        "named_files",
                    },
                )
                self.assertFalse(forbidden & request.keys())
                self.assertEqual(len(request["candidates"]), 4)
                for candidate in request["candidates"]:
                    self.assertEqual(
                        set(candidate),
                        {
                            "id",
                            "path",
                            "text",
                            "symbols",
                            "is_test",
                            "defines_unit",
                            "imports",
                        },
                    )
                    self.assertFalse(forbidden & candidate.keys())
                    self.assertRegex(candidate["id"], r"^c\d{3}$")
        requests = result.requests("train")
        requests[0]["request"]["candidates"][0]["text"] = "tampered copy"
        self.assertNotEqual(
            result.requests("train")[0]["request"]["candidates"][0]["text"],
            "tampered copy",
        )
        counts = result.counts
        counts["splits"]["train"] = 0
        self.assertEqual(result.counts["splits"]["train"], 12)
        with self.assertRaisesRegex(subject.DatasetError, "unknown split"):
            result.requests("all")

    def test_projection_is_independent_of_labels_and_bookkeeping(self) -> None:
        before = self.load().requests("train")[0]
        task = self.document["tasks"][0]
        original = task["labels"]["relevant_ids"]
        alternate = next(uid for uid in task["candidate_ids"] if uid not in original)
        task["labels"]["relevant_ids"] = [alternate]
        task["labels"]["rationale"] = (
            "A changed proposed judgment, not a verified label."
        )
        after_labels = self.load().requests("train")[0]
        self.assertEqual(after_labels, before)
        task["task_id"] = "bookkeeping-only-id"
        task["group"] = "bookkeeping-only-group"
        after_bookkeeping = self.load().requests("train")[0]
        self.assertEqual(after_bookkeeping["request"], before["request"])
        self.assertEqual(after_bookkeeping["task_id"], "bookkeeping-only-id")

    def test_source_hash_tampering(self) -> None:
        source = self.root / "kosika/training.py"
        source.write_bytes(source.read_bytes() + b"\n# changed snapshot\n")
        self.rejected("source hash mismatch")

    def test_manifest_digest_tampering(self) -> None:
        self.document["tasks"][0]["query"] += " changed"
        with self.assertRaisesRegex(subject.DatasetError, "manifest content digest"):
            subject.load_dataset(self.write(rehash=False), self.root)

    def test_all_reference_metadata_rechecked(self) -> None:
        original = copy.deepcopy(self.document)
        changes = {
            "line_start": 1,
            "line_end": 99999,
            "source_text": "def fake(): pass\n",
            "exact_quote": "not a source quote",
            "source_id": "forged::id",
            "owner_group": "forged",
            "body_sha256": "0" * 64,
            "source_sha256": "0" * 64,
            "symbol": "missing_symbol",
            "imports": ["invented"],
            "is_test": True,
            "defines_unit": False,
        }
        for field, value in changes.items():
            with self.subTest(field=field):
                self.document = copy.deepcopy(original)
                self.document["units"][0][field] = value
                self.rejected()

    def test_escape_and_noncanonical_paths(self) -> None:
        original = copy.deepcopy(self.document)
        for path in (
            "../training.py",
            "C:/outside.py",
            "/outside.py",
            "kosika/../training.py",
            "kosika\\training.py",
            "./a.py",
            "kosika//training.py",
        ):
            with self.subTest(path=path):
                self.document = copy.deepcopy(original)
                self.document["units"][0]["path"] = path
                self.rejected("source root escape")

    def test_symlink_guard_without_host_privileges(self) -> None:
        original = subject._link
        with patch.object(
            subject,
            "_link",
            side_effect=lambda p: p.name == "training.py" or original(p),
        ):
            self.rejected("symlink/junction")

    def test_real_source_symlink_rejected_when_supported(self) -> None:
        source = self.root / "kosika/training.py"
        outside = self.base / "outside.py"
        source.replace(outside)
        try:
            source.symlink_to(outside)
        except OSError as exc:
            self.skipTest(f"host cannot create a symlink: {exc}")
        self.rejected("symlink/junction")

    def test_symlink_root_rejected(self) -> None:
        with patch.object(subject, "_link", return_value=True):
            self.rejected("source root cannot be a symlink")

    def test_missing_source_and_bad_source_syntax(self) -> None:
        (self.root / "kosika/training.py").unlink()
        self.rejected("invalid dataset")
        (self.root / "kosika/training.py").write_text("def (broken", encoding="utf-8")
        self.rejected("invalid dataset")

    def test_duplicate_keys_and_nonfinite_json(self) -> None:
        valid = json.dumps(self.document)
        for invalid in (
            '{"schema": 1, "schema": 2}',
            valid.replace('"PROPOSED"', "NaN", 1),
            valid.replace('"PROPOSED"', "Infinity", 1),
            valid.replace('"PROPOSED"', "-Infinity", 1),
            valid.replace('"PROPOSED"', "1e9999", 1),
            valid.replace(
                '"status": "PROPOSED"', '"status": "PROPOSED", "status": "PROPOSED"', 1
            ),
        ):
            with self.subTest(payload=invalid[:60]):
                self.path.write_text(invalid, encoding="utf-8")
                with self.assertRaises(subject.DatasetError):
                    subject.load_dataset(self.path, self.root)

    def test_strict_shapes_and_types(self) -> None:
        original = copy.deepcopy(self.document)
        changes = [
            (lambda d: d.update(features=[])),
            (lambda d: d["tasks"][0].update(features=[0.0])),
            (lambda d: d["units"][0].update(score=1)),
            (lambda d: d["tasks"][0]["labels"].update(verified=True)),
            (lambda d: d["tasks"][0].update(requested_symbols="_tokens")),
            (lambda d: d["tasks"][0].update(named_files=["../outside.py"])),
            (lambda d: d["units"][0].update(line_start=True)),
            (lambda d: d["units"][0].update(is_test=0)),
            (lambda d: d["tasks"][0].update(candidate_ids=["c001"] * 4)),
            (lambda d: d["tasks"][0].update(candidate_ids=["c001", "c002", "c003"])),
            (
                lambda d: d["tasks"][0].update(
                    candidate_ids=["c001", "c002", "c003", "missing"]
                )
            ),
            (lambda d: d["tasks"][0]["labels"].update(relevant_ids=["missing"])),
            (lambda d: d["tasks"][0]["labels"].update(relevant_ids=[])),
            (lambda d: d["tasks"][0].update(split="validation")),
            (lambda d: d["tasks"][0].update(query="")),
        ]
        for index, change in enumerate(changes):
            with self.subTest(case=index):
                self.document = copy.deepcopy(original)
                change(self.document)
                self.rejected()

    def test_task_and_size_bounds(self) -> None:
        original = copy.deepcopy(self.document)
        self.document["tasks"].append(copy.deepcopy(self.document["tasks"][0]))
        self.rejected("exactly 24 tasks")
        self.document = copy.deepcopy(original)
        self.document["units"][0]["source_text"] = "x" * 2001
        self.rejected("invalid snippet")
        self.path.write_bytes(b" " * (subject.MAX_BYTES + 1))
        with self.assertRaisesRegex(subject.DatasetError, "exceeds 1 MiB"):
            subject.load_dataset(self.path, self.root)
        self.document = copy.deepcopy(original)
        source = self.root / "kosika/training.py"
        source.write_bytes(b" " * (subject.MAX_BYTES + 1))
        self.rejected("exceeds 1 MiB")

    def test_task_group_overlap(self) -> None:
        self.document["tasks"][12]["group"] = self.document["tasks"][0]["group"]
        self.rejected("cross-split overlap: task group")

    def test_duplicate_normalized_query(self) -> None:
        self.document["tasks"][12]["query"] = (
            self.document["tasks"][0]["query"].upper() + "!!!"
        )
        self.rejected("duplicate or empty normalized query")

    def test_duplicate_task_and_source_ids(self) -> None:
        original = copy.deepcopy(self.document)
        self.document["tasks"][1]["task_id"] = self.document["tasks"][0]["task_id"]
        self.rejected("duplicate task ID")
        self.document = original
        self.document["units"][1] = copy.deepcopy(self.document["units"][0])
        self.rejected("duplicate source unit ID")

    def test_cross_split_unit_reused_as_negative(self) -> None:
        for task in self.document["tasks"]:
            if task["split"] == "dev":
                task["candidate_ids"][3] = "c001"
        self.rejected("cross-split overlap")

    def test_cross_split_file_owner_overlap(self) -> None:
        unit = self.document["units"][4]
        unit.update(path="kosika/training.py", symbol="features")
        self.document["tasks"][12]["requested_symbols"] = []
        self.refresh("kosika/training.py")
        self.rejected("cross-split overlap: owner_group")

    def test_test_sibling_owner_overlap(self) -> None:
        old = "kosika/training.py"
        new = "tests/test_training.py"
        target = self.root / new
        target.parent.mkdir()
        shutil.copyfile(self.root / old, target)
        unit = self.document["units"][7]  # dev candidate with a shared basename group
        unit["path"] = new
        self.refresh(new)
        self.rejected("cross-split overlap: owner_group")

    def test_exact_ast_body_overlap_ignores_signature_and_format(self) -> None:
        self.replace_dev_body()
        self.rejected("cross-split overlap: body_sha256")

    def test_near_duplicate_body_overlap(self) -> None:
        self.replace_dev_body(near=True)
        self.rejected("cross-split near-duplicate body")

    def test_no_claim_of_complete_semantic_paraphrase_detection(self) -> None:
        self.assertIn("not complete semantic detection", subject.__doc__ or "")
        self.assertTrue(
            any("paraphrases" in line for line in self.document["limitations"])
        )
        self.assertEqual(
            subject.owner_group("kosika/foo.py"),
            subject.owner_group("tests/test_foo.py"),
        )
        self.assertEqual(
            subject.owner_group("kosika/foo.py"),
            subject.owner_group("elsewhere/foo_test.py"),
        )

    def test_frozen_candidate_pool(self) -> None:
        self.document["tasks"][1]["candidate_ids"][-1] = "c005"
        self.rejected("candidate pool must be frozen")

    def test_multiple_relevance_labels_are_supported_but_proposed(self) -> None:
        self.document["tasks"][0]["labels"]["relevant_ids"] = ["c001", "c002"]
        result = self.load()
        self.assertEqual(result.counts["proposed"], 24)
        with self.assertRaisesRegex(subject.DatasetError, "PROPOSED"):
            result.assert_training_ready()

    def test_proposed_refuses_training(self) -> None:
        with self.assertRaisesRegex(subject.DatasetError, "training refused.*PROPOSED"):
            self.load().assert_training_ready()

    def test_verified_marker_requires_explicit_separate_record(self) -> None:
        self.document["tasks"][0]["labels"].update(
            status="VERIFIED", verification_id="v1"
        )
        self.rejected("separate explicit verification record")

    def add_synthetic_review(self, task: dict[str, Any], vid: str) -> None:
        task["labels"].update(status="VERIFIED", verification_id=vid)
        units = {unit["id"]: unit for unit in self.document["units"]}
        self.document["verification_records"].append(
            {
                "id": vid,
                "task_id": task["task_id"],
                "task_sha256": subject.verification_binding(task, units),
                "relevant_ids": list(task["labels"]["relevant_ids"]),
                "method": "human_review",
                "reviewer": "SYNTHETIC TEST ONLY",
                "evidence": "Synthetic structural binding test, not a relevance review.",
            }
        )

    def test_bound_record_still_does_not_promote_other_proposed_labels(self) -> None:
        self.add_synthetic_review(self.document["tasks"][0], "v1")
        result = self.load()
        self.assertEqual(result.counts["verified"], 1)
        with self.assertRaisesRegex(subject.DatasetError, "PROPOSED"):
            result.assert_training_ready()

    def test_bound_record_rejects_query_answer_or_source_change(self) -> None:
        self.add_synthetic_review(self.document["tasks"][0], "v1")
        original = copy.deepcopy(self.document)
        self.document["tasks"][0]["query"] += " changed review subject"
        self.rejected("binding mismatch")
        self.document = copy.deepcopy(original)
        self.document["tasks"][0]["labels"]["relevant_ids"] = ["c002"]
        self.rejected("binding mismatch")
        self.document = original
        path = self.root / "kosika/training.py"
        path.write_bytes(path.read_bytes() + b"\n# new source snapshot\n")
        self.refresh("kosika/training.py")
        self.rejected("binding mismatch")

    def test_unused_or_proposed_verification_records_rejected(self) -> None:
        self.document["tasks"][0]["labels"]["verification_id"] = "v1"
        self.rejected("proposed labels cannot")
        self.document["tasks"][0]["labels"]["verification_id"] = None
        self.add_synthetic_review(self.document["tasks"][0], "v1")
        self.document["verification_records"][0]["id"] = "unbound"
        self.rejected("separate explicit verification record")

    def test_scorer_projection_bounds_and_explicit_symbol_metadata(self) -> None:
        original = copy.deepcopy(self.document)
        changes = [
            lambda d: d["tasks"][0].update(query="x" * 257),
            lambda d: d["units"][0].update(id="x" * 65),
            lambda d: d["units"][0].update(path="x" * 254 + ".py"),
            lambda d: d["units"][0].update(symbol="x" * 129),
            lambda d: d["tasks"][0].update(requested_symbols=["x" * 129]),
            lambda d: d["tasks"][0].update(
                requested_symbols=[f"s{i}" for i in range(9)]
            ),
            lambda d: d["tasks"][0].update(
                named_files=[f"file{i}.py" for i in range(5)]
            ),
            lambda d: d["tasks"][0].update(requested_symbols=["_bucket"]),
            lambda d: d["tasks"][0].update(requested_symbols=["invented"]),
        ]
        for index, change in enumerate(changes):
            with self.subTest(case=index):
                self.document = copy.deepcopy(original)
                change(self.document)
                self.rejected()
        self.document = original
        result = self.load()
        for split in subject.SPLIT_COUNTS:
            for item in result.requests(split):
                request = item["request"]
                self.assertLessEqual(len(request["query"]), 256)
                self.assertLessEqual(len(request["requested_symbols"]), 8)
                self.assertLessEqual(len(request["named_files"]), 4)
                for candidate in request["candidates"]:
                    self.assertLessEqual(len(candidate["id"]), 64)
                    self.assertLessEqual(len(candidate["path"]), 256)
                    self.assertLessEqual(len(candidate["symbols"]), 16)
                    self.assertTrue(
                        all(len(symbol) <= 128 for symbol in candidate["symbols"])
                    )
                    self.assertEqual(candidate["imports"], [])
        self.assertTrue(
            any("imports=[]" in line for line in self.document["limitations"])
        )
        self.assertTrue(
            any("paraphrases" in line for line in self.document["limitations"])
        )

    def test_all_projected_requests_run_kosika_features_under_controls(self) -> None:
        program = load_program(ROOT / "examples/virtual_models/code_ranker/ranker.kos")
        self.assertEqual(program.models, [])
        self.assertEqual(program.tools, [])
        self.assertEqual(program.agents, [])
        result = self.load()
        limits = ExecutionLimits(
            max_function_calls=1000,
            max_loop_iterations=50_000,
            max_steps=10,
            max_model_calls=1,
            max_tool_calls=1,
            deadline_seconds=5,
        )
        seen = 0
        for split in subject.SPLIT_COUNTS:
            for item in result.requests(split):
                with self.subTest(task_id=item["task_id"]):
                    control = ExecutionControl(limits)
                    batch = run(
                        program,
                        "features",
                        None,
                        inputs={"input": item["request"]},
                        limits=limits,
                        _control=control,
                    )
                    self.assertEqual(len(batch["rows"]), 4)
                    self.assertEqual(
                        [row["id"] for row in batch["rows"]],
                        [c["id"] for c in item["request"]["candidates"]],
                    )
                    for row in batch["rows"]:
                        self.assertEqual(len(row["values"]), 8)
                        self.assertTrue(
                            all(
                                math.isfinite(value) and 0 <= value <= 1
                                for value in row["values"]
                            )
                        )
                        self.assertEqual(row["values"][6], 0)
                        self.assertEqual(
                            row["named_priority"],
                            row["path"] in item["request"]["named_files"],
                        )
                    self.assertEqual(control.counts["model_calls"], 0)
                    self.assertEqual(control.counts["tool_calls"], 0)
                    seen += 1
        self.assertEqual(seen, 24)


if __name__ == "__main__":
    unittest.main()
