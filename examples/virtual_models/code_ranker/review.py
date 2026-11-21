"""Record a person's label decisions, or list what still needs review.

This module does not judge relevance and cannot approve anything by itself. It
writes one explicit verification record per task, bound to that task's query,
grouping, candidate sources, and accepted answers, and refuses a task it cannot
bind. A review record is declared evidence, not an authenticated identity:
nothing here proves who typed it.

Training stays refused until every training label carries such a record.
Approving a development or test label never opens that gate on its own, and no
code here fits, promotes, or grants access.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from examples.virtual_models.code_ranker import dataset as dataset_module

EXAMPLE = Path(__file__).resolve().parent
MANIFEST = EXAMPLE / "dataset.manifest.json"
METHODS = ("human_review", "deterministic_rule")
MINIMUM_EVIDENCE = 12
MINIMUM_REVIEWER = 3


class ReviewError(ValueError):
    """A decision this tool will not record."""


def load(path: Path = MANIFEST) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pending(document: Mapping[str, Any]) -> list[dict[str, str]]:
    """Every task and its current label status, in manifest order."""

    return [
        {
            "task_id": task["task_id"],
            "split": task["split"],
            "status": task["labels"]["status"],
        }
        for task in document["tasks"]
    ]


def _next_id(document: Mapping[str, Any]) -> str:
    used = {record["id"] for record in document["verification_records"]}
    used.update(
        task["labels"]["verification_id"]
        for task in document["tasks"]
        if task["labels"]["verification_id"]
    )
    for number in range(1, 1000):
        candidate = f"v{number:03d}"
        if candidate not in used:
            return candidate
    raise ReviewError("no free verification ID")


def _reviewed(text: Any, field: str, minimum: int) -> str:
    if not isinstance(text, str) or len(text.strip()) < minimum:
        raise ReviewError(f"{field} needs at least {minimum} non-space characters")
    if len(text) > 2000 or not text.isprintable():
        raise ReviewError(f"{field} must be printable and bounded")
    return text.strip()


def approve(
    document: dict[str, Any],
    task_id: str,
    relevant_ids: Sequence[str],
    reviewer: str,
    evidence: str,
    *,
    method: str = "human_review",
) -> dict[str, Any]:
    """Record one review decision, bound to the task and its sources."""

    task = next(
        (item for item in document["tasks"] if item["task_id"] == task_id), None
    )
    if task is None:
        raise ReviewError(f"unknown task {task_id}")
    if task["labels"]["status"] != "PROPOSED":
        raise ReviewError(f"{task_id} already has a review record")
    if method not in METHODS:
        raise ReviewError("unsupported verification method")
    accepted = list(dict.fromkeys(str(item) for item in relevant_ids))
    if not accepted:
        raise ReviewError("at least one accepted candidate is required")
    if not set(accepted) <= set(task["candidate_ids"]):
        raise ReviewError("accepted candidates must belong to this task")
    units = {unit["id"]: unit for unit in document["units"]}
    video = _next_id(document)
    document["verification_records"].append(
        {
            "id": video,
            "task_id": task_id,
            "task_sha256": dataset_module.verification_binding(task, units),
            "relevant_ids": accepted,
            "method": method,
            "reviewer": _reviewed(reviewer, "reviewer", MINIMUM_REVIEWER),
            "evidence": _reviewed(evidence, "evidence", MINIMUM_EVIDENCE),
        }
    )
    task["labels"]["status"] = "VERIFIED"
    task["labels"]["verification_id"] = video
    task["labels"]["relevant_ids"] = accepted
    return document


def commit(path: Path, document: dict[str, Any], root: Path) -> None:
    """Write the manifest only if the result validates; otherwise restore it."""

    path = Path(path)
    original = path.read_bytes() if path.exists() else None
    document["content_sha256"] = dataset_module.manifest_content_hash(document)
    payload = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    path.write_text(payload, encoding="utf-8", newline="\n")
    try:
        dataset_module.load_dataset(path, root)
    except dataset_module.DatasetError:
        if original is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(original)
        raise


def _summary(result: dataset_module.Dataset) -> str:
    counts = result.counts
    try:
        result.assert_training_ready()
        ready = "yes"
    except dataset_module.DatasetError:
        ready = "no"
    return (
        f"verified {counts['verified']} of {counts['tasks']} labels; "
        f"training ready: {ready}"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m examples.virtual_models.code_ranker.review",
        description="List label status, or record one bound review decision.",
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--manifest", type=Path, default=MANIFEST)
    common.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", parents=[common], help="show every task's label status")
    approve_parser = commands.add_parser(
        "approve", parents=[common], help="record one decision"
    )
    approve_parser.add_argument("task", help="task ID, such as train-01")
    approve_parser.add_argument(
        "--relevant",
        action="append",
        required=True,
        help="accepted candidate ID; repeat for more than one",
    )
    approve_parser.add_argument("--reviewer", required=True)
    approve_parser.add_argument("--evidence", required=True)
    approve_parser.add_argument("--method", default="human_review", choices=METHODS)
    arguments = parser.parse_args(argv)
    try:
        document = load(arguments.manifest)
        if arguments.command == "list":
            for row in pending(document):
                print(f"{row['task_id']:<9} {row['split']:<5} {row['status']}")
            return 0
        approve(
            document,
            arguments.task,
            arguments.relevant,
            arguments.reviewer,
            arguments.evidence,
            method=arguments.method,
        )
        commit(arguments.manifest, document, arguments.root)
        print(_summary(dataset_module.load_dataset(arguments.manifest, arguments.root)))
        return 0
    except (
        ReviewError,
        dataset_module.DatasetError,
        OSError,
        ValueError,
    ) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
