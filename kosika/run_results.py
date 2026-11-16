"""Generic integrity-checked Kosika run-result envelopes; no model policy."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .ast import Program
from .identity import program_identity
from .model_steps import strict_json


def write_run_result_json(
    target: Path,
    program: Program,
    workflow: str,
    inputs: dict[str, Any],
    result: dict[str, Any],
) -> str:
    """Atomically write a versioned JSON envelope around a checked Kosika result."""

    result_bytes = json.dumps(
        result,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    input_bytes = json.dumps(
        inputs,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    payload = {
        "schema": "kosika.run-result/v1",
        "program_hash": program_identity(program),
        "workflow": workflow,
        "inputs": inputs,
        "inputs_sha256": hashlib.sha256(input_bytes).hexdigest(),
        "result": result,
        "result_sha256": hashlib.sha256(result_bytes).hexdigest(),
    }
    encoded = (
        json.dumps(
            payload, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False
        )
        + "\n"
    ).encode("utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "wb",
            dir=target.parent,
            prefix=target.name + ".",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return hashlib.sha256(result_bytes).hexdigest()


def parse_run_result(text: str, program: Program) -> dict[str, Any]:
    payload = strict_json(text)
    required = {
        "schema",
        "program_hash",
        "workflow",
        "inputs",
        "inputs_sha256",
        "result",
        "result_sha256",
    }
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError("Input result must be an exact kosika.run-result/v1 envelope")
    if payload["schema"] != "kosika.run-result/v1":
        raise ValueError("Input result has an unsupported schema")
    if payload["program_hash"] != program_identity(program):
        raise ValueError("Input result belongs to a different Kosika program version")
    if not isinstance(payload["workflow"], str) or not payload["workflow"]:
        raise ValueError("Input result has no source workflow")
    source_workflow = next(
        (item for item in program.workflows if item.name == payload["workflow"]), None
    )
    if source_workflow is None:
        raise ValueError("Input result names a workflow that no longer exists")
    if not isinstance(payload["inputs"], dict) or not isinstance(
        payload["result"], dict
    ):
        raise ValueError("Input result inputs and result must be objects")
    input_bytes = json.dumps(
        payload["inputs"],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    input_hash = hashlib.sha256(input_bytes).hexdigest()
    if not isinstance(payload["inputs_sha256"], str) or not hmac.compare_digest(
        payload["inputs_sha256"], input_hash
    ):
        raise ValueError("Input result digest does not match its inputs")
    result_bytes = json.dumps(
        payload["result"],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    observed = hashlib.sha256(result_bytes).hexdigest()
    if not isinstance(payload["result_sha256"], str) or not hmac.compare_digest(
        payload["result_sha256"], observed
    ):
        raise ValueError("Input result digest does not match its typed result")
    return payload


def read_run_result_input(
    source: Path, program: Program, workflow_name: str
) -> dict[str, Any]:
    payload = parse_run_result(source.read_text(encoding="utf-8"), program)
    source_workflow = next(
        item for item in program.workflows if item.name == payload["workflow"]
    )
    target = next(
        (item for item in program.workflows if item.name == workflow_name), None
    )
    if target is None:
        raise ValueError(f"Unknown workflow {workflow_name!r}")
    if len(target.parameters) != 1:
        raise ValueError(
            "Input result requires a workflow with exactly one input record"
        )
    parameter = target.parameters[0]
    if parameter.type_name != source_workflow.output_type:
        raise ValueError(
            "Input result source output type does not match the target workflow input"
        )
    return {parameter.name: payload["result"]}
