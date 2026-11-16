"""Storage/runtime boundary for Kosika-authored toy-model policy.

No artifact supplies executable code. A bundled .kos program decides admission
and performs sampling. This store only binds identities and persists snapshots.
Digests detect edits, not a malicious local writer who can replace every digest.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from .execution import ExecutionControl, ExecutionLimits
from .identity import program_identity
from .model_steps import strict_json
from .modules import STD_ROOT, load_program
from .run_results import parse_run_result
from .runtime import run

POLICY = STD_ROOT / "tiny_char_model.kos"
SCHEMA = "kosika.model-snapshot/v1"
MAX_BYTES = 262_144
ARTIFACT_LIMITS = ExecutionLimits(
    max_function_calls=1000,
    max_loop_iterations=250_000,
    max_steps=10,
    max_model_calls=1,
    max_tool_calls=1,
    deadline_seconds=5,
)
_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_DIGEST = re.compile(r"[0-9a-f]{64}")


def _encode(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("model artifact exceeds 256 KiB")
    return data


def _atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class KosikaArtifactStore:
    """Separate local store, intentionally excluded from general model routing."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve() / "kosika-artifacts"
        self.program = load_program(POLICY)
        self.policy_hash = program_identity(self.program)

    def _path(self, name: str, leaf: str) -> Path:
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise ValueError("invalid artifact name")
        path = (self.root / name / leaf).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("artifact path escapes its store")
        return path

    def _execute(
        self,
        workflow: str,
        value: dict[str, Any],
        control: ExecutionControl | None = None,
    ) -> dict[str, Any]:
        return run(
            self.program,
            workflow,
            None,
            inputs={"input": value},
            limits=ARTIFACT_LIMITS,
            _control=control,
        )

    def register(self, name: str, export: Path, source: Path) -> str:
        """An operator supplies a source identity, never code from the export.

        No claim that the recorded training loss is independently reproduced:
        the Kosika policy checks consistency and samples the actual weights.
        """
        pointer = self._path(name, "active.json")
        payload = parse_run_result(_read(export).decode("utf-8"), load_program(source))
        admitted = self._execute("validate_artifact", payload["result"])
        snapshot = {
            "schema": SCHEMA,
            "policy_hash": self.policy_hash,
            "source_program_hash": payload["program_hash"],
            "source_workflow": payload["workflow"],
            "inputs_sha256": payload["inputs_sha256"],
            "result_sha256": payload["result_sha256"],
            "artifact": admitted,
        }
        data = _encode(snapshot)
        if len(data) > MAX_BYTES:
            raise ValueError("model snapshot exceeds 256 KiB")
        digest = hashlib.sha256(data).hexdigest()
        revision = self._path(name, f"revisions/{digest}.json")
        if revision.exists():
            if _read(revision) != data:
                raise ValueError("existing snapshot was modified")
        else:
            _atomic(revision, data)
        # The old active pointer is untouched until validation/storage succeeds.
        _atomic(pointer, _encode({"digest": digest}))
        return digest

    def _snapshot(
        self, name: str, digest: str, control: ExecutionControl | None = None
    ) -> dict[str, Any]:
        if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
            raise ValueError("invalid snapshot digest")
        data = _read(self._path(name, f"revisions/{digest}.json"))
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("snapshot digest mismatch")
        snapshot = strict_json(data.decode("utf-8"))
        fields = {
            "schema",
            "policy_hash",
            "source_program_hash",
            "source_workflow",
            "inputs_sha256",
            "result_sha256",
            "artifact",
        }
        if not isinstance(snapshot, dict) or set(snapshot) != fields:
            raise ValueError("invalid snapshot envelope")
        if snapshot["schema"] != SCHEMA or snapshot["policy_hash"] != self.policy_hash:
            raise ValueError("snapshot schema or pinned Kosika policy changed")
        for field in ("source_program_hash", "inputs_sha256", "result_sha256"):
            if not isinstance(snapshot[field], str) or not _DIGEST.fullmatch(
                snapshot[field]
            ):
                raise ValueError("invalid provenance digest")
        if (
            hashlib.sha256(_encode(snapshot["artifact"])).hexdigest()
            != snapshot["result_sha256"]
        ):
            raise ValueError("artifact result digest mismatch")
        self._execute("validate_artifact", snapshot["artifact"], control)
        return snapshot

    def active_digest(self, name: str) -> str:
        pointer = strict_json(_read(self._path(name, "active.json")).decode("utf-8"))
        if not isinstance(pointer, dict) or set(pointer) != {"digest"}:
            raise ValueError("invalid active snapshot pointer")
        digest = pointer["digest"]
        if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
            raise ValueError("invalid snapshot digest")
        return digest

    def load(self, name: str) -> dict[str, Any]:
        return self._snapshot(name, self.active_digest(name))["artifact"]

    def activate(self, name: str, digest: str) -> None:
        """Explicit rollback/activation of an existing, revalidated revision."""
        self._snapshot(name, digest)
        _atomic(self._path(name, "active.json"), _encode({"digest": digest}))

    def sample(self, name: str, prefix: str = "a", tokens: int = 7) -> dict[str, Any]:
        return self._execute(
            "infer_artifact",
            {
                "artifact": self.load(name),
                "prefix": prefix,
                "tokens": tokens,
            },
        )

    def sample_pinned(
        self,
        name: str,
        digest: str,
        policy_hash: str,
        prefix: str,
        tokens: int | float,
        *,
        parent: ExecutionControl,
    ) -> dict[str, Any]:
        """Never follows the active pointer; both identities are explicit grants."""
        parent.checkpoint()
        if policy_hash != self.policy_hash:
            raise ValueError("granted Kosika policy identity does not match")
        control = ExecutionControl(ARTIFACT_LIMITS, parent=parent)
        artifact = self._snapshot(name, digest, control)["artifact"]
        return self._execute(
            "infer_artifact",
            {"artifact": artifact, "prefix": prefix, "tokens": tokens},
            control,
        )

    def inventory(self) -> tuple[list[dict[str, Any]], int]:
        models: list[dict[str, Any]] = []
        problems = 0
        if not self.root.is_dir():
            return models, problems
        for index, directory in enumerate(sorted(self.root.iterdir())):
            if index >= 128:
                problems += 1
                break
            try:
                digest = self.active_digest(directory.name)
                artifact = self._snapshot(directory.name, digest)["artifact"]
                models.append(
                    {
                        "name": directory.name,
                        "kind": "kosika-artifact",
                        "policy_hash": self.policy_hash,
                        "model": artifact["model"]["schema"],
                        "capabilities": ["toy-character-sampling"],
                        "tools": [],
                        "digest": digest,
                        "latency_ms": None,
                        "latency_samples": 0,
                        "latency_p95_ms": None,
                        "accuracy": None,
                        "examples": 0,
                        "context_chars": 0,
                    }
                )
            except (OSError, ValueError, RuntimeError):
                problems += 1
        return models, problems
