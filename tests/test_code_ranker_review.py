"""Review-recording tests: explicit decisions, binding, and the training gate."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from examples.virtual_models.code_ranker import dataset as dataset_module
from examples.virtual_models.code_ranker import review

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "examples/virtual_models/code_ranker/dataset.manifest.json"
EVIDENCE = "Read the outlined source and confirmed it answers the query."


class ReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "checkout"
        self.root.mkdir()
        document = json.loads(MANIFEST.read_text(encoding="utf-8"))
        # These tests drive the review flow, so they start from an unreviewed
        # copy: the shipped manifest keeps every review already recorded.
        document["verification_records"] = []
        for task in document["tasks"]:
            task["labels"]["status"] = "PROPOSED"
            task["labels"]["verification_id"] = None
        for relative in {unit["path"] for unit in document["units"]}:
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
        self.path = self.base / "dataset.json"
        review.commit(self.path, document, self.root)

    def load(self) -> dataset_module.Dataset:
        return dataset_module.load_dataset(self.path, self.root)

    def task(self, task_id: str) -> dict[str, Any]:
        document = review.load(self.path)
        return next(t for t in document["tasks"] if t["task_id"] == task_id)

    def approve(self, task_id: str, candidate: str) -> dict[str, Any]:
        document = review.load(self.path)
        review.approve(document, task_id, [candidate], "Test Reviewer", EVIDENCE)
        review.commit(self.path, document, self.root)
        return document

    def test_list_reports_status_without_writing(self) -> None:
        before = self.path.read_bytes()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = review.main(
                ["list", "--manifest", str(self.path), "--root", str(self.root)]
            )
        self.assertEqual(code, 0)
        self.assertEqual(self.path.read_bytes(), before)
        lines = output.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 24)
        self.assertTrue(all(line.endswith("PROPOSED") for line in lines))

    def test_approval_binds_task_and_leaves_requests_unchanged(self) -> None:
        before = self.load().requests("dev")
        document = self.approve("dev-01", "c005")
        result = self.load()
        self.assertEqual(result.counts["verified"], 1)
        self.assertEqual(result.counts["proposed"], 23)
        self.assertEqual(result.requests("dev"), before)
        units = {unit["id"]: unit for unit in document["units"]}
        task = next(t for t in document["tasks"] if t["task_id"] == "dev-01")
        record = document["verification_records"][0]
        self.assertEqual(
            record["task_sha256"],
            dataset_module.verification_binding(task, units),
        )
        self.assertEqual(record["relevant_ids"], ["c005"])
        self.assertEqual(record["method"], "human_review")
        self.assertEqual(task["labels"]["verification_id"], record["id"])

    def test_training_gate_opens_only_after_every_training_label(self) -> None:
        document = review.load(self.path)
        training = [t for t in document["tasks"] if t["split"] == "train"]
        for task in training[:-1]:
            document = review.load(self.path)
            review.approve(
                document,
                task["task_id"],
                task["labels"]["relevant_ids"],
                "Test Reviewer",
                EVIDENCE,
            )
            review.commit(self.path, document, self.root)
        with self.assertRaisesRegex(dataset_module.DatasetError, "PROPOSED"):
            self.load().assert_training_ready()
        last = training[-1]
        document = review.load(self.path)
        review.approve(
            document,
            last["task_id"],
            last["labels"]["relevant_ids"],
            "Test Reviewer",
            EVIDENCE,
        )
        review.commit(self.path, document, self.root)
        self.load().assert_training_ready()

    def test_non_training_reviews_never_open_the_training_gate(self) -> None:
        document = review.load(self.path)
        for task in document["tasks"]:
            if task["split"] == "train":
                continue
            review.approve(
                document,
                task["task_id"],
                task["labels"]["relevant_ids"],
                "Test Reviewer",
                EVIDENCE,
            )
        review.commit(self.path, document, self.root)
        result = self.load()
        self.assertEqual(result.counts["verified"], 12)
        with self.assertRaisesRegex(dataset_module.DatasetError, "PROPOSED"):
            result.assert_training_ready()

    def test_approval_refuses_unbindable_decisions(self) -> None:
        document = review.load(self.path)
        before = json.loads(json.dumps(document))
        for task_id, candidates in (
            ("missing-task", ["c001"]),
            ("train-01", []),
            ("train-01", ["c005"]),
        ):
            with self.subTest(task=task_id, candidates=candidates):
                with self.assertRaises(review.ReviewError):
                    review.approve(
                        document, task_id, candidates, "Test Reviewer", EVIDENCE
                    )
        with self.assertRaisesRegex(review.ReviewError, "reviewer"):
            review.approve(document, "train-01", ["c001"], "  ", EVIDENCE)
        with self.assertRaisesRegex(review.ReviewError, "evidence"):
            review.approve(document, "train-01", ["c001"], "Test Reviewer", "short")
        with self.assertRaisesRegex(review.ReviewError, "method"):
            review.approve(
                document,
                "train-01",
                ["c001"],
                "Test Reviewer",
                EVIDENCE,
                method="trust_me",
            )
        self.assertEqual(document["verification_records"], [])
        self.assertEqual(document["tasks"], before["tasks"])
        self.approve("dev-01", "c005")
        reviewed = review.load(self.path)
        with self.assertRaisesRegex(review.ReviewError, "already"):
            review.approve(reviewed, "dev-01", ["c005"], "Test Reviewer", EVIDENCE)

    def test_changed_subject_breaks_the_binding(self) -> None:
        document = self.approve("train-01", "c001")
        document["tasks"][0]["query"] += " changed subject"
        document["content_sha256"] = dataset_module.manifest_content_hash(document)
        self.path.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaisesRegex(dataset_module.DatasetError, "binding mismatch"):
            self.load()

    def test_invalid_commit_restores_manifest_bytes(self) -> None:
        before = self.path.read_bytes()
        document = review.load(self.path)
        review.approve(document, "train-01", ["c001"], "Test Reviewer", EVIDENCE)
        document["units"][0]["source_text"] = "def not_the_source(): pass\n"
        with self.assertRaisesRegex(dataset_module.DatasetError, "snippet"):
            review.commit(self.path, document, self.root)
        self.assertEqual(self.path.read_bytes(), before)

    def test_cli_refusal_exits_two_without_writing(self) -> None:
        before = self.path.read_bytes()
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            code = review.main(
                [
                    "approve",
                    "train-01",
                    "--relevant",
                    "c999",
                    "--reviewer",
                    "Test Reviewer",
                    "--evidence",
                    EVIDENCE,
                    "--manifest",
                    str(self.path),
                    "--root",
                    str(self.root),
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("refused", errors.getvalue())
        self.assertEqual(self.path.read_bytes(), before)

    def test_cli_approve_records_and_reports_the_gate(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = review.main(
                [
                    "approve",
                    "dev-02",
                    "--relevant",
                    "c006",
                    "--reviewer",
                    "Test Reviewer",
                    "--evidence",
                    EVIDENCE,
                    "--manifest",
                    str(self.path),
                    "--root",
                    str(self.root),
                ]
            )
        self.assertEqual(code, 0)
        self.assertIn("verified 1 of 24", output.getvalue())
        self.assertIn("training ready: no", output.getvalue())
        self.assertEqual(self.task("dev-02")["labels"]["status"], "VERIFIED")


if __name__ == "__main__":
    unittest.main()
