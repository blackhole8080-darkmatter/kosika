"""Explicit, typed model-call grants for pinned local toy artifacts.

Orchestration remains ordinary Kosika `use_model` steps. This adapter neither
selects a model nor starts an agent; it dispatches to bundled Kosika inference.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .ast import ModelParameters, Program
from .controls import ExecutionError
from .execution import current_model_execution
from .model import ModelProvider, ModelProviderError, ModelRequest, ModelResponse
from .model_artifacts import KosikaArtifactStore
from .model_steps import strict_json
from .modules import STD_ROOT, load_program
from .schema import schema_for_record, schemas_equal, validate

_DIGEST = re.compile(r"[0-9a-f]{64}")
INTERFACE = STD_ROOT / "artifact_call.kos"


class ArtifactSampleProvider:
    """A binding to ONE revision; active-registry changes cannot retarget it."""

    def __init__(
        self,
        store: KosikaArtifactStore,
        name: str,
        digest: str,
        policy_hash: str,
        input_schema: dict[str, Any],
        output_schema: dict[str, Any],
    ) -> None:
        if (
            not isinstance(digest, str)
            or not _DIGEST.fullmatch(digest)
            or not isinstance(policy_hash, str)
            or not _DIGEST.fullmatch(policy_hash)
        ):
            raise ValueError(
                "artifact and policy pins must be lowercase SHA-256 digests"
            )
        if policy_hash != store.policy_hash:
            raise ValueError("granted Kosika policy identity does not match")
        store._path(name, "active.json")  # Validate the logical name; do not follow it.
        self.store, self.name = store, name
        self.digest, self.policy_hash = digest, policy_hash
        self.input_schema, self.output_schema = input_schema, output_schema

    def complete(self, request: ModelRequest) -> ModelResponse:
        control = current_model_execution()
        if control is None:
            raise PermissionError(
                "artifact sampling requires a bounded runtime model call"
            )
        control.checkpoint()
        if (
            request.tools
            or not request.json_object
            or not schemas_equal(request.schema or {}, self.output_schema)
            or len(request.messages) != 2
            or request.messages[0].role != "system"
            or request.messages[1].role != "user"
            or request.model is not None
            or any(
                value is not None
                for value in (
                    request.temperature,
                    request.top_p,
                    request.frequency_penalty,
                    request.presence_penalty,
                    request.focus,
                )
            )
            or request.stop
        ):
            raise ModelProviderError(
                "artifact sampler supports only its typed sampling contract"
            )
        try:
            text = request.messages[1].content
            if len(text.encode("utf-8")) > 4096:
                raise ValueError("artifact sampling request exceeds 4 KiB")
            arguments = strict_json(text)
            validate(arguments, self.input_schema)
            if (
                request.max_output_tokens is not None
                and arguments["tokens"] > request.max_output_tokens
            ):
                raise ValueError("requested symbols exceed the host output cap")
            sample = self.store.sample_pinned(
                self.name,
                self.digest,
                self.policy_hash,
                arguments["prefix"],
                arguments["tokens"],
                parent=control,
            )
            result = {
                "generated": sample["generated"],
                "snapshot_digest": self.digest,
                "policy_hash": self.policy_hash,
            }
            validate(result, self.output_schema)
            return ModelResponse(content=json.dumps(result, allow_nan=False))
        except ExecutionError:
            raise
        except (OSError, ValueError, RuntimeError) as exc:
            raise ModelProviderError(f"artifact sampling refused: {exc}") from exc


def bind_artifact_model(
    program: Program,
    model_name: str,
    *,
    root: Path,
    name: str,
    digest: str,
    policy_hash: str,
) -> dict[str, ModelProvider]:
    """Grant one exact declared contract; no agent or derived-model reuse."""
    declaration = next(
        (item for item in program.models if item.name == model_name), None
    )
    if declaration is None:
        raise ValueError("artifact binding names an undeclared model")
    if (
        declaration.provider is not None
        or declaration.deployment is not None
        or declaration.parameters != ModelParameters()
        or declaration.plain
        or declaration.instruction is not None
        or declaration.evidence is not None
        or declaration.config
        or any(item.model == model_name for item in program.agents)
        or any(item.provider == model_name for item in program.models)
    ):
        raise ValueError(
            "artifact sampling grant is workflow-only; no agent, chat, or provider configuration"
        )
    interface = load_program(INTERFACE)
    input_schema = schema_for_record(interface, "ArtifactSampleRequest")
    output_schema = schema_for_record(interface, "ArtifactSampleResponse")
    if not schemas_equal(
        schema_for_record(program, declaration.input), input_schema
    ) or not schemas_equal(
        schema_for_record(program, declaration.output), output_schema
    ):
        raise ValueError(
            "artifact binding requires the exact sampling input/output records"
        )
    return {
        model_name: ArtifactSampleProvider(
            KosikaArtifactStore(root),
            name,
            digest,
            policy_hash,
            input_schema,
            output_schema,
        )
    }
