"""Report how the real coder context ranks each proposed dataset task.

This is a baseline, not a model. It calls `kosika.coder_context.build` and
`brief` on the working repository, plus the same `_score`, `_tokens`, and
`_named` helpers the real brief uses, and writes `coder_context_baseline.json`.
Two views are kept apart: the brief's own top eight files, and the ordering of
one task's fixed four-candidate pool. A candidate the brief omits keeps its
implicit zero score and is recorded as omitted, never as a recommendation.

Every task target metric here is provisional: a label moves past PROPOSED
only when a bound review record says so. Nothing in this module trains,
promotes, installs, or grants access.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

from examples.virtual_models.code_ranker import dataset as dataset_module
from kosika import coder_context

EXAMPLE = Path(__file__).resolve().parent
MANIFEST = EXAMPLE / "dataset.manifest.json"
REPORT = EXAMPLE / "coder_context_baseline.json"
REVIEW = EXAMPLE / "LABEL_REVIEW.md"
SCHEMA = "kosika.code-ranker-coder-context-baseline/v1"

#: Paths that hold answers or review notes, kept out of the index it measures.
EXCLUDED_BENCHMARK_PATHS = [
    "KOSIKA_PLAN.md",
    "docs/KOSIKA_CODE_RANKER_PLAN.md",
    "tests/test_code_ranker.py",
    "tests/test_code_ranker_baseline.py",
    "tests/test_code_ranker_dataset.py",
    "tests/test_code_ranker_review.py",
    "examples/virtual_models/code_ranker/",
]

BASELINE_DESCRIPTION = (
    "Actual kosika.coder_context.build + brief; candidate score/rank uses "
    "kosika.coder_context._score and the same _tokens/_named helpers. The real "
    "default brief_top8 is retained. Dataset/review/report code and roadmap "
    "notes are excluded to prevent answer-key leakage. Within each fixed "
    "candidate pool, returned files follow actual brief order; files the real "
    "brief omits have its implicit zero score and follow in lexical path order."
)
WARNING = (
    "All target metrics are provisional only: a label is treated as verified "
    "only where a bound review record says so, and nothing here measures "
    "model quality."
)

_GIT_SANDBOX = {
    "GIT_CONFIG_COUNT": "2",
    "GIT_CONFIG_KEY_0": "safe.directory",
    "GIT_CONFIG_VALUE_0": "*",
    "GIT_CONFIG_KEY_1": "core.fsmonitor",
    "GIT_CONFIG_VALUE_1": "false",
}


def _sandboxed_git() -> dict[str, str | None]:
    """Let only this process read this checkout without touching global config."""

    previous = {key: os.environ.get(key) for key in _GIT_SANDBOX}
    os.environ.update(_GIT_SANDBOX)
    return previous


def _restore_environment(previous: Mapping[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _git(root: Path, *arguments: str) -> str:
    done = subprocess.run(  # noqa: S603, S607 - git, asked only to read
        ["git", *arguments],
        cwd=root,
        capture_output=True,
        timeout=60,
    )
    return done.stdout.decode("utf-8", "replace").strip()


def _excluded(path: str) -> bool:
    return path in EXCLUDED_BENCHMARK_PATHS or path.startswith(
        EXCLUDED_BENCHMARK_PATHS[-1]
    )


def build_index(root: Path) -> tuple[coder_context.Index, list[str]]:
    """Index the checkout, without the files that hold this pilot's answers."""

    previous = _sandboxed_git()
    try:
        index = coder_context.build(root)
    finally:
        _restore_environment(previous)
    excluded = sorted(path for path in index.files if _excluded(path))
    for name in excluded:
        index.files.pop(name, None)
        index.heads.pop(name, None)
    index.by_symbol = {
        symbol: [path for path in paths if path not in set(excluded)]
        for symbol, paths in index.by_symbol.items()
    }
    index.by_symbol = {
        symbol: paths for symbol, paths in index.by_symbol.items() if paths
    }
    return index, excluded


def global_ranks(index: coder_context.Index, query: str) -> dict[str, int]:
    """Every positively scored file's rank under the real scoring rules."""

    words = set(coder_context._tokens(query))
    named = coder_context._named(query)
    scored = [
        (coder_context._score(index, name, info, words, named)[0], name)
        for name, info in index.files.items()
    ]
    scored.sort(key=lambda row: (-row[0], row[1]))
    return {name: place for place, (score, name) in enumerate(scored, 1) if score > 0}


def task_row(item: Mapping[str, Any], index: coder_context.Index) -> dict[str, Any]:
    """One task: its real brief, and its four candidates in actual order."""

    request = item["request"]
    query = str(request["query"])
    words = set(coder_context._tokens(query))
    named = coder_context._named(query)
    brief = coder_context.brief(index, query, most=8)
    shown = list(brief.files)
    ranks = global_ranks(index, query)
    candidates = []
    for candidate in request["candidates"]:
        path = str(candidate["path"])
        info = index.files.get(path)
        if info is None:
            score, reason = 0.0, "not in the index"
        else:
            score, reason = coder_context._score(index, path, info, words, named)
        candidates.append(
            {
                "candidate_id": candidate["id"],
                "path": path,
                "score": score,
                "reason": reason,
                "returned_by_brief": bool(info is not None and score > 0),
                "selected_in_brief_top8": path in shown,
                "global_brief_rank": ranks.get(path),
            }
        )
    candidates.sort(key=lambda row: (-row["score"], row["path"]))
    for place, row in enumerate(candidates, 1):
        row["candidate_rank"] = place
    unique = [
        {
            "candidate_id": row["candidate_id"],
            "path": row["path"],
            "score": row["score"],
            "reason": row["reason"],
            "returned_by_brief": row["returned_by_brief"],
            "selected_in_brief_top8": row["selected_in_brief_top8"],
            "global_brief_rank": row["global_brief_rank"],
            "candidate_rank": row["candidate_rank"],
        }
        for row in candidates
    ]
    return {
        "task_id": item["task_id"],
        "query": query,
        "candidate_ranking": unique,
        "brief_top8": shown,
        "brief_selected_candidate_ids": [
            row["candidate_id"] for row in unique if row["selected_in_brief_top8"]
        ],
    }


def _best(rows: Sequence[Mapping[str, Any]], key: str) -> Any:
    values = [row[key] for row in rows if row[key] is not None]
    return min(values) if values else None


def _metrics(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not rows:
        raise ValueError("no tasks to score")
    total = float(len(rows))
    top1 = mrr = recall = 0.0
    brief_hits = coverage = global_mrr = 0.0
    for row in rows:
        relevant = set(row["proposed_relevant_ids"])
        ranked = row["candidate_ranking"]
        best = min(
            (
                item["candidate_rank"]
                for item in ranked
                if item["candidate_id"] in relevant
            ),
            default=None,
        )
        if best is not None:
            mrr += 1.0 / best
            if best == 1:
                top1 += 1.0
            if best <= 2:
                recall += 1.0
        selected = [item for item in ranked if item["candidate_id"] in relevant]
        if any(item["selected_in_brief_top8"] for item in selected):
            brief_hits += 1.0
        if any(item["selected_in_brief_top8"] for item in ranked):
            coverage += 1.0
        best_global = _best(selected, "global_brief_rank")
        if best_global is not None:
            global_mrr += 1.0 / best_global
    return {
        "tasks": len(rows),
        "candidate_pool_top1_provisional": top1 / total,
        "candidate_pool_mrr_provisional": mrr / total,
        "candidate_pool_recall_at_2_provisional": recall / total,
        "actual_brief_top8_proposed_target_recall": brief_hits / total,
        "actual_brief_any_candidate_coverage": coverage / total,
        "actual_brief_proposed_target_global_mrr": global_mrr / total,
        "warning": WARNING,
    }


def report(root: Path, document: dataset_module.Dataset) -> dict[str, Any]:
    index, excluded = build_index(root)
    before = len(index.files) + len(excluded)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    metadata = {task["task_id"]: task for task in manifest["tasks"]}
    tasks = []
    for split in dataset_module.SPLIT_COUNTS:
        for item in document.requests(split):
            row = task_row(item, index)
            task = metadata[row["task_id"]]
            row["split"] = task["split"]
            row["label_status"] = task["labels"]["status"]
            row["proposed_relevant_ids"] = list(task["labels"]["relevant_ids"])
            tasks.append(row)
    for row in tasks:
        relevant = set(row["proposed_relevant_ids"])
        row["proposed_best_candidate_rank"] = _best(
            [c for c in row["candidate_ranking"] if c["candidate_id"] in relevant],
            "candidate_rank",
        )
        row["proposed_best_global_brief_rank"] = _best(
            [c for c in row["candidate_ranking"] if c["candidate_id"] in relevant],
            "global_brief_rank",
        )
        row["proposed_target_in_actual_brief_top8"] = any(
            c["selected_in_brief_top8"]
            for c in row["candidate_ranking"]
            if c["candidate_id"] in relevant
        )
    metrics = {
        split: _metrics([row for row in tasks if row["split"] == split])
        for split in dataset_module.SPLIT_COUNTS
    }
    metrics["all"] = _metrics(tasks)
    previous = _sandboxed_git()
    try:
        head = _git(root, "rev-parse", "HEAD")
        dirty = bool(_git(root, "status", "--porcelain"))
    finally:
        _restore_environment(previous)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {
        "schema": SCHEMA,
        "dataset_sha256": manifest["content_sha256"],
        "git_head": head,
        "working_tree_dirty": dirty,
        "source_snapshot": (
            "Every candidate unit carries its exact source-file SHA-256 and AST "
            "range in dataset.manifest.json; this checkout has "
            + ("a dirty working tree." if dirty else "a clean working tree.")
        ),
        "project_index_files_before_benchmark_exclusions": before,
        "index_files_used_for_brief": len(index.files),
        "excluded_benchmark_paths": EXCLUDED_BENCHMARK_PATHS,
        "excluded_index_files": excluded,
        "baseline": BASELINE_DESCRIPTION,
        "metrics": metrics,
        "tasks": [
            {
                **{
                    key: value
                    for key, value in row.items()
                    if key
                    not in {
                        "proposed_best_candidate_rank",
                        "proposed_best_global_brief_rank",
                        "proposed_target_in_actual_brief_top8",
                    }
                },
                "proposed_best_candidate_rank": row["proposed_best_candidate_rank"],
                "proposed_best_global_brief_rank": row[
                    "proposed_best_global_brief_rank"
                ],
                "proposed_target_in_actual_brief_top8": row[
                    "proposed_target_in_actual_brief_top8"
                ],
            }
            for row in tasks
        ],
    }


def _rank_text(value: Any) -> str:
    return "not ranked" if value is None else str(value)


def render_review(
    result: Mapping[str, Any], manifest: Mapping[str, Any], digest: str
) -> str:
    """The label sheet, written from the same report it cites."""

    units = {unit["id"]: unit for unit in manifest["units"]}
    tasks = {task["task_id"]: task for task in manifest["tasks"]}
    dirty = "true" if result["working_tree_dirty"] else "false"
    reviewed = sum(
        1 for task in manifest["tasks"] if task["labels"]["status"] == "VERIFIED"
    )
    lines = [
        "# Cross-file relevance judgments for review",
        "",
        f"**{reviewed} of {len(manifest['tasks'])} labels carry a bound review "
        "record; the rest are proposals. No label counts as approved for "
        "training unless a review record says so.** This sheet contains 24 "
        "queries, four candidates per query, and 12/4/8 source-grouped "
        "train/development/test partitions. Source hashes and excerpts "
        "establish provenance only, not semantic relevance.",
        "",
        f"Manifest digest: `{manifest['content_sha256']}`",
        f"Baseline digest: `{digest}`",
        f"Git HEAD: `{result['git_head']}` (working tree dirty: {dirty})",
        f"Index: {result['index_files_used_for_brief']} files after "
        "benchmark-key exclusions.",
        "",
    ]
    for split in dataset_module.SPLIT_COUNTS:
        lines.extend([f"## {split}", ""])
        for row in result["tasks"]:
            if row["split"] != split:
                continue
            task = tasks[row["task_id"]]
            target = task["labels"]["relevant_ids"]
            returned = ", ".join(
                item["path"]
                for item in row["candidate_ranking"]
                if item["selected_in_brief_top8"]
            )
            order = " → ".join(
                f"{item['candidate_id']} "
                f"[{'top 8' if item['selected_in_brief_top8'] else 'not top 8'}]"
                for item in row["candidate_ranking"]
            )
            top8 = "yes" if row["proposed_target_in_actual_brief_top8"] else "no"
            lines.extend(
                [
                    f"### {row['task_id']} — {row['query']}",
                    "",
                    f"- Proposed relevant candidate: **{', '.join(target)}**",
                    f"- Rationale (proposal): {task['labels']['rationale']}",
                    f"- Label status: **{task['labels']['status']}**",
                    "- Actual coder-context target rank: "
                    f"{_rank_text(row['proposed_best_global_brief_rank'])}; "
                    f"in the actual top eight: **{top8}**",
                    "- Candidate files actually returned in top eight: "
                    f"{returned or 'none'}",
                    f"- Actual brief order, restricted to this four-file set: {order}",
                    "",
                ]
            )
            for item in row["candidate_ranking"]:
                unit = units[item["candidate_id"]]
                status = (
                    "PROPOSED relevant"
                    if item["candidate_id"] in target
                    else "PROPOSED distractor; review"
                )
                quote = " ".join(unit["exact_quote"].split()).replace("`", "'")
                lines.append(
                    f"- **{item['candidate_id']}** `{unit['path']} :: "
                    f"{unit['symbol']}` (lines {unit['line_start']}–"
                    f"{unit['line_end']}) — {status}. Score "
                    f"{item['score']:.2f}. Source: `{quote}`"
                )
            lines.extend(
                [
                    "",
                    "Please review: Is the proposed relevant unit genuinely "
                    "useful for this task? Could a distractor also be relevant? "
                    "Is an important file missing? Does the query sound like a "
                    "real developer request, rather than one written to reveal "
                    "the expected symbol?",
                    "",
                ]
            )
    lines.extend(
        [
            "## Review boundary",
            "",
            "Approving these judgments needs a separate explicit verification "
            "record bound to the task and its sources; editing this sheet "
            "approves nothing. Training stays refused while any training label "
            "is PROPOSED.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    root = Path.cwd()
    document = dataset_module.load_dataset(MANIFEST, root)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    result = report(root, document)
    payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
    REPORT.write_text(payload, encoding="utf-8", newline="\n")
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    REVIEW.write_text(
        render_review(result, manifest, digest), encoding="utf-8", newline="\n"
    )
    print(f"wrote {REPORT.relative_to(root).as_posix()}")
    print(f"wrote {REVIEW.relative_to(root).as_posix()}")
    for split in ("train", "dev", "test", "all"):
        item = result["metrics"][split]
        print(
            f"{split:5} tasks={item['tasks']:2} "
            f"top1={item['candidate_pool_top1_provisional']:.3f} "
            f"mrr={item['candidate_pool_mrr_provisional']:.3f} "
            f"recall@2={item['candidate_pool_recall_at_2_provisional']:.3f} "
            f"brief8={item['actual_brief_top8_proposed_target_recall']:.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
