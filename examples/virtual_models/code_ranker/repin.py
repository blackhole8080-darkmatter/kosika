"""Re-pin the code-ranker corpus to the sources in this checkout.

`dataset.manifest.json` pins, for every candidate unit, one source file's
SHA-256, its AST line range and its snippet. `coder_context_baseline.json`
and `LABEL_REVIEW.md` are both generated from that manifest and carry its
`content_sha256`, so the three move together. When the tree legitimately
moves, they must be rebuilt in one step or the dataset tests fail with a
hash mismatch that looks like corruption.

    python -m examples.virtual_models.code_ranker.repin            # re-pin, then rebuild both
    python -m examples.virtual_models.code_ranker.repin --check    # report drift, write nothing

Run it from the repository root: unit paths are relative to it.

A pin follows code that moved; it never blesses code that changed shape. A
unit is only re-pinned when its symbol and its exact quote are still in the
file. If either is gone the command stops with the unit named, because where
the reviewed code has actually changed, a person decides, not this script.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
from typing import Any, Sequence

from examples.virtual_models.code_ranker import baseline as baseline_module
from examples.virtual_models.code_ranker import dataset as dataset_module

EXAMPLE = Path(__file__).resolve().parent
MANIFEST = EXAMPLE / "dataset.manifest.json"


class RepinError(RuntimeError):
    """A unit cannot be re-pinned: the reviewed code is no longer there."""


def _repinned(unit: dict[str, Any], root: Path) -> dict[str, Any] | None:
    """The unit's fields as the current source gives them, or None if it still matches."""

    raw = (root / unit["path"]).read_bytes()
    # Git may check text out with the platform's line endings; a checkout's
    # CRLF is not a different source (dataset._read says the same).
    data = raw.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() == unit["source_sha256"]:
        return None

    text = data.decode("utf-8")
    tree = ast.parse(text)
    functions = dataset_module._functions(tree)
    name = unit["symbol"].rsplit(".", 1)[-1]
    function = functions.get(unit["symbol"]) or functions.get(name)
    if function is None:
        raise RepinError(
            f"{unit['source_id']}: the symbol is gone from {unit['path']}. "
            "Review the unit and its labels; re-pinning would bless code nobody read."
        )

    start = min([function.lineno, *(node.lineno for node in function.decorator_list)])
    end = function.end_lineno
    snippet = "".join(text.splitlines(keepends=True)[start - 1 : end])
    if unit["exact_quote"] not in snippet:
        raise RepinError(
            f"{unit['source_id']}: the pinned quote is no longer in the unit. "
            "Review the unit and its labels; re-pinning would bless code nobody read."
        )

    return {
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "source_text": snippet,
        "line_start": start,
        "line_end": end,
        "body_sha256": dataset_module.body_fingerprint(snippet),
        "imports": dataset_module._imports(tree),
        "owner_group": dataset_module.owner_group(unit["path"]),
        "is_test": dataset_module._is_test(unit["path"]),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="repin",
        description=(
            "Re-pin the code-ranker manifest to this checkout and rebuild the "
            "baseline report and review sheet from it."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="report whether anything drifted, and write nothing",
    )
    args = parser.parse_args(argv)

    root = Path.cwd()
    document = json.loads(MANIFEST.read_text(encoding="utf-8"))

    updates: dict[str, dict[str, Any]] = {}
    for unit in document["units"]:
        fields = _repinned(unit, root)
        if fields is not None:
            updates[unit["source_id"]] = fields

    if args.check:
        in_step = json.loads(baseline_module.REPORT.read_text(encoding="utf-8"))
        stale_report = in_step["dataset_sha256"] != document["content_sha256"]
        for unit_id in updates:
            print(f"drifted: {unit_id}")
        if stale_report:
            print("drifted: coder_context_baseline.json is bound to another manifest")
        if updates or stale_report:
            print("run without --check to re-pin")
            return 1
        print("in step: every unit matches its source and the baseline matches the manifest")
        return 0

    if updates:
        for unit in document["units"]:
            fields = updates.get(unit["source_id"])
            if fields is not None:
                unit.update(fields)
        document["content_sha256"] = dataset_module.manifest_content_hash(document)
        # Refuse to write a manifest the loader would not read: a re-pin that
        # produces an invalid corpus is worse than the drift it repaired.
        try:
            dataset_module._validate(document, root)
        except dataset_module.DatasetError as exc:
            raise RepinError(f"re-pinned manifest failed its own validation: {exc}") from exc
        MANIFEST.write_text(
            json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        for unit_id in updates:
            print(f"re-pinned: {unit_id}")
    else:
        print("re-pinned: nothing; every unit still matches its source")

    # The baseline report and the review sheet are generated from the manifest,
    # so they are rebuilt by the one thing that already knows how.
    return baseline_module.main()


if __name__ == "__main__":
    raise SystemExit(main())
