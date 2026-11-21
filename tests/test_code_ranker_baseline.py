from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "examples/virtual_models/code_ranker"


class BaselineReportTests(unittest.TestCase):
    def test_report_is_bound_to_current_proposed_manifest(self) -> None:
        manifest = json.loads((HERE / "dataset.manifest.json").read_text())
        report = json.loads((HERE / "coder_context_baseline.json").read_text())
        self.assertEqual(report["dataset_sha256"], manifest["content_sha256"])
        self.assertEqual(len(report["tasks"]), 24)
        self.assertEqual(
            report["project_index_files_before_benchmark_exclusions"]
            - report["index_files_used_for_brief"],
            len(report["excluded_index_files"]),
        )
        manifest_tasks = {task["task_id"]: task for task in manifest["tasks"]}
        for row in report["tasks"]:
            with self.subTest(task=row["task_id"]):
                task = manifest_tasks[row["task_id"]]
                self.assertEqual(row["label_status"], task["labels"]["status"])
                self.assertEqual(
                    row["proposed_relevant_ids"], task["labels"]["relevant_ids"]
                )
                self.assertEqual(len(row["candidate_ranking"]), 4)
                self.assertEqual(
                    {
                        candidate["candidate_id"]
                        for candidate in row["candidate_ranking"]
                    },
                    set(task["candidate_ids"]),
                )
                expected = min(
                    candidate["candidate_rank"]
                    for candidate in row["candidate_ranking"]
                    if candidate["candidate_id"] in task["labels"]["relevant_ids"]
                )
                self.assertEqual(row["proposed_best_candidate_rank"], expected)
                self.assertEqual(
                    row["proposed_target_in_actual_brief_top8"],
                    any(
                        candidate["selected_in_brief_top8"]
                        for candidate in row["candidate_ranking"]
                        if candidate["candidate_id"] in task["labels"]["relevant_ids"]
                    ),
                )
                self.assertFalse(
                    any("code_ranker" in path for path in row["brief_top8"])
                )
        self.assertEqual(report["metrics"]["train"]["tasks"], 12)
        self.assertEqual(report["metrics"]["dev"]["tasks"], 4)
        self.assertEqual(report["metrics"]["test"]["tasks"], 8)
        self.assertIn("provisional", report["metrics"]["all"]["warning"])


if __name__ == "__main__":
    unittest.main()
