"""Bounded metadata/integrity boundary, not a trainer, feature extractor or ranker.

The canonical manifest digest and source hashes detect edits, not an attacker who
can replace all hashes. Structural verification is NOT authentication or a
semantic relevance review. Explicit verification records are declared evidence,
not authenticated identities; a label stays PROPOSED until a bound review
record changes it.

Cross-split duplicate heuristic: exact AST bodies (without leading docstrings),
and name/literal-preserving Python body token sequences with >= 0.90 sequence
similarity or >= 0.85 five-token-shingle Jaccard similarity (minimum 8 tokens).
It ignores signatures/comments/formatting/docstrings, but can miss renamed,
restructured, or semantic paraphrases. It is not complete semantic detection.
Owner grouping conservatively collapses Python basename/test-sibling conventions,
even in different directories. Source snapshots must still match the checkout.
Manifest imports are raw declared module names for integrity auditing only. The
projection uses imports=[]: canonical source-file import relations are unavailable
in this slice and must not be invented from Python module-name strings.

Each split pools four candidates from four different files, and no file, unit,
owner group, or body crosses splits. The 24 task variants are still a
structural/provenance fixture, NOT a representative cross-file coding benchmark.
Semantic relevance and benchmark representativeness are unverified. Existing
coder_context ranks whole files: a candidate's baseline score is its owning
file's score, which is a projection, not the question coder_context answers. The
fixture model stays untrained, so its ties cannot support a usefulness claim.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import re
import textwrap
import tokenize
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path, PurePosixPath
from typing import Any, NoReturn

MAX_BYTES = 1024 * 1024
MAX_TASKS = 24
MAX_SNIPPET_CHARS = 2000
SCHEMA = "kosika.code-ranker-dataset/v1"
SPLIT_COUNTS = {"train": 12, "dev": 4, "test": 8}
_DIGEST = re.compile(r"[0-9a-f]{64}")
UNIT_FIELDS = {
    "id",
    "source_id",
    "owner_group",
    "path",
    "symbol",
    "line_start",
    "line_end",
    "source_sha256",
    "source_text",
    "exact_quote",
    "body_sha256",
    "imports",
    "is_test",
    "defines_unit",
}
TASK_FIELDS = {
    "task_id",
    "split",
    "group",
    "query",
    "candidate_ids",
    "requested_symbols",
    "named_files",
    "labels",
}


class DatasetError(ValueError):
    """Malformed, stale, overlapping, or unreviewed dataset."""


def _encode(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def manifest_content_hash(document: dict[str, Any]) -> str:
    """SHA-256 of canonical JSON excluding only the content_sha256 field."""
    return hashlib.sha256(
        _encode(
            {key: value for key, value in document.items() if key != "content_sha256"}
        )
    ).hexdigest()


def _fail(message: str) -> NoReturn:
    raise DatasetError(message)


def _object(value: Any, fields: set[str], context: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != fields:
        _fail(f"invalid {context} fields")
    return value


def _text(value: Any, context: str, maximum: int = 2000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        _fail(f"invalid {context} text")
    return value


def _texts(
    value: Any, context: str, maximum: int = 16, item_maximum: int = 2000
) -> list[str]:
    if not isinstance(value, list) or len(value) > maximum:
        _fail(f"invalid {context} list")
    for item in value:
        _text(item, context, item_maximum)
    if len(set(value)) != len(value):
        _fail(f"duplicate {context}")
    return value


def _digest(value: Any) -> None:
    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        _fail("invalid digest")


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _constant(value: str) -> Any:
    _fail(f"nonfinite JSON constant: {value}")


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        _fail("file exceeds 1 MiB")
    # Git checks text out with the platform's line endings; the manifest
    # records repository text, so a checkout's CRLF is not a different source.
    return data.replace(b"\r\n", b"\n")


def _relative(value: Any) -> str:
    path = _text(value, "source path", 256)
    parsed = PurePosixPath(path)
    if (
        "\\" in path
        or ":" in path
        or parsed.is_absolute()
        or any(part in {"", ".", ".."} for part in path.split("/"))
        or parsed.as_posix() != path
        or parsed.suffix != ".py"
    ):
        _fail("source root escape or noncanonical Python path")
    return path


def _link(path: Path) -> bool:
    # Python 3.10 support, with explicit Windows junction rejection on 3.12+.
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def _source(root: Path, relative: str) -> Path:
    path = root
    for part in PurePosixPath(relative).parts:
        path = path / part
        if _link(path):
            _fail("source symlink/junction is not allowed")
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        _fail("source root escape")
    return resolved


def owner_group(path: str) -> str:
    """Conservative basename grouping includes test_foo.py and foo_test.py."""
    name = PurePosixPath(path).stem.casefold()
    if name.startswith("test_"):
        name = name[5:]
    for suffix in ("_test", ".test", ".spec"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return "python:" + name


def _is_test(path: str) -> bool:
    name = PurePosixPath(path).name.casefold()
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
        or bool({"tests", "__tests__"} & set(PurePosixPath(path).parts))
    )


def _functions(tree: ast.AST, prefix: str = "") -> dict[str, ast.FunctionDef]:
    found: dict[str, ast.FunctionDef] = {}
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, (ast.FunctionDef, ast.ClassDef)):
            name = prefix + child.name
            if isinstance(child, ast.FunctionDef):
                if name in found:
                    _fail("ambiguous source symbol")
                found[name] = child
            found.update(_functions(child, name + "."))
    return found


def _body(text: str) -> list[ast.stmt]:
    tree = ast.parse(textwrap.dedent(text))
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        _fail("snippet must be one complete Python function/method")
    body = tree.body[0].body
    if body and isinstance(body[0], ast.Expr):
        value = body[0].value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            body = body[1:]
    return body


def body_fingerprint(text: str) -> str:
    """Integrity-only AST body fingerprint; not a model input feature."""
    body = ast.Module(body=_body(text), type_ignores=[])
    return hashlib.sha256(ast.dump(body, include_attributes=False).encode()).hexdigest()


def _body_tokens(text: str) -> list[str]:
    body = ast.unparse(ast.Module(body=_body(text), type_ignores=[]))
    ignored = {
        tokenize.ENCODING,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.COMMENT,
        tokenize.ENDMARKER,
    }
    return [
        token.string
        for token in tokenize.generate_tokens(io.StringIO(body).readline)
        if token.type not in ignored
    ]


def _near(left: str, right: str) -> bool:
    a, b = _body_tokens(left), _body_tokens(right)
    if min(len(a), len(b)) < 8:
        return False
    if SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.90:
        return True
    sa = {tuple(a[i : i + 5]) for i in range(len(a) - 4)}
    sb = {tuple(b[i : i + 5]) for i in range(len(b) - 4)}
    return len(sa & sb) / len(sa | sb) >= 0.85


def _imports(tree: ast.Module) -> list[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add("." * node.level + (node.module or ""))
    return sorted(names)


def _unit(
    unit: dict[str, Any], root: Path, cache: dict[str, tuple[bytes, str, ast.Module]]
) -> None:
    _object(unit, UNIT_FIELDS, "unit")
    _text(unit["id"], "unit ID", 64)
    path = _relative(unit["path"])
    if path not in cache:
        data = _read(_source(root, path))
        text = data.decode("utf-8")
        cache[path] = (data, text, ast.parse(text))
    data, text, tree = cache[path]
    _digest(unit["source_sha256"])
    if hashlib.sha256(data).hexdigest() != unit["source_sha256"]:
        _fail(f"source hash mismatch: {path} is not the source this manifest pinned")
    symbol = _text(unit["symbol"], "symbol", 256)
    _text(symbol.rsplit(".", 1)[-1], "projected symbol", 128)
    function = _functions(tree).get(symbol)
    if function is None:
        _fail(f"source symbol missing: {path} no longer declares {symbol}")
    if type(unit["line_start"]) is not int or type(unit["line_end"]) is not int:
        _fail("line range must use integers")
    start = min([function.lineno, *(node.lineno for node in function.decorator_list)])
    if (start, function.end_lineno) != (unit["line_start"], unit["line_end"]):
        _fail(f"source function boundary mismatch: {path}::{symbol}")
    actual = "".join(text.splitlines(keepends=True)[start - 1 : function.end_lineno])
    _text(unit["source_text"], "snippet", MAX_SNIPPET_CHARS)
    if actual != unit["source_text"]:
        _fail(f"source snippet mismatch: {path}::{symbol}")
    if _text(unit["exact_quote"], "exact quote") not in actual:
        _fail("exact quote not found in source unit")
    if unit["source_id"] != path + "::" + symbol:
        _fail("source unit ID mismatch")
    if unit["owner_group"] != owner_group(path):
        _fail("source owner group mismatch")
    _digest(unit["body_sha256"])
    if unit["body_sha256"] != body_fingerprint(actual):
        _fail("body fingerprint mismatch")
    if type(unit["is_test"]) is not bool or unit["is_test"] != _is_test(path):
        _fail("test metadata mismatch")
    if type(unit["defines_unit"]) is not bool or not unit["defines_unit"]:
        _fail("function definition metadata mismatch")
    if _texts(unit["imports"], "imports", 128) != _imports(tree):
        _fail("import metadata mismatch")


def _normalized_query(query: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", query).casefold()))


def verification_binding(task: dict[str, Any], units: dict[str, Any]) -> str:
    """Bind review to task content, answers, and every candidate source hash."""
    binding = {key: value for key, value in task.items() if key != "labels"}
    binding["relevant_ids"] = task["labels"]["relevant_ids"]
    binding["sources"] = [
        {
            key: units[uid][key]
            for key in (
                "id",
                "source_id",
                "source_sha256",
                "body_sha256",
                "exact_quote",
            )
        }
        for uid in task["candidate_ids"]
    ]
    return hashlib.sha256(_encode(binding)).hexdigest()


def _verify_labels(
    task: dict[str, Any], units: dict[str, Any], records: dict[str, Any], used: set[str]
) -> None:
    labels = _object(
        task["labels"],
        {"status", "relevant_ids", "rationale", "verification_id"},
        "labels",
    )
    relevant = _texts(labels["relevant_ids"], "relevant IDs", 4)
    if not relevant or not set(relevant) <= set(task["candidate_ids"]):
        _fail("relevance labels must refer to candidates")
    _text(labels["rationale"], "proposed relevance rationale")
    status = labels["status"]
    if status == "PROPOSED":
        if labels["verification_id"] is not None:
            _fail("proposed labels cannot have verification records")
        return
    if status != "VERIFIED":
        _fail("invalid label status")
    vid = _text(labels["verification_id"], "verification ID", 128)
    record = records.get(vid)
    if record is None:
        _fail("verified labels require a separate explicit verification record")
    if (
        record["task_id"] != task["task_id"]
        or record["task_sha256"] != verification_binding(task, units)
        or record["relevant_ids"] != relevant
    ):
        _fail("verification record binding mismatch")
    used.add(vid)


def _validate(document: dict[str, Any], root: Path) -> None:
    _object(
        document,
        {
            "schema",
            "content_sha256",
            "units",
            "tasks",
            "verification_records",
            "limitations",
        },
        "manifest",
    )
    if document["schema"] != SCHEMA:
        _fail("unsupported dataset schema")
    _digest(document["content_sha256"])
    if manifest_content_hash(document) != document["content_sha256"]:
        _fail("manifest content digest mismatch")
    _texts(document["limitations"], "limitations")
    raw_units = document["units"]
    if not isinstance(raw_units, list) or len(raw_units) != 12:
        _fail("expected exactly 12 source units")
    units: dict[str, Any] = {}
    cache: dict[str, tuple[bytes, str, ast.Module]] = {}
    source_ids: set[str] = set()
    for unit in raw_units:
        _unit(unit, root, cache)
        if unit["id"] in units or unit["source_id"] in source_ids:
            _fail("duplicate source unit ID")
        units[unit["id"]] = unit
        source_ids.add(unit["source_id"])
    records: dict[str, Any] = {}
    if not isinstance(document["verification_records"], list):
        _fail("verification records must be a list")
    for record in document["verification_records"]:
        _object(
            record,
            {
                "id",
                "task_id",
                "task_sha256",
                "relevant_ids",
                "method",
                "reviewer",
                "evidence",
            },
            "verification record",
        )
        vid = _text(record["id"], "verification ID", 128)
        _text(record["task_id"], "reviewed task ID", 128)
        _digest(record["task_sha256"])
        _texts(record["relevant_ids"], "reviewed relevant IDs", 4)
        if record["method"] not in {"human_review", "deterministic_rule"}:
            _fail("invalid verification method")
        _text(record["reviewer"], "declared reviewer")
        _text(record["evidence"], "declared verification evidence")
        if vid in records:
            _fail("duplicate verification ID")
        records[vid] = record
    tasks = document["tasks"]
    if not isinstance(tasks, list) or len(tasks) != MAX_TASKS:
        _fail("expected exactly 24 tasks")
    counts = dict.fromkeys(SPLIT_COUNTS, 0)
    seen_tasks: set[str] = set()
    seen_queries: set[str] = set()
    ownership: dict[tuple[str, str], str] = {}
    used_records: set[str] = set()
    split_candidates: dict[str, set[str]] = {}
    unit_splits: dict[str, str] = {}
    for task in tasks:
        _object(task, TASK_FIELDS, "task")
        tid = _text(task["task_id"], "task ID", 128)
        if tid in seen_tasks:
            _fail("duplicate task ID")
        seen_tasks.add(tid)
        split = task["split"]
        if not isinstance(split, str) or split not in counts:
            _fail("invalid split")
        counts[split] += 1
        query = _normalized_query(_text(task["query"], "query", 256))
        if not query or query in seen_queries:
            _fail("duplicate or empty normalized query")
        seen_queries.add(query)
        group = _text(task["group"], "task group", 128)
        candidates = _texts(task["candidate_ids"], "candidate IDs", 4, 64)
        if len(candidates) != 4 or not set(candidates) <= units.keys():
            _fail("exactly four known candidates required")
        if split in split_candidates and split_candidates[split] != set(candidates):
            _fail("candidate pool must be frozen within each split")
        split_candidates[split] = set(candidates)
        requested = _texts(task["requested_symbols"], "requested symbols", 8, 128)
        declared = {units[uid]["symbol"].rsplit(".", 1)[-1] for uid in candidates}
        explicit = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", task["query"]))
        if not set(requested) <= declared & explicit:
            _fail("requested symbols must be declared and explicitly named in query")
        for path in _texts(task["named_files"], "named files", 4, 256):
            _relative(path)
        references = [("task group", group)]
        for uid in candidates:
            unit = units[uid]
            references.extend(
                (key, str(unit[key]).casefold())
                for key in ("id", "source_id", "owner_group", "path", "body_sha256")
            )
            unit_splits[uid] = split
        for key in references:
            if key in ownership and ownership[key] != split:
                _fail(f"cross-split overlap: {key[0]}")
            ownership[key] = split
        _verify_labels(task, units, records, used_records)
    if counts != SPLIT_COUNTS:
        _fail("required task splits are 12 train / 4 dev / 8 test")
    if set(unit_splits) != set(units):
        _fail("unused source units")
    if used_records != set(records):
        _fail("unbound verification record")
    for i, left in enumerate(raw_units):
        for right in raw_units[i + 1 :]:
            if unit_splits[left["id"]] != unit_splits[right["id"]] and _near(
                left["source_text"], right["source_text"]
            ):
                _fail("cross-split near-duplicate body")


@dataclass(frozen=True)
class Dataset:
    """Immutable validated snapshot; methods return fresh metadata-only objects."""

    _json: bytes

    @property
    def counts(self) -> dict[str, Any]:
        document = json.loads(self._json)
        tasks = document["tasks"]
        return {
            "tasks": len(tasks),
            "candidates_per_task": 4,
            "pairs": len(tasks) * 4,
            "units": len(document["units"]),
            "splits": dict(SPLIT_COUNTS),
            "proposed": sum(t["labels"]["status"] == "PROPOSED" for t in tasks),
            "verified": sum(t["labels"]["status"] == "VERIFIED" for t in tasks),
        }

    def requests(self, split: str) -> list[dict[str, Any]]:
        """No labels/split/group/task IDs go inside the scorer request."""
        if split not in SPLIT_COUNTS:
            _fail("unknown split")
        document = json.loads(self._json)
        units = {unit["id"]: unit for unit in document["units"]}
        return [
            {
                "task_id": task["task_id"],
                "request": {
                    "query": task["query"],
                    "candidates": [
                        {
                            "id": uid,
                            "path": units[uid]["path"],
                            "text": units[uid]["source_text"],
                            "symbols": [units[uid]["symbol"].rsplit(".", 1)[-1]],
                            "is_test": units[uid]["is_test"],
                            "defines_unit": units[uid]["defines_unit"],
                            "imports": [],  # Logical source-file mapping is unavailable.
                        }
                        for uid in task["candidate_ids"]
                    ],
                    "requested_symbols": list(task["requested_symbols"]),
                    "named_files": list(task["named_files"]),
                },
            }
            for task in document["tasks"]
            if task["split"] == split
        ]

    def assert_training_ready(self) -> None:
        """Gate only; does not fit, promote, or return held-out answer keys."""
        tasks = json.loads(self._json)["tasks"]
        if any(
            t["labels"]["status"] != "VERIFIED" for t in tasks if t["split"] == "train"
        ):
            _fail("training refused: training labels remain PROPOSED")


def load_dataset(path: Path, root: Path) -> Dataset:
    """Validate bounded strict JSON and every current source snapshot read-only."""
    try:
        if _link(root):
            _fail("source root cannot be a symlink/junction")
        source_root = root.resolve(strict=True)
        if not source_root.is_dir():
            _fail("source root must be a directory")
        data = _read(path)
        document = json.loads(
            data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant
        )
        _validate(document, source_root)
        return Dataset(_encode(document))
    except DatasetError:
        raise
    except (
        OSError,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        SyntaxError,
    ) as exc:
        raise DatasetError(f"invalid dataset: {exc}") from exc
