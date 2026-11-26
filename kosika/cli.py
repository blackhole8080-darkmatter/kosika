from __future__ import annotations

import argparse
import contextlib
import getpass
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

from .approval_ledger import ApprovalLedger, ApprovalLedgerError
from .ast import Program, ToolDecl
from .command_model import CommandModelProvider
from .component_declaration import (
    ComponentDeclarationError,
    declaration_for_contract,
)
from .components import (
    MAX_MESSAGE_BYTES,
    ComponentContractError,
    bind_component,
    component_contract_to_dict,
    load_component_contract,
    parse_component_contract,
    verify_component_artifact,
)
from .controls import ControlledProvider, ExecutionError, ModelLimits
from .editor_features import EditorFeatureError, build_editor_features
from .environment import DECIDED as ENVIRONMENT_DECIDED
from .environment import Environment, EnvironmentError_, find_environment
from .events import (
    EVENT_BRIDGE_VERSION as BRIDGE_VERSION,
)
from .events import (
    EVENT_SCHEMA,
    EventValidationError,
    read_jsonl,
    validate_event,
    write_event_jsonl,
)
from .execution import ExecutionLimits
from .extensions import (
    ExtensionManifestError,
    extension_manifest_digest,
    load_extension_manifest,
)
from .language_adapters import (
    SUPPORTED_LANGUAGES,
    LanguageAdapterError,
    adapter_for_suffix,
)
from .lessons import Lessons
from .manifest import (
    ManifestError,
    MCPManifest,
    diff_manifests,
    format_manifest_diff,
    load_manifest,
    manifest_from_client,
    verify_server,
    write_manifest,
)
from .mcp_stdio import MCPProtocolError, MCPStdioClient
from .memory import bind_memory_tools
from .mindmap import build_mindmap, to_json, to_mermaid, to_text
from .model import (
    MODEL_PROTOCOLS,
    FailoverModelProvider,
    ModelProvider,
    ModelProviderError,
    ModelResponse,
    ModelToolCall,
    ModelUsage,
    OpenAICompatibleProvider,
    ScriptedModelProvider,
    scripted_response,
)
from .model_steps import strict_json
from .modules import load_program
from .network import (
    NetworkDirectory,
    load_network_manifest,
    new_network_manifest,
    render_directory,
    render_network,
    write_network_manifest,
)
from .project_analysis import ProjectAnalysisError, analyze_python_project
from .run_results import read_run_result_input as _read_run_result_input
from .run_results import write_run_result_json as _write_run_result_json
from .runtime import MockMCP, replay, run
from .schema import schema_for_tool_input, schema_for_type, schemas_equal
from .skills import (
    SKILLS_FOLDER,
    SkillCatalog,
    SkillCatalogError,
    SkillRouter,
    SkillRoutingError,
    load_skill_notes,
)
from .source_map import (
    SourceMapError,
    build_source_map,
)
from .source_map import to_mermaid as render_source_map_mermaid
from .source_map import to_text as render_source_map_text
from .synapse_bridge import normalize_events
from .system_tools import bind_system_tools, system_kind
from .tracing import start as start_tracing

if TYPE_CHECKING:
    # Only for a name written in an annotation. Importing the agent loop
    # here would make every command, `--help` included, load it.
    from .agent import ApprovalRecord


def command_metavar(subparsers: Any) -> str:
    """Build the top-level usage list from the parsers that are registered.

    The list used to be a hand-maintained tuple, which silently drifted: every
    new command had to be remembered in two places, and the missing entries were
    invisible in `--help` because argparse still printed their help lines. The
    metavar is therefore derived from the subparsers themselves, so registering
    a parser is the single act that makes a command discoverable.
    """

    return "{" + ",".join(subparsers.choices) + "}"


def analyze_source_file(path: Path) -> dict[str, Any]:
    """Analyze one source file with the adapter for its language."""

    adapter = adapter_for_suffix(path.suffix)
    if adapter is None:
        supported = ", ".join(sorted(SUPPORTED_LANGUAGES))
        raise LanguageAdapterError(
            f"No structural adapter for {path.suffix or 'this file type'}; "
            f"supported languages: {supported}"
        )
    return adapter.analyze_file(path)


def _render_journal_text(report: dict[str, Any]) -> str:
    lines = [
        f"Journal: {report['path']}",
        f"Kind: {report['kind']}",
    ]
    agent = report.get("agent")
    if isinstance(agent, dict):
        lines.extend(
            [
                f"State: {agent['state']}",
                f"Plan hash: {agent['plan_hash']}",
                f"Binding ID: {agent['binding_id']}",
                f"Checkpoint: {json.dumps(agent['checkpoint'], sort_keys=True)}",
            ]
        )
    workflow = report.get("workflow")
    if isinstance(workflow, dict):
        steps = workflow.get("steps", [])
        lines.append(f"Workflow steps: {len(steps)}")
        for item in steps:
            lines.append(
                f"  {json.dumps(item['step'], separators=(',', ':'))}: {item['state']}"
            )
    return "\n".join(lines)


def _agent_model_fixture(path: Path, model_name: str) -> ModelProvider:
    payload = strict_json(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or model_name not in payload:
        raise ValueError(
            f"Agent model fixture must contain responses for {model_name!r}"
        )
    raw_responses = payload[model_name]
    if (
        not isinstance(raw_responses, list)
        or not raw_responses
        or any(not isinstance(item, dict) for item in raw_responses)
    ):
        raise ValueError(
            f"Agent model fixture {model_name!r} requires a nonempty response list"
        )
    responses: list[ModelResponse] = []
    for index, item in enumerate(raw_responses):
        content = item.get("content")
        if content is not None and not isinstance(content, str):
            raise ValueError(
                f"Agent model fixture response {index} content must be text or null"
            )
        finish_reason = item.get("finish_reason", "stop")
        if not isinstance(finish_reason, str):
            raise ValueError(
                f"Agent model fixture response {index} finish_reason must be text"
            )
        raw_calls = item.get("tool_calls", [])
        if not isinstance(raw_calls, list):
            raise ValueError(
                f"Agent model fixture response {index} tool_calls must be a list"
            )
        calls: list[ModelToolCall] = []
        for call in raw_calls:
            if (
                not isinstance(call, dict)
                or not isinstance(call.get("id"), str)
                or not isinstance(call.get("name"), str)
                or not isinstance(call.get("arguments"), dict)
            ):
                raise ValueError(
                    f"Agent model fixture response {index} contains an invalid tool call"
                )
            calls.append(ModelToolCall(call["id"], call["name"], call["arguments"]))
        usage = item.get("usage")
        if usage is not None and not isinstance(usage, dict):
            raise ValueError(
                f"Agent model fixture response {index} usage must be an object"
            )
        try:
            model_usage = ModelUsage(**usage) if usage is not None else None
        except TypeError as exc:
            raise ValueError(
                f"Agent model fixture response {index} usage is invalid"
            ) from exc
        responses.append(
            ModelResponse(
                content=content,
                tool_calls=tuple(calls),
                finish_reason=finish_reason,
                usage=model_usage,
            )
        )
    return ScriptedModelProvider(responses)


def _agent_tool_fixture(path: Path) -> dict[str, Any]:
    payload = strict_json(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not payload:
        raise ValueError("Agent tool fixture must be a nonempty object")
    for name, value in payload.items():
        if not isinstance(name, str) or not isinstance(value, (dict, list)):
            raise ValueError(
                "Agent tool fixture values must be output records or record lists"
            )
        if isinstance(value, list) and (
            not value or any(not isinstance(item, dict) for item in value)
        ):
            raise ValueError("Agent tool fixture record lists must be nonempty objects")
    return payload


def _agent_tool_fixture_result(fixture: dict[str, Any], declaration: ToolDecl) -> Any:
    from .agent import AgentLoopError

    value = fixture.get(declaration.name, fixture.get(declaration.operation))
    if value is None:
        raise AgentLoopError(
            f"Agent tool fixture has no result for {declaration.name!r}"
        )
    if isinstance(value, list):
        if not value:
            raise AgentLoopError(
                f"Agent tool fixture has no remaining result for {declaration.name!r}"
            )
        return value.pop(0)
    return value


def _run_agent_command(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> int:
    from .agent import AgentLoop, AgentLoopError, ApprovalRecord
    from .checker import check
    from .durable import AgentExecutionSession

    if args.mcp_server is not None and args.mcp_manifest is None:
        parser.error("--mcp-manifest is required when --mcp-server is used")
    if args.mcp_server is None and args.mcp_manifest is not None:
        parser.error("--mcp-manifest requires --mcp-server")
    if args.tool_fixture is not None and args.mcp_server is not None:
        parser.error("--tool-fixture cannot be combined with --mcp-server")
    if args.tool_fixture is not None and args.mcp_manifest is not None:
        parser.error("--tool-fixture cannot be combined with --mcp-manifest")

    if (args.approval_plan_hash is None) != (args.approval_action_hash is None):
        parser.error(
            "--approval-plan-hash and --approval-action-hash must be used together"
        )
    if args.resume and args.journal is None:
        parser.error("--resume requires --journal")
    if args.journal is not None and not args.binding_id:
        parser.error("--binding-id is required with --journal")
    if args.models is not None and (
        args.model or args.model_fixture is not None or args.virtual_model is not None
    ):
        parser.error(
            "Use --models on its own, without --model, --model-fixture, "
            "or --virtual-model"
        )

    program = load_program(args.source)
    check(program)
    agent_decl = next(
        (agent for agent in program.agents if agent.name == args.agent),
        None,
    )
    if agent_decl is None:
        parser.error(f"Unknown Kosika agent {args.agent!r}")
    declared_model = next(
        (model for model in program.models if model.name == agent_decl.model),
        None,
    )
    model_name = args.model or (
        declared_model.deployment if declared_model is not None else None
    )
    if args.model_fixture is not None and not model_name and declared_model is not None:
        model_name = declared_model.name
    if args.models is not None and declared_model is None:
        parser.error("--models requires an agent that declares a model")
    if agent_decl.work is not None and agent_decl.model is None:
        # This command runs the bounded agent loop, which is a model's. An
        # agent that works by a workflow has no loop to run: run the work.
        parser.error(
            f"Agent {agent_decl.name!r} works by {agent_decl.work!r} with no "
            f"model: run it as a workflow with `kosika run FILE --workflow "
            f"{agent_decl.work}`"
        )
    if not model_name and args.models is None:
        parser.error(
            "--model is required unless the selected agent references a model "
            "with a deployment (or set KOSIKA_MODEL), or --model-fixture is used"
        )
    input_value: dict[str, Any] | None = None
    if args.input is not None:
        try:
            parsed_input = strict_json(args.input.read_text(encoding="utf-8"))
        except (OSError, TypeError, ValueError) as exc:
            parser.error(f"Invalid agent input JSON: {exc}")
        if not isinstance(parsed_input, dict):
            parser.error("Agent input must be a JSON object")
        input_value = parsed_input
    if declared_model is not None and input_value is None:
        parser.error(
            "--input is required for agents with a declared model; "
            "the file must match the model input record"
        )
    if declared_model is None and input_value is not None:
        parser.error("--input requires the selected agent to declare a model")
    task = args.task or "Run the agent."
    try:
        tool_fixture = (
            _agent_tool_fixture(args.tool_fixture)
            if args.tool_fixture is not None
            else None
        )
    except (OSError, TypeError, ValueError) as exc:
        print(f"Agent fixture failed safely: {exc}", file=sys.stderr)
        return 2
    try:
        skill_router = SkillRouter(SkillCatalog.from_directories(args.skill_dir))
    except SkillCatalogError as exc:
        print(f"Skill catalog failed: {exc}", file=sys.stderr)
        return 2
    with contextlib.ExitStack() as stack:
        client: MCPStdioClient | None = None
        if args.mcp_server is not None:
            manifest = load_manifest(args.mcp_manifest)
            client = stack.enter_context(
                MCPStdioClient([sys.executable, str(args.mcp_server)])
            )
            verify_server(client, manifest)

        def execute_tool(declaration: ToolDecl, arguments: dict[str, Any]) -> Any:
            if client is not None and manifest is not None:
                if manifest.source != declaration.source:
                    raise AgentLoopError(
                        f"Pinned manifest source {manifest.source!r} does not match "
                        f"tool source {declaration.source!r}"
                    )
                pinned = manifest.tools.get(declaration.operation)
                if pinned is None:
                    raise AgentLoopError(
                        f"No pinned manifest entry for MCP tool {declaration.operation!r}"
                    )
                input_schema = schema_for_tool_input(program, declaration.input)
                if not schemas_equal(pinned.input_schema, input_schema):
                    raise AgentLoopError(
                        f"Pinned input schema for {declaration.operation!r} does not "
                        f"match Kosika input record {declaration.input!r}"
                    )
                return client.call_tool(
                    declaration.operation,
                    arguments,
                    input_schema=input_schema,
                    output_schema=schema_for_type(program, declaration.output),
                )
            if tool_fixture is not None:
                return _agent_tool_fixture_result(tool_fixture, declaration)
            return MockMCP().call(declaration.source, declaration.operation)

        try:
            provider: Any
            provider_model = (
                model_name if isinstance(model_name, str) else str(agent_decl.model)
            )
            if args.models is not None:
                # The agent's declared model is answered by whatever route the
                # person named: an endpoint, or a command such as the Langflow
                # bridge. A command is given no tools, so such an agent cannot
                # declare any.
                try:
                    agent_routes = _model_route_bindings(
                        args.models, program, "openai", 300.0
                    )
                except ValueError as exc:
                    print(f"Agent models failed safely: {exc}", file=sys.stderr)
                    return 2
                if agent_decl.model not in agent_routes:
                    print(
                        f"Agent models failed safely: {args.models} names no "
                        f"route for the agent's model {agent_decl.model!r}",
                        file=sys.stderr,
                    )
                    return 2
                provider = agent_routes[agent_decl.model]
            elif args.model_fixture is not None:
                provider = _agent_model_fixture(args.model_fixture, provider_model)
            else:
                provider = OpenAICompatibleProvider(
                    args.model_url,
                    provider_model,
                    api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
                )
            if args.virtual_model is not None:
                from .virtual_model import VirtualModelProvider

                provider = VirtualModelProvider(provider, args.virtual_model)
        except (OSError, TypeError, ValueError) as exc:
            print(f"Agent fixture failed safely: {exc}", file=sys.stderr)
            return 2
        loop = AgentLoop(
            program,
            provider,
            execute_tool,
            max_steps=args.max_steps,
            deadline_seconds=args.deadline_seconds,
            approval_ledger=ApprovalLedger(args.approval_ledger)
            if args.approval_ledger is not None
            else None,
            skill_router=skill_router,
            skill_policy=args.skill_policy,
            explicit_skills=tuple(args.skill),
            max_skills=args.max_skills,
        )
        agent_session = (
            AgentExecutionSession(
                args.journal,
                binding_id=args.binding_id,
                resume=args.resume,
            )
            if args.journal is not None
            else None
        )
        try:
            current_plan_hash = loop.plan_hash_for(
                args.agent,
                task,
                input_value=input_value,
            )
            approval = None
            if args.approval_plan_hash is not None:
                approval = ApprovalRecord(
                    plan_hash=args.approval_plan_hash,
                    approved_by=args.approved_by,
                    action_hash=args.approval_action_hash,
                )
            print(f"Plan hash: {current_plan_hash}")
            result = loop.run(
                args.agent,
                task,
                input_value=input_value,
                system_prompt=args.system_prompt,
                approval=approval,
                trace_path=args.trace,
                session=agent_session,
            )
        except (
            AgentLoopError,
            ModelProviderError,
            MCPProtocolError,
            SkillRoutingError,
        ) as exc:
            print(f"Agent failed safely: {exc}", file=sys.stderr)
            return 2
        if result.selected_skills:
            print(f"Skills: {', '.join(result.selected_skills)}")
        if result.structured_output is not None:
            print(json.dumps(result.structured_output, indent=2, sort_keys=True))
        else:
            print(result.content)
        if args.trace is not None:
            print(f"Trace: {args.trace}")
        print(f"Model steps: {result.model_steps}")
        return 0


def _assistant_provider(args: argparse.Namespace) -> ModelProvider | None:
    if args.fixture is not None:
        if args.model:
            raise ValueError("Use either --fixture or a live model, not both")
        payload = strict_json(args.fixture.read_text(encoding="utf-8"))
        responses: Any = payload
        if isinstance(payload, dict):
            responses = payload.get("responses")
        if (
            not isinstance(responses, list)
            or not responses
            or any(not isinstance(item, str) or not item.strip() for item in responses)
        ):
            raise ValueError(
                "Assistant fixture must be a nonempty JSON list of response strings"
            )
        return ScriptedModelProvider(
            [ModelResponse(content=response) for response in responses]
        )
    if args.model:
        return OpenAICompatibleProvider(
            args.model_url,
            args.model,
            api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
        )
    return None


def _model_fixture_bindings(path: Path) -> dict[str, ModelProvider]:
    payload = strict_json(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(
            "Model fixture must map model names to lists of output records"
        )
    providers: dict[str, ModelProvider] = {}
    for name, results in payload.items():
        if (
            not isinstance(results, list)
            or not results
            or any(not isinstance(item, dict) for item in results)
        ):
            raise ValueError(
                f"Model fixture {name!r} requires a nonempty list of records"
            )
        providers[name] = ScriptedModelProvider(
            [
                scripted_response(item, number=number)
                for number, item in enumerate(results, 1)
            ]
        )
    return providers


DEFAULT_LOCAL_MODEL_URL = "http://localhost:11434/v1"


def _meaning(args: argparse.Namespace) -> Any:
    """The search-by-meaning grant, or None when no embedding model is named."""

    name = getattr(args, "embed_model", None)
    if not name:
        return None
    from .embeddings import Meaning, default_store, ollama_embedder

    url = (
        getattr(args, "embed_url", None)
        or getattr(args, "model_url", None)
        or DEFAULT_LOCAL_MODEL_URL
    )
    # Embeddings are asked of Ollama's own address, without the /v1 that
    # its OpenAI-compatible chat address ends in.
    base = url.rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return Meaning(ollama_embedder(name, base), name, default_store())


def _model_route_bindings(
    path: Path, program: Program, default_protocol: str, timeout: float = 60.0
) -> dict[str, ModelProvider]:
    """Read `--models FILE`: one real model for each declared model it names.

    The file belongs to the person running the program. A `.kos` file can
    name a model such as `cheap`; only this file says what `cheap` is.
    """

    try:
        routes = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read --models file {path}: {exc}") from exc
    declared = {model.name for model in program.models if model.provider is None}
    if not isinstance(routes, dict) or not routes:
        raise ValueError("--models file must map declared model names to routes")
    bindings: dict[str, ModelProvider] = {}
    for name, route in routes.items():
        if name not in declared:
            known = ", ".join(sorted(declared)) or "none"
            raise ValueError(
                f"--models names {name!r}, which this program does not "
                f"declare; declared: {known}"
            )
        if not isinstance(route, dict):
            raise ValueError(f"--models route for {name!r} must be an object")
        route_command = route.get("command")
        if route_command is not None:
            if (
                set(route) != {"command"}
                or not isinstance(route_command, list)
                or not route_command
                or not all(isinstance(part, str) for part in route_command)
            ):
                raise ValueError(
                    f"--models route for {name!r}: command must be a list of "
                    "text, with no other key"
                )
            bindings[name] = CommandModelProvider(route_command)
            where = f"command {route_command[0]!r}"
        else:
            if "fallbacks" in route and set(route) <= {"fallbacks", "state"}:
                fallbacks = route["fallbacks"]
                if not isinstance(fallbacks, list) or not fallbacks:
                    raise ValueError(
                        f"--models route for {name!r}: fallbacks must be a non-empty list"
                    )
                providers: list[ModelProvider] = []
                capabilities: list[set[str]] = []
                labels: list[str] = []
                for candidate in fallbacks:
                    if not isinstance(candidate, dict) or set(candidate) - {
                        "model",
                        "url",
                        "protocol",
                        "timeout",
                        "capabilities",
                    }:
                        raise ValueError(
                            f"--models route for {name!r}: each fallback needs a model and may set url and protocol"
                        )
                    model_id = candidate.get("model")
                    protocol = candidate.get("protocol", default_protocol)
                    if not isinstance(model_id, str) or not model_id:
                        raise ValueError(
                            f"--models route for {name!r}: fallback model must be non-empty text"
                        )
                    if protocol not in MODEL_PROTOCOLS:
                        raise ValueError(
                            f"--models route for {name!r} has unknown protocol {protocol!r}"
                        )
                    declared_capabilities = candidate.get(
                        "capabilities", ["text", "tools"]
                    )
                    if (
                        not isinstance(declared_capabilities, list)
                        or not all(
                            isinstance(item, str) for item in declared_capabilities
                        )
                        or set(declared_capabilities) - {"text", "tools"}
                    ):
                        raise ValueError(
                            f"--models route for {name!r}: capabilities may contain only text and tools"
                        )
                    candidate_timeout = candidate.get("timeout", timeout)
                    if (
                        isinstance(candidate_timeout, bool)
                        or not isinstance(candidate_timeout, (int, float))
                        or candidate_timeout <= 0
                    ):
                        raise ValueError(
                            f"--models route for {name!r}: fallback timeout must be positive"
                        )
                    url = (
                        candidate.get("url")
                        or os.environ.get("KOSIKA_MODEL_URL")
                        or (
                            DEFAULT_LOCAL_MODEL_URL.removesuffix("/v1")
                            if protocol == "ollama"
                            else DEFAULT_LOCAL_MODEL_URL
                        )
                    )
                    providers.append(
                        OpenAICompatibleProvider(
                            url,
                            model_id,
                            api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
                            protocol=protocol,
                            timeout=float(candidate_timeout),
                        )
                    )
                    capabilities.append(set(declared_capabilities))
                    labels.append(f"{model_id!r} at {url}")
                state_file = route.get("state")
                if state_file is not None and (
                    not isinstance(state_file, str) or not state_file.strip()
                ):
                    raise ValueError(
                        f"--models route for {name!r}: state must be a relative file path"
                    )
                state_path = (
                    (path.parent / state_file).resolve() if state_file else None
                )
                bindings[name] = FailoverModelProvider(
                    providers, capabilities=capabilities, state_path=state_path
                )
                where = "fallback chain " + " -> ".join(labels)
            else:
                unknown = set(route) - {"model", "url", "protocol"}
                model_id = route.get("model")
                if unknown or not isinstance(model_id, str) or not model_id:
                    raise ValueError(
                        f"--models route for {name!r} needs a model name and may "
                        "set only url and protocol, or provide fallbacks"
                    )
                protocol = route.get("protocol", default_protocol)
                if protocol not in MODEL_PROTOCOLS:
                    raise ValueError(
                        f"--models route for {name!r} has unknown protocol {protocol!r}"
                    )
                url = (
                    route.get("url")
                    or os.environ.get("KOSIKA_MODEL_URL")
                    or (
                        DEFAULT_LOCAL_MODEL_URL.removesuffix("/v1")
                        if protocol == "ollama"
                        else DEFAULT_LOCAL_MODEL_URL
                    )
                )
                bindings[name] = OpenAICompatibleProvider(
                    url,
                    model_id,
                    api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
                    protocol=protocol,
                    timeout=timeout,
                )
                where = f"model {model_id!r} at {url}"
        print(f"{name}: {where}", file=sys.stderr)
    return bindings


def _workflow_model_bindings(
    args: argparse.Namespace, program: Program
) -> dict[str, ModelProvider]:
    artifact_grant = getattr(args, "artifact_model", None)
    if artifact_grant is not None:
        if any(
            getattr(args, key, None)
            for key in (
                "model_binding",
                "model",
                "model_url",
                "model_fixture",
                "models",
                "model_command",
                "capability",
                "env",
            )
        ):
            raise ValueError(
                "--artifact-model is exclusive with provider, fixture, capability and environment bindings"
            )
        from .artifact_calls import bind_artifact_model

        declared_model, artifact_name, snapshot_pin, policy_pin = artifact_grant
        return bind_artifact_model(
            program,
            declared_model,
            root=args.vmos_root,
            name=artifact_name,
            digest=snapshot_pin,
            policy_hash=policy_pin,
        )
    live = (args.model_binding, args.model, args.model_url)
    command = getattr(args, "model_command", None)
    routes = getattr(args, "models", None)
    capability = getattr(args, "capability", None)
    if capability is not None:
        if any(live) or command is not None or routes is not None:
            raise ValueError(
                "Use --capability on its own, without --model, --model-url, "
                "--model-binding, --models, or --model-command"
            )
        if getattr(args, "model_fixture", None) is not None:
            raise ValueError("Use either --capability or --model-fixture")
        from .virtual_os import DEFAULT_ROOT, VirtualOS, VirtualOSError

        try:
            kernel = VirtualOS(getattr(args, "vmos_root", None) or DEFAULT_ROOT)
            decision = kernel.resolve(capability)
            for warning in decision.warnings:
                print(f"warn: {warning}", file=sys.stderr)
            routed = kernel.provider_for(
                decision.card,
                timeout=getattr(args, "model_timeout", None) or 60.0,
            )
        except VirtualOSError as exc:
            raise ValueError(
                f"--capability {capability!r} could not be routed: {exc}"
            ) from exc
        declared = [model.name for model in program.models if model.provider is None]
        if not declared:
            raise ValueError(
                "--capability was given, but this program declares no model"
            )
        print(
            f"Virtual model {decision.card.name!r} ({decision.reason}) "
            f"answers for: {', '.join(declared)}",
            file=sys.stderr,
        )
        return dict.fromkeys(declared, routed)
    if routes is not None:
        if any(live) or command is not None or args.model_fixture is not None:
            raise ValueError(
                "Use --models on its own, without --model, --model-url, "
                "--model-binding, --model-command, or --model-fixture"
            )
        return _model_route_bindings(
            routes,
            program,
            args.model_protocol,
            getattr(args, "model_timeout", None) or 60.0,
        )
    if command is not None:
        if any(live) or args.model_fixture is not None:
            raise ValueError(
                "Use --model-command on its own, without --model, --model-url, "
                "--model-binding, or --model-fixture"
            )
        declared_models = [m.name for m in program.models if m.provider is None]
        if not declared_models:
            raise ValueError(
                "--model-command was given, but this program declares no model"
            )
        provider_from_command = CommandModelProvider(command)
        print(
            f"Command {command[0]!r} answers for: {', '.join(declared_models)}",
            file=sys.stderr,
        )
        return dict.fromkeys(declared_models, provider_from_command)
    if args.model_fixture is not None:
        if any(live):
            raise ValueError(
                "Use either --model-fixture or an explicit live model binding"
            )
        return _model_fixture_bindings(args.model_fixture)

    if not any(live):
        return {}
    if not args.model:
        raise ValueError(
            "A live binding needs --model NAME. Add --model-binding to grant "
            "one declared model, or omit it to grant every declared model."
        )
    # Thinking steps' generated models borrow a declared model's binding.
    declared = [model.name for model in program.models if model.provider is None]
    if args.model_binding is not None:
        if not args.model_url:
            raise ValueError("--model-binding requires --model and --model-url")
        granted = [args.model_binding]
        url = args.model_url
    else:
        # `--model NAME` on its own is the short form: the person running the
        # program grants that one provider to every model the program declares.
        if not declared:
            raise ValueError("--model was given, but this program declares no model")
        granted = declared
        url = (
            args.model_url
            or os.environ.get("KOSIKA_MODEL_URL")
            or (
                DEFAULT_LOCAL_MODEL_URL.removesuffix("/v1")
                if args.model_protocol == "ollama"
                else DEFAULT_LOCAL_MODEL_URL
            )
        )
        print(
            f"Model {args.model!r} at {url} answers for: {', '.join(granted)}",
            file=sys.stderr,
        )
    # `--model fast,strong=big`: every declared model is answered by `fast`,
    # except the one the program calls `strong`, which is answered by `big`.
    base, *others = [part.strip() for part in args.model.split(",")]
    overrides: dict[str, str] = {}
    for part in others:
        declared_name, found, real = part.partition("=")
        if not found or not declared_name.strip() or not real.strip():
            raise ValueError(
                f"--model part {part!r} must look like NAME=MODEL, where NAME "
                "is a model the program declares"
            )
        if declared_name.strip() not in granted:
            raise ValueError(
                f"--model names {declared_name.strip()!r}, which is not a model "
                f"this program declares; it declares: {', '.join(granted)}"
            )
        overrides[declared_name.strip()] = real.strip()
    if not base or "=" in base:
        raise ValueError("--model must begin with the model that answers by default")

    def provider_for(name: str) -> ModelProvider:
        return OpenAICompatibleProvider(
            url,
            name,
            api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
            protocol=args.model_protocol,
            timeout=getattr(args, "model_timeout", None) or 60.0,
            context=getattr(args, "model_context", None),
        )

    made = {name: provider_for(name) for name in {base, *overrides.values()}}
    return {name: made[overrides.get(name, base)] for name in granted}


def _quoted_source(said: Exception | str, source: Path) -> str:
    """The line a refusal points at, quoted under it, when that line is there.

    A position alone is a column to count; the line is what a reader can see
    was meant, and what a model can copy right.
    """

    from .code_checks import quoted_line

    try:
        return quoted_line(str(said), source.read_text(encoding="utf-8"))
    except OSError:
        return ""


def _failure_line(source: Path) -> str:
    """Where the first diagnostic points, when a truthful position exists."""
    from .development import check_project

    try:
        report = check_project(source)["diagnostics"]
        position = report["diagnostics"][0]["range"]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return ""
    if not isinstance(position, dict):
        return ""
    start = position["start"]
    return f" (line {start['line'] + 1}, column {start['character'] + 1})"


def _check_command(args: Any) -> int:
    """Check every file named, in this one process.

    What a check costs is loading and checking the program, and starting the
    engine at all is most of that for a small file. Several files in one
    command share that one start. Each is reported, and a file that fails
    does not hide the ones after it.
    """

    sources = args.source
    if args.format == "json":
        from .development import check_project

        if len(sources) == 1:
            payload = check_project(sources[0])["diagnostics"]
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0 if payload["ok"] else 2
        reports = [
            {"source": str(source), **check_project(source)["diagnostics"]}
            for source in sources
        ]
        print(json.dumps(reports, indent=2, sort_keys=True))
        return 0 if all(report["ok"] for report in reports) else 2
    failed = 0
    many = len(sources) > 1
    for source in sources:
        try:
            # `load_program` checks what it loads and runs the program's own
            # tests, so a file that prints OK here is sound and passing.
            load_program(source)
        except (ValueError, OSError) as exc:
            # A message about a file that does not name it is a message about
            # an unknown file, once more than one was asked about.
            at = f"{source}: " if many else ""
            print(f"Check failed: {at}{exc}{_failure_line(source)}", file=sys.stderr)
            failed += 1
            continue
        print(f"OK: {source}")
    return 2 if failed else 0


def _ask_approval(
    request: dict[str, Any], approved_by: str | None
) -> ApprovalRecord | None:
    """Show one pending action and ask the person at the terminal about it.

    Returns an approval bound to exactly that action, or None when it is
    refused or nobody is there to ask. The answer covers this one call with
    these arguments only; the next action is asked about separately.
    """
    from .agent import ApprovalRecord
    from .durable import PLAN_TOOL

    if not sys.stdin.isatty():
        return None
    is_plan = request["tool"] == PLAN_TOOL
    if is_plan:
        print(
            f"\nAgent {request['arguments']['agent']} wants to carry out this "
            "plan, in this order, and nothing else:",
            file=sys.stderr,
        )
        for at, action in enumerate(request["arguments"]["actions"], 1):
            print(
                f"  {at}. {action['tool']}  "
                f"{json.dumps(action['arguments'], ensure_ascii=False)}",
                file=sys.stderr,
            )
        for warning in request["arguments"].get("warnings", []):
            print(f"  ! checked and found wrong: {warning}", file=sys.stderr)
    else:
        print(
            "\nApproval needed before this action runs:\n"
            f"  step      : {' / '.join(request['step'])}\n"
            f"  tool      : {request['tool']}\n"
            f"  arguments : {json.dumps(request['arguments'], ensure_ascii=False)}",
            file=sys.stderr,
        )
    try:
        answer = input(
            "Approve this whole plan? [y/N] "
            if is_plan
            else "Approve this one action? [y/N] "
        )
    except EOFError:
        return None
    if answer.strip().lower() not in ("y", "yes"):
        print("Refused. Nothing was run.", file=sys.stderr)
        return None
    return ApprovalRecord(
        plan_hash=request["plan_hash"],
        action_hash=request["action_hash"],
        approved_by=approved_by or getpass.getuser(),
        reason="approved at the terminal",
    )


def _environment_model_bindings(
    environment: Environment, program: Program
) -> dict[str, ModelProvider]:
    """The models an environment names, for the models a program declares.

    A model named in the environment that this program does not declare is
    left out: one environment serves every program of a project.
    """

    if environment.fixture is not None:
        return _model_fixture_bindings(environment.fixture)
    declared = {model.name for model in program.models if model.provider is None}
    bindings: dict[str, ModelProvider] = {}
    for name, route in environment.models.items():
        if name not in declared:
            continue
        url = route.url or (
            DEFAULT_LOCAL_MODEL_URL.removesuffix("/v1")
            if route.protocol == "ollama"
            else DEFAULT_LOCAL_MODEL_URL
        )
        bindings[name] = OpenAICompatibleProvider(
            url,
            route.model,
            api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
            protocol=route.protocol,
            timeout=60.0,
        )
        print(f"{name}: model {route.model!r} at {url}", file=sys.stderr)
    return bindings


def _missing_model_hint(program: Program, message: str) -> str:
    if "has no authorized host binding" not in message or not program.models:
        return ""
    return (
        "\nThis program declares a model, and a declaration alone grants no "
        "access. Add --model NAME to use a local model (default endpoint "
        f"{DEFAULT_LOCAL_MODEL_URL}), or --model-fixture FILE to run offline."
    )


def _no_folder(given: Path) -> str:
    """Why a folder named on the command line cannot be used, with the place
    that was actually looked in, since a short name is read from where the
    command was run."""

    looked = given.resolve()
    if given.is_absolute():
        return f"{given} is not a folder"
    return (
        f"{given} is not a folder. I looked for {looked}. "
        "If it is somewhere else, give its full path."
    )


def _timeline_event(
    sequence: int,
    event_type: str,
    status: str,
    *,
    workflow: str | None = None,
    error_type: str | None = None,
    message: str | None = None,
) -> dict[str, Any]:
    """Build one validated normalized lifecycle event for the event stream."""

    event: dict[str, Any] = {
        "schema": EVENT_SCHEMA,
        "bridge_version": BRIDGE_VERSION,
        "event_id": f"kosika-cli-{sequence:04d}-{event_type}",
        "sequence": sequence,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "bus": "synapse",
        "source": "kosika",
        "region": "kosika",
        "type": event_type,
        "status": status,
        "replay": False,
    }
    if workflow is not None:
        event["workflow"] = workflow
    if message is not None:
        event["payload"] = {
            "message": message[:512],
            **({"error_type": error_type} if error_type else {}),
        }
    return validate_event(event)


def _cli_approval_event(sequence: int) -> dict[str, Any]:
    """One normalized approval-pause event using the shared lifecycle identity."""

    return _timeline_event(sequence, "kosika_approval_pending", "pending")


def _publish_run_events(
    args: argparse.Namespace, trace: Path
) -> tuple[dict[str, Any], ...] | None:
    """Load the completed raw trace, normalize it, and write the stream file."""

    assert args.event_trace is not None
    if args.event_trace.resolve() == trace.resolve():
        raise ValueError(
            "--event-trace must differ from the raw trace path; "
            "normalized and raw replay streams stay separate"
        )
    raw_events = read_jsonl(trace)
    if not raw_events:
        print("Event stream: raw trace is empty; nothing normalized to publish.")
        return None
    normalized = normalize_events(raw_events)
    write_event_jsonl(args.event_trace, normalized)
    return normalized


def lesson_census(trace: Path) -> dict[str, Any] | None:
    """Count model answers by whether they came from kept lessons or a live model.

    Reads a completed trace and returns counts of ``model_return`` events:
    total, answered from lessons (broken down by ``how``: same / close /
    examples), and answered by a live model. Returns None when the trace has
    no model steps.
    """
    total = 0
    from_lessons = 0
    how_counts: dict[str, int] = {}
    live_model = 0
    try:
        events = read_jsonl(trace)
    except (OSError, ValueError):
        return None
    for event in events:
        if not isinstance(event, dict) or event.get("event") != "model_return":
            continue
        total += 1
        learned = event.get("learned")
        if isinstance(learned, dict):
            from_lessons += 1
            how = learned.get("how", "unknown")
            how_counts[how] = how_counts.get(how, 0) + 1
        else:
            live_model += 1
    if total == 0:
        return None
    return {
        "total": total,
        "from_lessons": from_lessons,
        "live_model": live_model,
        "lesson_ratio": round(from_lessons / total, 4),
        "how": how_counts,
    }


def _run_model_benchmark(args: argparse.Namespace, cases: list) -> int:
    """Score a real model through the same harness as the baselines."""

    from .benchmark import score
    from .model import OpenAICompatibleProvider
    from .repair import ModelRepairSolver, RepairStrategy

    if not args.model or not args.base_url:  # type: ignore[attr-defined]
        print(
            "model solver requires --model and --base-url",
            file=sys.stderr,
        )
        return 2
    if args.attempts < 1:  # type: ignore[attr-defined]
        print("--attempts must be at least 1", file=sys.stderr)
        return 2
    repairable = [case for case in cases if case.is_repairable]
    if args.limit is not None:  # type: ignore[attr-defined]
        repairable = repairable[: max(args.limit, 0)]
    if not repairable:
        print("no repair cases selected", file=sys.stderr)
        return 2

    think = {"auto": None, "on": True, "off": False}[args.think]  # type: ignore[attr-defined]
    provider = OpenAICompatibleProvider(
        base_url=args.base_url,  # type: ignore[attr-defined]
        model=args.model,  # type: ignore[attr-defined]
        api_key=args.api_key or os.environ.get("KOSIKA_API_KEY"),  # type: ignore[attr-defined]
        think=think,
        protocol=args.protocol,  # type: ignore[attr-defined]
        # CPU inference on a 7B model takes minutes per case, and the first call
        # also pays the cost of loading the model. A short timeout reports a
        # spurious failure for a run that is merely slow.
        timeout=float(args.model_timeout),  # type: ignore[attr-defined]
    )
    solver = ModelRepairSolver(
        provider,
        strategy=RepairStrategy(args.strategy),  # type: ignore[attr-defined]
        max_attempts=args.attempts,  # type: ignore[attr-defined]
        model=args.model,  # type: ignore[attr-defined]
        max_output_tokens=args.max_tokens,  # type: ignore[attr-defined]
    )

    def progress(result) -> None:
        mark = "ok  " if result.solved else "FAIL"
        detail = "" if result.solved else f"  {', '.join(result.raised) or 'no patch'}"
        print(
            f"[{len(seen) + 1}/{len(repairable)}] {mark} {result.code or '-'}{detail}",
            file=sys.stderr,
            flush=True,
        )
        seen.append(result)

    seen: list = []
    report = score(
        repairable,
        solver,
        name=f"model:{args.model}:{args.strategy}",  # type: ignore[attr-defined]
        on_result=progress,
    )

    outcomes = solver.outcomes
    model_calls = sum(outcome.model_calls for outcome in outcomes)
    prompt_tokens = sum(outcome.usage_prompt_tokens for outcome in outcomes)
    completion_tokens = sum(outcome.usage_completion_tokens for outcome in outcomes)
    applied = sum(1 for outcome in outcomes if any(a.applied for a in outcome.attempts))
    payload = report.to_dict()
    payload["model_calls"] = model_calls
    payload["cases_with_an_applied_patch"] = applied
    payload["prompt_tokens"] = prompt_tokens
    payload["completion_tokens"] = completion_tokens

    if args.format == "json":  # type: ignore[attr-defined]
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    print(
        f"solver      : {payload['solver']}\n"
        f"score       : {report.score:.3f}  {report.solved}/{report.total}\n"
        f"model calls : {model_calls} (limit {args.attempts}/case)\n"  # type: ignore[attr-defined]
        f"produced a patch : {applied}/{report.total}\n"
        f"tokens      : prompt {prompt_tokens}, completion {completion_tokens}"
    )
    if args.per_code:  # type: ignore[attr-defined]
        for code, value in report.by_code().items():
            print(
                f"    {code:36} {value['solved']:>3}/{value['total']:<3} {value['rate']:.2f}"
            )
    if getattr(args, "show_responses", False):
        print("\n--- model responses ---")
        for outcome in outcomes[: args.limit or len(outcomes)]:  # type: ignore[attr-defined]
            print(f"\n{outcome.case_id}  [{outcome.code}]  solved={outcome.solved}")
            for attempt in outcome.attempts:
                print(
                    f"  attempt {attempt.index + 1}: applied={attempt.applied}"
                    f" error={attempt.error}"
                )
                if attempt.response:
                    for line in attempt.response.splitlines()[:12]:
                        print(f"    | {line}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level parser with every command registered.

    Separated from `main` so tooling and tests can inspect the registered
    commands without dispatching one.
    """

    parser = argparse.ArgumentParser(prog="kosika")
    subparsers = parser.add_subparsers(dest="command", required=True)

    project_parser = subparsers.add_parser(
        "project",
        help="Index a bounded Python project and its local imports without executing code.",
    )
    project_parser.add_argument("root", type=Path, help="Project directory to analyze.")
    project_parser.add_argument(
        "--format", choices=("json",), default="json", help="Project report format."
    )
    project_parser.add_argument(
        "--output", type=Path, help="Optional JSON report path."
    )

    development_parser = subparsers.add_parser(
        "development",
        help="Execute one kosika.development/v1 JSON request.",
    )
    development_parser.add_argument(
        "request",
        help="JSON request file, or '-' to read the request from standard input.",
    )

    subparsers.add_parser(
        "engines",
        help="Which engines can run Kosika programs, and whether each is here.",
    )
    context_parser = subparsers.add_parser(
        "context",
        help="What to read for a task, chosen from a folder without a model.",
    )
    context_parser.add_argument(
        "folder", nargs="?", type=Path, default=Path("."), help="The folder to read."
    )
    context_parser.add_argument(
        "--task", required=True, help="The task, in the words it was given."
    )
    context_parser.add_argument(
        "--budget", type=int, default=8000, help="Characters the plan may take."
    )
    context_parser.add_argument(
        "--files", type=int, default=8, help="Files the plan may name."
    )
    context_parser.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    edit_parser = subparsers.add_parser(
        "edit",
        help="Preview or apply one checked whole-line splice.",
    )
    edit_parser.add_argument("path", type=Path, help="The .kos file to edit.")
    edit_parser.add_argument(
        "--lines", default=None, help="One-indexed START:END line span, both included."
    )
    edit_parser.add_argument(
        "--body",
        metavar="NAME",
        default=None,
        help="Replace a named declaration's body.",
    )
    edit_parser.add_argument("--text", default=None, help="Replacement text.")
    edit_parser.add_argument(
        "--from",
        dest="text_file",
        type=Path,
        default=None,
        help="Read replacement text from this file instead.",
    )
    edit_parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Folder the file must stay inside; default is the nearest kosika.toml above it, or its own folder.",
    )
    edit_parser.add_argument(
        "--expected",
        type=Path,
        default=None,
        help="A file whose parsed program the result must equal.",
    )
    edit_parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the file after all checks pass; default is preview only.",
    )
    edit_parser.add_argument(
        "--journal",
        type=Path,
        default=None,
        help="Journal file for --apply or recover; default is .kosika/edit/journal.json beside the project.",
    )
    edit_parser.add_argument(
        "--json", action="store_true", help="Machine-readable preview."
    )
    gate_parser = subparsers.add_parser(
        "gate",
        help="Hold changed files to compile, import, lint and their own tests.",
    )
    gate_parser.add_argument(
        "paths", nargs="*", help="Changed paths; default is what git says changed."
    )
    gate_parser.add_argument("--root", type=Path, default=Path("."))
    gate_parser.add_argument(
        "--test",
        action="append",
        default=[],
        help="A test file to run as well. Repeatable.",
    )
    gate_parser.add_argument(
        "--full", action="store_true", help="Run the project's whole suite too."
    )
    gate_parser.add_argument(
        "--timeout", type=float, default=300.0, help="Seconds one check may take."
    )
    gate_parser.add_argument(
        "--json", action="store_true", help="Machine-readable report."
    )
    check_parser = subparsers.add_parser(
        "check",
        help="Check files without running them; several share one start.",
    )
    check_parser.add_argument(
        "source",
        type=Path,
        nargs="+",
        help="The .kos file to check; more than one is checked in one process.",
    )
    check_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format. JSON emits machine-readable diagnostics.",
    )

    explain_parser = subparsers.add_parser(
        "explain",
        help="Explain a diagnostic code with the programs the checker refuses.",
    )
    explain_parser.add_argument(
        "code",
        nargs="?",
        help="A diagnostic code such as check/choice. Omit it to list them.",
    )
    explain_parser.add_argument(
        "--list",
        action="store_true",
        help="List every code and how many refused programs reach it.",
    )
    explain_parser.add_argument(
        "--programs",
        type=int,
        default=1,
        metavar="N",
        help="How many of the code's programs to print in full. Default: 1.",
    )

    init_parser = subparsers.add_parser(
        "init",
        help="Write a kosika.toml for a folder so it can be built.",
    )
    init_parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=Path("."),
        help="Folder to start a project in. Default: this folder.",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Replace a kosika.toml that is already there.",
    )
    init_parser.add_argument(
        "--json", action="store_true", help="Print what was written as JSON."
    )

    build_parser = subparsers.add_parser(
        "build",
        help="Build a project's targets from its kosika.toml.",
    )
    build_parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=Path("."),
        help="Project folder holding kosika.toml.",
    )
    build_parser.add_argument(
        "--out",
        type=Path,
        help="Where the artifact is written. Default: <folder>/build.",
    )
    build_parser.add_argument(
        "--key",
        type=Path,
        help="Signing key. Default: <folder>/.kosika/pack-key.json.",
    )
    build_parser.add_argument(
        "--json", action="store_true", help="Print the manifest as JSON."
    )

    benchmark_parser = subparsers.add_parser(
        "benchmark",
        help="Score a solver against the repair corpus.",
    )
    benchmark_parser.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    benchmark_parser.add_argument(
        "--validate",
        action="store_true",
        help="Check that the harness discriminates, then exit non-zero if it does not.",
    )
    benchmark_parser.add_argument(
        "--per-code",
        action="store_true",
        help="Include a per-diagnostic-code accuracy breakdown.",
    )
    benchmark_parser.add_argument(
        "--solver",
        choices=("identity", "oracle", "model"),
        default="identity",
        help="Which solver to score. Defaults to the identity floor.",
    )
    benchmark_parser.add_argument(
        "--model",
        help="Model name for the model solver, and the server's model id.",
    )
    benchmark_parser.add_argument(
        "--base-url",
        help="OpenAI-compatible base URL for the model solver.",
    )
    benchmark_parser.add_argument(
        "--protocol",
        choices=("openai", "ollama"),
        default="openai",
        help=(
            "Model wire format. 'ollama' targets Ollama's native /api/chat, "
            "which honours --think."
        ),
    )
    benchmark_parser.add_argument(
        "--api-key",
        help="API key for the model solver. Falls back to KOSIKA_API_KEY.",
    )
    benchmark_parser.add_argument(
        "--strategy",
        choices=("contextual", "full"),
        default="contextual",
        help="What the model solver is shown.",
    )
    benchmark_parser.add_argument(
        "--attempts",
        type=int,
        default=2,
        help="Repair attempts per case for the model solver.",
    )
    benchmark_parser.add_argument(
        "--limit",
        type=int,
        help="Score only the first N repair cases.",
    )
    benchmark_parser.add_argument(
        "--show-responses",
        action="store_true",
        help="Print the model response for each case, for debugging a low score.",
    )
    benchmark_parser.add_argument(
        "--model-timeout",
        type=float,
        default=600.0,
        help="Per-call model timeout in seconds. CPU inference is slow.",
    )
    benchmark_parser.add_argument(
        "--max-tokens",
        type=int,
        default=2048,
        help="Output token budget per model call. Too small truncates the answer.",
    )
    benchmark_parser.add_argument(
        "--think",
        choices=("auto", "on", "off"),
        default="auto",
        help=(
            "Reasoning mode for reasoning models. 'off' is usually required "
            "when the answer must be a machine-readable patch."
        ),
    )

    corpus_parser = subparsers.add_parser(
        "corpus",
        help="Build a repair corpus from the repository's Kosika examples.",
    )
    corpus_parser.add_argument(
        "--output", type=Path, help="Write the corpus as JSONL to this path."
    )
    corpus_parser.add_argument(
        "--summary",
        action="store_true",
        help="Print coverage and integrity summary instead of the corpus.",
    )
    corpus_parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero when any case contradicts its mutation's intent.",
    )
    corpus_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Summary output format. Ignored when writing JSONL.",
    )

    coverage_parser = subparsers.add_parser(
        "diagnostics-coverage",
        help="Report whether every error raise site is claimed by a diagnostic code.",
    )
    coverage_parser.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    coverage_parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero when any raise site is unclassified or any code is dead.",
    )

    editor_parser = subparsers.add_parser(
        "editor",
        help="Return bounded JSON editor features for one Kosika source file.",
    )
    editor_parser.add_argument("source", type=Path)
    editor_parser.add_argument(
        "--stdin",
        action="store_true",
        help="Read unsaved source text from stdin instead of the file.",
    )
    editor_parser.add_argument("--format", choices=("json",), default="json")

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Extract bounded, read-only structural facts from supported source files.",
    )
    analyze_parser.add_argument(
        "source",
        type=Path,
        help="Python, JavaScript, TypeScript, or Rust source file to analyze.",
    )
    analyze_parser.add_argument(
        "--format", choices=("json", "text"), default="text", help="Output format."
    )

    sourcemap_parser = subparsers.add_parser(
        "sourcemap",
        help=(
            "Map Python, JavaScript, TypeScript, and Rust declarations in a "
            "directory into one readable, deterministic map."
        ),
    )
    sourcemap_parser.add_argument("root", type=Path, help="Directory to map.")
    sourcemap_parser.add_argument(
        "--format",
        choices=("text", "json", "mermaid"),
        default="text",
        help="Source map format.",
    )
    sourcemap_parser.add_argument(
        "--output", type=Path, help="Optional JSON report path."
    )

    mindmap_parser = subparsers.add_parser(
        "mindmap",
        help="Explain checked code as deterministic JSON, Mermaid, or text.",
    )
    mindmap_parser.add_argument("source", type=Path)
    mindmap_parser.add_argument(
        "--extension-manifest",
        action="append",
        type=Path,
        default=[],
        help="Extension manifest to include; may be repeated.",
    )
    mindmap_parser.add_argument(
        "--format",
        choices=("json", "mermaid", "text"),
        default="json",
        help="Mindmap representation to print.",
    )
    mindmap_parser.add_argument(
        "--output",
        type=Path,
        help="Write the representation to a file instead of stdout.",
    )

    spec_eval_parser = subparsers.add_parser(
        "spec-eval",
        help="Measure whether a model can write Kosika programs from specs.",
    )
    spec_eval_parser.add_argument(
        "--tasks", type=Path, default=Path("benchmarks/spec/tasks.json")
    )
    spec_eval_parser.add_argument(
        "--solver", choices=("reference", "model", "command"), default="reference"
    )
    spec_eval_parser.add_argument(
        "--solver-command",
        nargs=argparse.REMAINDER,
        help=(
            "For --solver command: the program and arguments to run. It reads "
            "the prompt on standard input and prints its reply. Must be last."
        ),
    )
    spec_eval_parser.add_argument(
        "--reference-dir", type=Path, default=Path("benchmarks/spec/reference")
    )
    spec_eval_parser.add_argument(
        "--guide",
        type=Path,
        default=Path("AGENT_GUIDE.md"),
        help="Language guide shown to the model.",
    )
    spec_eval_parser.add_argument(
        "--base-url", help="Model endpoint for --solver model."
    )
    spec_eval_parser.add_argument("--model", help="Model name for --solver model.")
    spec_eval_parser.add_argument(
        "--protocol", choices=MODEL_PROTOCOLS, default="openai"
    )
    spec_eval_parser.add_argument("--timeout", type=float, default=600.0)
    spec_eval_parser.add_argument("--max-tokens", type=int, default=1200)
    spec_eval_parser.add_argument("--attempts", type=int, default=2)
    spec_eval_parser.add_argument("--limit", type=int)
    spec_eval_parser.add_argument(
        "--task", action="append", default=[], help="Run only this task id."
    )
    spec_eval_parser.add_argument("--format", choices=("json", "text"), default="text")
    spec_eval_parser.add_argument("--output", type=Path)

    compare_parser = subparsers.add_parser(
        "compare-python",
        help="Compare Kosika with Python on the tasks in benchmarks/compare.",
    )
    compare_parser.add_argument(
        "--tasks", type=Path, default=Path("benchmarks/compare")
    )
    compare_parser.add_argument("--format", choices=("json", "text"), default="text")

    swarm_parser = subparsers.add_parser(
        "swarm",
        help="Show a swarm's plan hash, or run it under one approval.",
    )
    swarm_parser.add_argument("source", type=Path)
    swarm_parser.add_argument(
        "--swarm", required=True, help="Name of the declared swarm to run."
    )
    swarm_parser.add_argument(
        "--plan",
        action="store_true",
        help="Print the plan hash for review and exit without running anything.",
    )
    swarm_parser.add_argument(
        "--approved-by",
        help="Who approved this run. Required to run, and must not be blank.",
    )
    swarm_parser.add_argument(
        "--plan-hash",
        help="The plan hash from --plan that the approver reviewed.",
    )
    swarm_parser.add_argument(
        "--approval-ledger",
        type=Path,
        help="Persistent one-use approval ledger. Required to run.",
    )
    swarm_parser.add_argument("--reason", default="", help="Why the run was approved.")
    swarm_parser.add_argument("--mcp-source", help="MCP source name to bind.")
    swarm_parser.add_argument(
        "--mcp-server", type=Path, help="Local MCP server the swarm's tools bind to."
    )
    swarm_parser.add_argument(
        "--mcp-manifest", type=Path, help="MCP manifest, required with --mcp-server."
    )
    swarm_parser.add_argument(
        "--input", type=Path, help="JSON inputs for the swarm's workflow."
    )
    swarm_parser.add_argument(
        "--model-fixture",
        type=Path,
        help="JSON map of model names to ordered deterministic output records.",
    )
    swarm_parser.add_argument(
        "--tool-fixture",
        type=Path,
        help="JSON map of tool names to an output record or list of records.",
    )
    swarm_parser.add_argument(
        "--model", help="Live model that answers for every declared model."
    )
    swarm_parser.add_argument("--model-url", help="OpenAI-compatible model URL.")
    swarm_parser.add_argument(
        "--model-protocol", choices=MODEL_PROTOCOLS, default="openai"
    )
    swarm_parser.add_argument(
        "--models", type=Path, help="JSON file giving each declared model its own."
    )
    swarm_parser.add_argument("--model-timeout", type=float, default=300.0)
    swarm_parser.add_argument("--format", choices=("json", "text"), default="text")
    swarm_parser.add_argument("--output", type=Path)

    develop_parser = subparsers.add_parser(
        "develop",
        help="Put a swarm of agents on the work this tree names, each in its own tree.",
    )
    develop_parser.add_argument("--root", type=Path, default=Path("."))
    develop_parser.add_argument(
        "--agents", type=int, default=2, help="How many agents work at once."
    )
    develop_parser.add_argument(
        "--tasks",
        type=int,
        help="Stop after this many attempts, however many agents run.",
    )
    develop_parser.add_argument(
        "--for-minutes",
        type=float,
        help="Keep working for this long, then stop (agents finish the task they are on).",
    )
    develop_parser.add_argument(
        "--plan",
        action="store_true",
        help="Show the board and the next task of each kind; ask nothing, change nothing.",
    )
    develop_parser.add_argument(
        "--board",
        type=Path,
        help="Where the board is kept. Default: .cache/develop/board.json",
    )
    develop_parser.add_argument(
        "--auto-land",
        action="store_true",
        dest="auto_land",
        help=(
            "Land every kept change at once, gate-checked, so a run needs nobody "
            "watching. Its commits are one patch each."
        ),
    )
    develop_parser.add_argument(
        "--land",
        metavar="TASK",
        help="Put one kept patch into the tree, gate it, and commit it.",
    )
    develop_parser.add_argument(
        "--model",
        default="kosika-virtual",
        help="The model that proposes each patch. Default: Kosika's own virtual model.",
    )
    develop_parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8791/v1",
        help="The virtual model router. Start it with `kosika virtual-model serve`.",
    )
    develop_parser.add_argument(
        "--protocol", choices=("openai", "ollama"), default="openai"
    )
    develop_parser.add_argument(
        "--kind",
        action="append",
        dest="kinds",
        help=(
            "Only attempt this kind of work, for example unimplemented. "
            "Repeatable; default is every kind."
        ),
    )
    develop_parser.add_argument(
        "--gate",
        action="append",
        dest="gates",
        default=[],
        help="A command every kept change must also pass. Repeatable.",
    )
    develop_parser.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )

    do_parser = subparsers.add_parser(
        "do",
        help="Do something on this desktop the way it was shown once.",
    )
    do_parser.add_argument(
        "request", nargs="?", default="", help="What to do, in your own words."
    )
    do_parser.add_argument("--agent", default="Kosika", help="Whose pointer acts.")
    do_parser.add_argument(
        "--folder", type=Path, help="Where it may write files and run programs."
    )
    do_parser.add_argument(
        "--learned", action="store_true", help="Show what it has been taught here."
    )
    do_parser.add_argument(
        "--forget",
        action="store_true",
        help="Forget what it was taught for this request.",
    )
    do_parser.add_argument(
        "--steps",
        action="store_true",
        help="Do not act: print the steps it would take.",
    )

    teach_parser = subparsers.add_parser(
        "teach",
        help="Show Kosika once: run these steps, and keep them only if they work.",
    )
    teach_parser.add_argument("request", help="The words to remember this by.")
    teach_parser.add_argument(
        "--step",
        action="append",
        default=[],
        dest="steps",
        help='One step, e.g. --step "open notepad" --step "type-into notepad hello".',
    )
    teach_parser.add_argument("--agent", default="Kosika", help="Whose pointer acts.")
    teach_parser.add_argument(
        "--folder", type=Path, help="Where it may write files and run programs."
    )

    skills_parser = subparsers.add_parser(
        "skills",
        help="List local skills or select relevant skills for a task.",
    )
    skills_parser.add_argument(
        "--skill-dir",
        action="append",
        type=Path,
        default=[],
        help="Directory containing skill.json manifests; may be repeated.",
    )
    skills_parser.add_argument(
        "--task", help="Task used for automatic skill selection."
    )
    skills_parser.add_argument(
        "--skill",
        action="append",
        default=[],
        help="Skill id to require; may be repeated.",
    )
    skills_parser.add_argument(
        "--policy",
        choices=("automatic", "explicit", "hybrid", "disabled"),
        default="hybrid",
    )
    skills_parser.add_argument("--max-skills", type=int, default=6)
    skills_parser.add_argument("--format", choices=("text", "json"), default="text")

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("source", type=Path)
    run_parser.add_argument(
        "--require-qualified",
        action="store_true",
        help=(
            "Ask nothing of a model that has no recorded evaluation showing no "
            "wrong answer. Refuses the run instead, naming what is missing."
        ),
    )
    run_parser.add_argument(
        "--qualifications",
        type=Path,
        default=Path(".kosika/virtual-models.json"),
        help="Where recorded evaluations are kept.",
    )
    run_parser.add_argument("--workflow", default="main")
    run_parser.add_argument(
        "--env",
        help=(
            "An environment in the kosika.env beside the program: the models, "
            "MCP servers, grants, budgets and the folder it keeps things in. "
            "Given, they are taken from it and from nowhere else."
        ),
    )
    run_parser.add_argument("--trace", type=Path, default=Path("run_trace.jsonl"))
    run_parser.add_argument(
        "--result-json",
        type=Path,
        help="Atomically write a versioned JSON envelope containing inputs and the typed Kosika result.",
    )
    run_parser.add_argument("--journal", type=Path)
    run_parser.add_argument(
        "--binding-id",
        help="Stable host configuration identity required with --journal",
    )
    run_parser.add_argument("--approval-record", type=Path)
    run_parser.add_argument(
        "--allow-folder",
        type=Path,
        help=(
            "Grant the program's system files tools this folder, and run its "
            "shell tools inside it. Every call still needs approval."
        ),
    )
    run_parser.add_argument(
        "--embed-model",
        metavar="NAME",
        help=(
            "An embedding model, such as nomic-embed-text, for file tools that "
            "search by meaning (operation find). Asked at the same address as "
            "--model-url. Without it those tools cannot be reached."
        ),
    )
    run_parser.add_argument(
        "--embed-url",
        metavar="URL",
        help=(
            "Where the embedding model is asked, when not at --model-url or the "
            "local Ollama."
        ),
    )
    run_parser.add_argument(
        "--allow-shell",
        action="store_true",
        help="Also grant the program's system shell tools. Needs --allow-folder.",
    )
    run_parser.add_argument(
        "--approve",
        action="store_true",
        help=(
            "Ask on the terminal before each action that needs approval, "
            "showing the exact tool and arguments."
        ),
    )
    run_parser.add_argument(
        "--approved-by",
        help="Name recorded with approvals given through --approve.",
    )
    run_parser.add_argument("--max-requests", type=int, default=64)
    run_parser.add_argument("--max-tokens", type=int)
    run_parser.add_argument("--max-output-tokens", type=int, default=1024)
    run_parser.add_argument("--telemetry", type=Path)
    run_parser.add_argument("--max-function-calls", type=int, default=10000)
    run_parser.add_argument("--max-workflow-steps", type=int, default=10000)
    run_parser.add_argument("--max-model-calls", type=int, default=64)
    run_parser.add_argument("--max-tool-calls", type=int, default=256)
    run_parser.add_argument("--deadline-seconds", type=float)
    run_parser.add_argument(
        "--mcp-server",
        type=Path,
        help="Python MCP stdio server to launch for source declarations using local_stdio.",
    )
    run_parser.add_argument(
        "--mcp-manifest",
        type=Path,
        help="Pinned JSON manifest required for live MCP execution.",
    )
    run_parser.add_argument("--mcp-source", default="local_stdio")
    run_parser.add_argument(
        "--component-manifest",
        type=Path,
        help="Pinned kosika.component/v1 contract for one declared tool.",
    )
    run_parser.add_argument(
        "--component-runtime",
        help="Optional host-authorized interpreter prepended to the pinned artifact.",
    )
    run_parser.add_argument(
        "--allow-component-effect",
        action="append",
        default=[],
        help="Grant one namespaced effect required by the component contract.",
    )
    run_parser.add_argument(
        "--allow-component-capability",
        action="append",
        default=[],
        help="Grant one namespaced capability required by the component contract.",
    )
    run_parser.add_argument(
        "--input",
        type=Path,
        help="JSON object mapping workflow parameter names to records.",
    )
    run_parser.add_argument(
        "--input-result",
        type=Path,
        help="Verified JSON result from `kosika run --result-json`; the target workflow must have one input record.",
    )
    run_parser.add_argument(
        "--event-trace",
        type=Path,
        help="Optional normalized event JSONL for SSE replay and timeline views.",
    )
    run_parser.add_argument(
        "--model-fixture",
        type=Path,
        help="Offline JSON model outputs grouped by declared model name.",
    )
    run_parser.add_argument(
        "--model-binding", help="Declared Kosika model granted access to this provider."
    )
    run_parser.add_argument(
        "--artifact-model",
        nargs=4,
        metavar=("DECLARED_MODEL", "ARTIFACT_NAME", "SNAPSHOT_SHA256", "POLICY_SHA256"),
        help="Grant one typed workflow sampler a pinned local artifact; no chat, agent or network fallback.",
    )
    run_parser.add_argument(
        "--capability",
        help=(
            "Let a registered virtual model answer: the fastest card that "
            "serves this capability, instead of naming --model here."
        ),
    )
    run_parser.add_argument(
        "--vmos-root",
        type=Path,
        default=Path(".kosika/vmos"),
        help="Where registered virtual-model cards are kept.",
    )
    run_parser.add_argument(
        "--model",
        help=(
            "Provider model identifier. Without --model-binding it answers for "
            "every model the program declares."
        ),
    )
    run_parser.add_argument(
        "--model-url",
        help=(
            "Model endpoint. Without --model-binding it defaults to "
            "KOSIKA_MODEL_URL, then a local Ollama server."
        ),
    )
    run_parser.add_argument(
        "--model-protocol",
        choices=MODEL_PROTOCOLS,
        default="openai",
        help="Wire format of the model endpoint.",
    )
    run_parser.add_argument(
        "--model-context",
        type=int,
        metavar="TOKENS",
        help=(
            "The context window to ask Ollama for, in tokens, instead of the "
            "smallest tier that fits. A prompt that needs more than this is "
            "refused rather than cut short. Needs --model-protocol ollama."
        ),
    )
    run_parser.add_argument(
        "--allow-site",
        action="append",
        default=[],
        metavar="SITE",
        help=(
            "A site the program's web tool may read, such as en.wikipedia.org. "
            "May be repeated. Without it, the web cannot be reached."
        ),
    )
    run_parser.add_argument(
        "--notify",
        metavar="URL",
        help=(
            "The one address a notify tool sends notes to, such as "
            "https://ntfy.sh/your-private-topic. Without it, nothing is sent."
        ),
    )
    run_parser.add_argument(
        "--linux",
        metavar="NAME",
        help=(
            "The one Linux distribution under WSL, such as Ubuntu, that a linux "
            "tool may look at. Without it, a linux tool reaches nothing."
        ),
    )
    run_parser.add_argument(
        "--computer",
        action="store_true",
        help="Let a computer tool look at how this computer is doing.",
    )
    run_parser.add_argument(
        "--services",
        metavar="FILE",
        help=(
            "The one services file a services tool reads and pauses services "
            "in. Without it, a services tool reaches nothing."
        ),
    )
    run_parser.add_argument(
        "--database",
        type=Path,
        metavar="FILE",
        help=(
            "The one database file a db tool may reach. A query only reads it; "
            "a run changes it, and needs your yes for each call. Without it, a "
            "db tool reaches nothing."
        ),
    )
    run_parser.add_argument(
        "--model-timeout",
        type=float,
        default=60.0,
        help="Seconds to wait for one model answer (default 60).",
    )
    run_parser.add_argument(
        "--memory",
        type=Path,
        help=(
            "Folder that holds this program's memories, one JSON file each. "
            "Without it, a program that declares a memory is refused."
        ),
    )
    run_parser.add_argument(
        "--models",
        type=Path,
        help=(
            "JSON file granting a different real model to each declared "
            'model: {"cheap": {"model": "NAME", "url": "URL"}, '
            '"careful": {"command": ["program", "arg"]}}.'
        ),
    )
    run_parser.add_argument(
        "--model-command",
        nargs=argparse.REMAINDER,
        help=(
            "Use a command-line model for every declared model: the program "
            "and its arguments. It reads the request on standard input and "
            "prints its reply. Must be the last option."
        ),
    )

    new_parser = subparsers.add_parser(
        "new", help="Create a starter Kosika project in a new folder."
    )
    new_parser.add_argument("directory", type=Path)
    new_parser.add_argument(
        "--kind",
        default="hello",
        help=(
            "What to start from: hello (default), researcher (a model extracts "
            "claims, code checks every quote), support (an agent with memory), "
            "expense (a model reads, code decides), or notes (a model extracts, "
            "code organises)."
        ),
    )

    agent_parser = subparsers.add_parser(
        "agent",
        help="Run a declared Kosika agent against a live or fixture provider.",
    )
    agent_parser.add_argument("source", type=Path)
    agent_parser.add_argument("--agent", required=True)
    agent_parser.add_argument(
        "--task",
        help="Natural-language task label; optional when --input is provided.",
    )
    agent_parser.add_argument(
        "--input",
        type=Path,
        help="JSON object matching the selected model's input record.",
    )
    agent_parser.add_argument(
        "--model-url",
        default=os.environ.get("KOSIKA_MODEL_URL", "http://localhost:11434/v1"),
        help="OpenAI-compatible model URL, or KOSIKA_MODEL_URL.",
    )
    agent_parser.add_argument(
        "--model",
        default=os.environ.get("KOSIKA_MODEL"),
        help="Local model name, or KOSIKA_MODEL.",
    )
    agent_parser.add_argument(
        "--model-fixture",
        type=Path,
        help="Offline JSON agent responses grouped by model identifier.",
    )
    agent_parser.add_argument(
        "--models",
        type=Path,
        help=(
            "JSON file giving each declared model its own route, such as the "
            "command that runs a Langflow flow; the agent's model must be "
            "named there, and an agent with a command route cannot call tools."
        ),
    )
    agent_parser.add_argument(
        "--tool-fixture",
        type=Path,
        help="Offline JSON tool results grouped by tool name or operation.",
    )
    agent_parser.add_argument(
        "--system-prompt",
        default=None,
        help="Optional system prompt for the model.",
    )
    agent_parser.add_argument(
        "--skill-dir",
        action="append",
        type=Path,
        default=[],
        help="Directory containing skill.json manifests; may be repeated.",
    )
    agent_parser.add_argument(
        "--skill",
        action="append",
        default=[],
        help="Skill id to require; may be repeated.",
    )
    agent_parser.add_argument(
        "--skill-policy",
        choices=("automatic", "explicit", "hybrid", "disabled"),
        default="hybrid",
        help="Skill selection policy.",
    )
    agent_parser.add_argument(
        "--max-skills",
        type=int,
        default=6,
        help="Maximum selected skills including dependencies.",
    )
    agent_parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        help="Maximum model responses; defaults to the declared agent limit.",
    )
    agent_parser.add_argument(
        "--deadline-seconds",
        type=float,
        default=None,
        help="Maximum cooperative runtime; defaults to the declared agent limit.",
    )
    agent_parser.add_argument(
        "--trace",
        type=Path,
        help="Write a completed direct-agent JSONL trace.",
    )
    agent_parser.add_argument(
        "--journal",
        type=Path,
        help="SQLite journal for durable direct-agent execution.",
    )
    agent_parser.add_argument(
        "--binding-id",
        help="Host identity for the model, tools, and policy binding.",
    )
    agent_parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume a matching durable agent journal.",
    )
    agent_parser.add_argument(
        "--mcp-server",
        type=Path,
        help="Python MCP stdio server for live declared tools.",
    )
    agent_parser.add_argument(
        "--mcp-manifest",
        type=Path,
        help="Pinned manifest required when --mcp-server is used.",
    )
    agent_parser.add_argument("--mcp-source", default="local_stdio")
    agent_parser.add_argument(
        "--virtual-model",
        type=Path,
        metavar="PROFILE",
        help=(
            "Answer through a virtual-model profile: the model is given the "
            "profile's own sources and verified examples, and its tools are "
            "unchanged."
        ),
    )
    agent_parser.add_argument(
        "--approval-plan-hash",
        help="Plan hash approved for execute-capability tools.",
    )
    agent_parser.add_argument(
        "--approval-action-hash",
        help="Hash of the exact execute tool and arguments printed on approval refusal.",
    )
    agent_parser.add_argument(
        "--approval-ledger",
        type=Path,
        help="Persistent SQLite ledger required before an execute tool can run.",
    )
    agent_parser.add_argument(
        "--approved-by",
        default="cli-user",
        help="Approval actor recorded with --approval-plan-hash.",
    )

    capability_parser = subparsers.add_parser(
        "capabilities",
        help="List what a program can reach, or what a brain can do.",
    )
    capability_parser.add_argument(
        "source", nargs="?", type=Path, help="The program whose tools to list."
    )
    capability_parser.add_argument(
        "--brain",
        action="store_true",
        help="List the default brain's skills instead of a program's tools.",
    )
    capability_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format. JSON emits the same rows as objects.",
    )

    data_parser = subparsers.add_parser(
        "data",
        help="Check a data file: a schema line, then one JSON object a line.",
    )
    data_commands = data_parser.add_subparsers(dest="data_command", required=True)
    data_check = data_commands.add_parser(
        "check", help="Validate every row of a data file against its schema line."
    )
    data_check.add_argument("file", type=Path)
    data_check.add_argument(
        "--program",
        type=Path,
        help=(
            "The program whose declared record the schema line must agree "
            "with, and whose rows it must fit."
        ),
    )
    data_check.add_argument(
        "--record",
        help="The record the rows are, when --program is given.",
    )
    data_check.add_argument("--json", action="store_true")

    db_parser = subparsers.add_parser(
        "db",
        help=(
            "Read a database file, and write the tables a program declares in "
            "its stores."
        ),
    )
    db_commands = db_parser.add_subparsers(dest="db_command", required=True)
    db_init = db_commands.add_parser(
        "init", help="Write the tables a program declares into a database file."
    )
    db_init.add_argument("file", type=Path)
    db_init.add_argument(
        "--from",
        dest="from_program",
        type=Path,
        required=True,
        help=(
            "The program whose `store` declares the tables. A table that is "
            "already there is only read: nothing it holds is ever changed."
        ),
    )
    db_init.add_argument("--json", action="store_true")
    db_inspect = db_commands.add_parser(
        "inspect", help="Say what is in a database file."
    )
    db_inspect.add_argument("file", type=Path)
    db_inspect.add_argument(
        "--from",
        dest="from_program",
        type=Path,
        help="A program whose `store` is compared with the file.",
    )
    db_inspect.add_argument("--json", action="store_true")

    replay_parser = subparsers.add_parser("replay")
    replay_parser.add_argument("trace", type=Path)
    for app_name, app_help in (
        (
            "studio",
            "Open Kosika Studio in its own window: watch agents work, live.",
        ),
        ("app", "The same as studio, opened as a tab in the browser."),
    ):
        app_parser = subparsers.add_parser(app_name, help=app_help)
        app_parser.add_argument("folder", type=Path, nargs="?", default=Path("."))
        app_parser.add_argument(
            "--model", help="Model that answers for every declared model in a run."
        )
        app_parser.add_argument("--model-url", help="OpenAI-compatible model URL.")
        app_parser.add_argument(
            "--model-protocol", choices=MODEL_PROTOCOLS, default="openai"
        )
        app_parser.add_argument("--model-timeout", type=float, default=300.0)
        app_parser.add_argument(
            "--models",
            type=Path,
            help="JSON catalog mapping declared model names to providers or failover chains.",
        )
        app_parser.add_argument(
            "--virtual-model",
            type=Path,
            help=(
                "Wrap the Studio model in this Kosika virtual-model profile, "
                "grounding answers in its configured sources. Requires --model."
            ),
        )
        app_parser.add_argument(
            "--model-os",
            type=Path,
            metavar="FOLDER",
            help=(
                "Keep every answer a run is given in this folder, and answer "
                "an identical question without asking a model again."
            ),
        )
        app_parser.add_argument(
            "--allow-folder",
            type=Path,
            help="Folder that read-only file tools may look inside during a run.",
        )
        app_parser.add_argument(
            "--allow-site",
            action="append",
            default=[],
            metavar="SITE",
            help=(
                "A site the program's web tool may read, such as en.wikipedia.org. "
                "May be repeated. Without it, the web cannot be reached."
            ),
        )
        app_parser.add_argument(
            "--embed-model",
            metavar="NAME",
            help=(
                "An embedding model, such as nomic-embed-text, for file tools that "
                "search by meaning (operation find). Asked at the same address as "
                "--model-url. Without it those tools cannot be reached."
            ),
        )
        app_parser.add_argument(
            "--allow-shell",
            action="store_true",
            help=(
                "Let agents start the programs their shell tools name, inside "
                "--allow-folder. Every start still waits for your Allow once."
            ),
        )
        app_parser.add_argument(
            "--in-session",
            action="store_true",
            help=(
                "Give each agent its own copy of --allow-folder and run its "
                "programs behind a wall (bubblewrap; on Windows inside WSL), "
                "with no network. What it does there needs no yes step by "
                "step; you approve the changes when they are brought back."
            ),
        )
        app_parser.add_argument(
            "--session-system",
            metavar="NAME",
            help=(
                "On Windows, the WSL system sessions run in, such as "
                "kali-linux. It must have bubblewrap. Without this, the "
                "system WSL uses by default."
            ),
        )
        app_parser.add_argument(
            "--mcp",
            action="append",
            default=[],
            metavar="NAME=COMMAND",
            help=(
                "An MCP server that programs may use tools from, by the name "
                'they give it, such as notes="python notes_server.py". May be '
                "repeated. The command is started by Kosika, not by a shell."
            ),
        )
        app_parser.add_argument("--port", type=int, default=0)
        app_parser.add_argument(
            "--no-browser",
            action="store_true",
            help="Print the address; do not open it.",
        )
        app_parser.add_argument(
            "--until-closed",
            action="store_true",
            help="Open Studio in a window of its own and stop when it is closed.",
        )
        app_parser.add_argument(
            "--virtual-router",
            action="store_true",
            help=(
                "Run agents through Kosika's virtual model router, started with "
                "the window, when no --model was named. This is what the app and "
                "`kosika start` do."
            ),
        )
        app_parser.add_argument(
            "--look-after",
            type=float,
            default=0.0,
            metavar="SECONDS",
            help=(
                "For checking a window on a machine nobody is sitting at: look "
                "at the page after this many seconds, say what it drew, and "
                "close. With 0 the window stays until it is closed."
            ),
        )
    chat_parser = subparsers.add_parser(
        "chat", help="Talk to a Kosika program, one message at a time."
    )
    chat_parser.add_argument("source", type=Path)
    chat_parser.add_argument("--workflow", default="main")
    chat_parser.add_argument(
        "--model", help="Model that answers for every declared model."
    )
    chat_parser.add_argument("--model-url", help="OpenAI-compatible model URL.")
    chat_parser.add_argument(
        "--model-protocol", choices=MODEL_PROTOCOLS, default="openai"
    )
    chat_parser.add_argument(
        "--models", type=Path, help="JSON file giving each declared model its own."
    )
    chat_parser.add_argument(
        "--model-fixture", type=Path, help="Saved answers instead of a live model."
    )
    chat_parser.add_argument(
        "--memory", type=Path, help="Folder that holds the program's memories."
    )
    chat_parser.add_argument(
        "--trace",
        type=Path,
        help="Write each turn's trace here, replacing the last, for `kosika story`.",
    )
    chat_parser.add_argument(
        "--model-timeout",
        type=float,
        default=300.0,
        help="Seconds to wait for one model answer (default 300).",
    )
    chat_parser.add_argument(
        "--allow-folder",
        type=Path,
        help="Folder the program's file tools may work inside.",
    )
    chat_parser.add_argument(
        "--embed-model",
        metavar="NAME",
        help=(
            "An embedding model, such as nomic-embed-text, for file tools that "
            "search by meaning (operation find). Asked at the same address as "
            "--model-url. Without it those tools cannot be reached."
        ),
    )
    chat_parser.add_argument(
        "--allow-site",
        action="append",
        default=[],
        metavar="SITE",
        help=(
            "A site the program's web tool may read, such as en.wikipedia.org. "
            "May be repeated. Without it, the web cannot be reached."
        ),
    )
    chat_parser.add_argument(
        "--approve",
        action="store_true",
        help=(
            "Ask you before each action that changes something, and run it "
            "only on yes. Without this, such actions always fail."
        ),
    )
    coder_parser = subparsers.add_parser(
        "coder",
        help="A coding assistant in one folder: one line is one task.",
    )
    coder_parser.add_argument(
        "folder", nargs="?", type=Path, default=Path("."), help="The folder to work in."
    )
    coder_parser.add_argument(
        "-p", "--task", help="Do one task, print the answer, and exit."
    )
    coder_parser.add_argument(
        "--model", help="The model that answers, such as qwen2.5-coder:7b."
    )
    coder_parser.add_argument("--model-url", help="OpenAI-compatible model URL.")
    coder_parser.add_argument(
        "--model-timeout",
        type=float,
        default=600.0,
        help=(
            "Seconds to wait for one answer. Local models on a CPU take "
            "minutes, not seconds (default 600)."
        ),
    )
    coder_parser.add_argument(
        "--model-fixture",
        type=Path,
        help="Saved answers instead of a live model, for a test or a replay.",
    )
    coder_parser.add_argument(
        "--read-only",
        action="store_true",
        help="Look and explain; never write a file or start a program.",
    )
    coder_parser.add_argument(
        "--yes",
        action="store_true",
        help=(
            "Approve every action without asking. Only where nothing is "
            "watching the terminal."
        ),
    )
    coder_parser.add_argument(
        "--no-log", action="store_true", help="Keep no session log."
    )
    coder_parser.add_argument(
        "--serve",
        nargs="?",
        const=0,
        type=int,
        default=None,
        metavar="PORT",
        help=(
            "Open the coder as a page instead of the terminal: a box to ask in, "
            "the work shown as it happens, and every change allowed there."
        ),
    )
    story_parser = subparsers.add_parser(
        "story", help="Tell what happened in a run, in plain words, from its trace."
    )
    story_parser.add_argument("trace", type=Path)
    story_parser.add_argument("--json", action="store_true")
    pack_parser = subparsers.add_parser(
        "pack", help="Carry a program to another device and prove it is the same."
    )
    pack_commands = pack_parser.add_subparsers(dest="pack_command", required=True)
    pack_make = pack_commands.add_parser(
        "make", help="Write a program and its hash into one pack file."
    )
    pack_make.add_argument("source", type=Path)
    pack_make.add_argument("--out", type=Path, required=True)
    pack_check = pack_commands.add_parser(
        "check", help="Verify a pack and show what it would ask this device for."
    )
    pack_check.add_argument("pack", type=Path)
    pack_check.add_argument(
        "--test", action="store_true", help="Also run the tests inside the pack."
    )
    pack_check.add_argument(
        "--require-signature",
        action="store_true",
        help="Refuse a pack that is unsigned, or whose signature does not verify.",
    )
    pack_check.add_argument("--json", action="store_true")
    pack_sign = pack_commands.add_parser(
        "sign", help="Sign a pack with this device's key, showing who made it."
    )
    pack_sign.add_argument("pack", type=Path)
    pack_sign.add_argument(
        "--key",
        type=Path,
        default=None,
        help="The key file to sign with; .kosika/pack-key.json by default.",
    )
    pack_unpack = pack_commands.add_parser(
        "unpack", help="Verify a pack, then write its files into an empty folder."
    )
    pack_unpack.add_argument("pack", type=Path)
    pack_unpack.add_argument("directory", type=Path)
    test_parser = subparsers.add_parser(
        "test", help="Run the tests written in a Kosika program; several share one start."
    )
    test_parser.add_argument(
        "source",
        type=Path,
        nargs="+",
        help="A .kos file, or a folder containing main.kos; more than one is tested in one process.",
    )
    test_parser.add_argument("--only", help="Run only the test with this name.")
    test_parser.add_argument("--json", action="store_true")
    test_parser.add_argument(
        "--trace",
        type=Path,
        help=(
            "Write each test's run into this folder, one JSONL each, named by "
            "the test's position: where what a model was given is readable."
        ),
    )
    measure_parser = subparsers.add_parser(
        "measure",
        help=(
            "Run a program's evals on one or more real models and report how "
            "often each passes, how long it took, and how many model calls."
        ),
    )
    start_parser = subparsers.add_parser(
        "start",
        help=(
            "The easiest way in. Makes a folder of starter agents if you have "
            "none, finds a model already on this computer, and opens Studio. "
            "Grants nothing."
        ),
    )
    start_parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        help="Where your agents live. Default: KosikaAgents in your home folder.",
    )
    start_parser.add_argument("--port", type=int, default=0)
    start_parser.add_argument("--no-browser", action="store_true")
    start_parser.add_argument(
        "--until-closed",
        action="store_true",
        help="Stop when the Studio window is closed, as the desktop app does.",
    )
    start_parser.add_argument(
        "--look-after",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help=(
            "For checking the app on a machine nobody is sitting at: look at "
            "the page after this many seconds, say what it drew, and close."
        ),
    )
    desktop_parser = subparsers.add_parser(
        "desktop",
        help=(
            "Put Kosika Studio on the Desktop and in the Start menu, as an "
            "app that opens in its own window. Grants nothing."
        ),
    )
    desktop_parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        help="Where your agents live. Default: KosikaAgents in your home folder.",
    )
    desktop_parser.add_argument(
        "--remove", action="store_true", help="Take the shortcuts away again."
    )
    desktop_parser.add_argument(
        "--window",
        action="store_true",
        help=(
            "Open Studio in its own window now, as the app does, instead of "
            "putting shortcuts on the Desktop."
        ),
    )
    desktop_parser.add_argument(
        "--self-test",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help=(
            "With --window: close the window after this many seconds and say "
            "what the page had drawn by then."
        ),
    )
    desktop_parser.add_argument(
        "--kosi",
        action="store_true",
        help=(
            "Make (or with --remove, take away) the shortcut for Kosi, the "
            "assistant as a small pill that stays on the screen."
        ),
    )
    outside_parser = subparsers.add_parser(
        "outside",
        help=(
            "Say which outside command-line agents (devin, omp, cline, kilo, letta) Kosika's agents "
            "may ask for help, and the one folder they may be shown."
        ),
    )
    outside_parser.add_argument(
        "--allow", nargs="+", metavar="NAME", help="The agents that may be asked."
    )
    outside_parser.add_argument(
        "--within",
        type=Path,
        metavar="FOLDER",
        help="They are shown only granted folders inside this one.",
    )
    outside_parser.add_argument(
        "--off", action="store_true", help="Allow none. This is how it starts."
    )
    pill_parser = subparsers.add_parser(
        "pill",
        help=(
            "Show Kosi, the assistant, as a small pill that stays on the "
            "screen. Click it or press Ctrl+Alt+K to ask."
        ),
    )
    pill_parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        help="Where your agents live. Default: KosikaAgents in your home folder.",
    )
    motion_parser = subparsers.add_parser(
        "motion",
        help=(
            "An experiment: run a program whose workflow returns a scene "
            "(shapes and their moves), check it, and write one web file "
            "that plays it."
        ),
    )
    motion_parser.add_argument("source", type=Path)
    motion_parser.add_argument("--out", type=Path, required=True)
    motion_parser.add_argument("--workflow", default="main")
    motion_parser.add_argument(
        "--input", type=Path, help="A JSON file of the workflow's inputs."
    )
    measure_parser.add_argument("source", type=Path)
    measure_parser.add_argument(
        "--model",
        action="append",
        required=True,
        help="A model to measure. Repeat to compare several.",
    )
    measure_parser.add_argument("--model-url", help="OpenAI-compatible model URL.")
    measure_parser.add_argument(
        "--embed-model",
        metavar="NAME",
        help=(
            "An embedding model for the program's meaning tools, such as "
            "nomic-embed-text. Without it they cannot be reached."
        ),
    )
    measure_parser.add_argument(
        "--model-protocol", choices=MODEL_PROTOCOLS, default="openai"
    )
    measure_parser.add_argument("--model-timeout", type=float, default=300.0)
    measure_parser.add_argument(
        "--model-context",
        type=int,
        metavar="TOKENS",
        help=(
            "The context window to ask Ollama for, in tokens, so every model "
            "measured is given the same one. Needs --model-protocol ollama."
        ),
    )
    measure_parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="How many times to run each eval on each model (default 1).",
    )
    measure_parser.add_argument("--only", help="Run only the eval with this name.")
    measure_parser.add_argument("--json", action="store_true")
    learn_eval_parser = subparsers.add_parser(
        "learn-eval",
        help=(
            "Run a program's tasks once with scripted model answers, then "
            "again from what it learned, and report both."
        ),
    )
    learn_eval_parser.add_argument("source", type=Path)
    learn_eval_parser.add_argument(
        "--tasks", type=Path, required=True, help="The JSON task file to run."
    )
    learn_eval_parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="A new folder to keep the traces, the memory and the report in.",
    )
    learn_eval_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format.",
    )
    learn_promote_parser = subparsers.add_parser(
        "learn-promote",
        help=(
            "Write a finished run down as a learning task, so the answers it "
            "was given stay answers the program must keep getting right."
        ),
    )
    learn_promote_parser.add_argument(
        "--trace",
        type=Path,
        action="append",
        required=True,
        help=(
            "A finished run's trace. Give it again, for the same request, to "
            "pin a run that repeated itself."
        ),
    )
    learn_promote_parser.add_argument(
        "--inputs",
        type=Path,
        required=True,
        help="The JSON inputs of the run, which a trace does not keep.",
    )
    learn_promote_parser.add_argument(
        "--out", type=Path, required=True, help="Where to write the task file."
    )
    learn_promote_parser.add_argument(
        "--id", help="The task's id (default: the workflow's name)."
    )
    learn_promote_parser.add_argument("--json", action="store_true")
    learn_skill_parser = subparsers.add_parser(
        "learn-skill",
        help=(
            "Compile the task files of one workflow into a skill: the "
            "parameters it is asked with, what it answers, and the fixtures "
            "whose answers it must keep getting right."
        ),
    )
    learn_skill_parser.add_argument(
        "--source", type=Path, help="The program the workflow is in."
    )
    learn_skill_parser.add_argument(
        "--tasks",
        type=Path,
        action="append",
        help=(
            "A learning task file (kosika.learning-tasks/v1). Give it again "
            "to compile several of the same workflow."
        ),
    )
    learn_skill_parser.add_argument(
        "--out", type=Path, help="Where to write the skill."
    )
    learn_skill_parser.add_argument(
        "--id", help="The skill's id (default: the workflow's name)."
    )
    learn_skill_parser.add_argument(
        "--check",
        type=Path,
        metavar="SKILL",
        help=(
            "Check an existing skill instead: its program and fixtures must "
            "still be the bytes it pinned."
        ),
    )
    learn_skill_parser.add_argument("--json", action="store_true")
    learn_calibrate_parser = subparsers.add_parser(
        "learn-calibrate",
        help=(
            "Measure how near a question must be to one already answered "
            "before it is answered again, and report the threshold that "
            "trades precision for recall best."
        ),
    )
    learn_calibrate_parser.add_argument("pairs", type=Path)
    learn_calibrate_parser.add_argument(
        "--embed-model",
        metavar="NAME",
        help=(
            "Also measure by meaning with this embedding model, as run "
            "--embed-model would."
        ),
    )
    learn_calibrate_parser.add_argument(
        "--embed-url", help="The address the embedding model answers at."
    )
    learn_calibrate_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format.",
    )
    journal_parser = subparsers.add_parser(
        "journal",
        help="Inspect a durable Kosika workflow or direct-agent journal.",
    )
    journal_parser.add_argument("path", type=Path)
    journal_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format.",
    )
    reconcile_parser = subparsers.add_parser(
        "reconcile",
        help=(
            "Let one interrupted workflow step be done again, when its call "
            "did not take effect."
        ),
    )
    reconcile_parser.add_argument("path", type=Path, help="The run journal.")
    reconcile_parser.add_argument(
        "--step",
        required=True,
        help="WORKFLOW/STEP, as `kosika journal` names it.",
    )

    network_parser = subparsers.add_parser(
        "network",
        help="Create, validate, inspect, and index declarative Kosika networks.",
    )
    network_subparsers = network_parser.add_subparsers(
        dest="network_command", required=True
    )
    network_init_parser = network_subparsers.add_parser(
        "init", help="Create an empty network manifest."
    )
    network_init_parser.add_argument("path", type=Path)
    network_init_parser.add_argument("--id", required=True)
    network_init_parser.add_argument("--name", required=True)
    network_validate_parser = network_subparsers.add_parser(
        "validate", help="Validate a network manifest without connecting to targets."
    )
    network_validate_parser.add_argument("path", type=Path)
    network_show_parser = network_subparsers.add_parser(
        "show", help="Render a network manifest as text, JSON, or Mermaid."
    )
    network_show_parser.add_argument("path", type=Path)
    network_show_parser.add_argument(
        "--format", choices=("text", "json", "mermaid"), default="text"
    )
    network_index_parser = network_subparsers.add_parser(
        "index", help="Build a deterministic index of network manifests."
    )
    network_index_parser.add_argument("directory", type=Path)
    network_index_parser.add_argument("--recursive", action="store_true")
    network_index_parser.add_argument(
        "--format", choices=("text", "json"), default="text"
    )

    manifest_parser = subparsers.add_parser("manifest")
    manifest_subparsers = manifest_parser.add_subparsers(
        dest="manifest_command", required=True
    )

    generate_parser = manifest_subparsers.add_parser(
        "generate",
        help="Discover a live MCP server and write a pinned manifest.",
    )
    generate_parser.add_argument("--mcp-server", type=Path, required=True)
    generate_parser.add_argument("--source", default="local_stdio")
    generate_parser.add_argument("--output", type=Path, required=True)

    validate_parser = manifest_subparsers.add_parser(
        "validate",
        help="Validate a pinned manifest against a live MCP server.",
    )
    validate_parser.add_argument("manifest", type=Path)
    validate_parser.add_argument("--mcp-server", type=Path, required=True)

    diff_parser = manifest_subparsers.add_parser(
        "diff",
        help="Review drift between a pinned manifest and live MCP discovery.",
    )
    diff_parser.add_argument("manifest", type=Path)
    diff_parser.add_argument("--mcp-server", type=Path, required=True)
    diff_parser.add_argument(
        "--json",
        action="store_true",
        help="Print the structured diff as JSON instead of a human-readable summary.",
    )

    check_manifest_parser = manifest_subparsers.add_parser(
        "check",
        help="Fail with exit code 1 when live MCP discovery drifts from a manifest.",
    )
    check_manifest_parser.add_argument("manifest", type=Path)
    check_manifest_parser.add_argument("--mcp-server", type=Path, required=True)
    check_manifest_parser.add_argument(
        "--json",
        action="store_true",
        help="Print the structured diff as JSON instead of a human-readable summary.",
    )

    mcp_parser = subparsers.add_parser(
        "mcp",
        help="MCP servers declared in a JSON file, as Kosika tools.",
    )
    mcp_subparsers = mcp_parser.add_subparsers(dest="mcp_command", required=True)
    mcp_declaration_parser = mcp_subparsers.add_parser(
        "declaration",
        help="Print the Kosika tool declarations a declared MCP server needs.",
    )
    mcp_declaration_parser.add_argument("declaration", type=Path)
    mcp_declaration_parser.add_argument(
        "--output",
        type=Path,
        help="Write the declarations here instead of printing them.",
    )

    train_parser = subparsers.add_parser(
        "train",
        help=(
            "Train a small model's weights from this project's verified examples "
            "and keep the checkpoint as a ranker a virtual model can use."
        ),
    )
    train_commands = train_parser.add_subparsers(dest="train_command", required=True)

    def add_training_hyperparameters(target: Any) -> None:
        target.add_argument("--epochs", type=int, default=30)
        target.add_argument("--batch-size", type=int, default=8)
        target.add_argument("--learning-rate", type=float, default=0.05)
        target.add_argument("--hidden", type=int, default=24)
        target.add_argument("--feature-dim", type=int, default=512)
        target.add_argument(
            "--negatives",
            type=int,
            default=3,
            help="Uncited passages sampled against each verified example.",
        )
        target.add_argument("--seed", type=int, default=7)

    train_ranker_parser = train_commands.add_parser(
        "ranker",
        help=(
            "Learn which source passages answer which verified task, instead of "
            "ranking them by shared words alone."
        ),
    )
    train_ranker_parser.add_argument("profile", type=Path)
    train_ranker_parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Where the checkpoint is written.",
    )
    add_training_hyperparameters(train_ranker_parser)
    train_ranker_parser.add_argument(
        "--json", action="store_true", help="Print the checkpoint summary as JSON."
    )
    train_eval_parser = train_commands.add_parser(
        "eval",
        help=(
            "Hold verified examples out of training, train on the rest, and fail "
            "when held-out accuracy misses a threshold."
        ),
    )
    train_eval_parser.add_argument("profile", type=Path)
    train_eval_parser.add_argument(
        "--holdout",
        type=int,
        default=1,
        help="Verified examples kept out of training and scored instead.",
    )
    train_eval_parser.add_argument(
        "--min-accuracy",
        type=float,
        default=0.8,
        help="Held-out accuracy that must be reached for the gate to pass.",
    )
    train_eval_parser.add_argument(
        "--min-train-examples",
        type=int,
        default=2,
        help=(
            "Verified examples that must remain for training; one is refused "
            "by default because its score says nothing about generalizing."
        ),
    )
    train_eval_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Keep the checkpoint only when the gate passes.",
    )
    add_training_hyperparameters(train_eval_parser)
    train_eval_parser.add_argument(
        "--json", action="store_true", help="Print the gate result as JSON."
    )

    vmos_parser = subparsers.add_parser(
        "vmos",
        help=(
            "Run agents on virtual models: trained weights registered with the "
            "capabilities they serve and the cost they measured."
        ),
    )
    vmos_commands = vmos_parser.add_subparsers(dest="vmos_command", required=True)
    vmos_adapt = vmos_commands.add_parser(
        "adapt",
        help=(
            "Train weights from a profile's verified examples, hold examples "
            "out, and register the model only when the gate passes."
        ),
    )
    vmos_adapt.add_argument("profile", type=Path)
    vmos_adapt.add_argument("--name", required=True)
    vmos_adapt.add_argument(
        "--capability",
        action="append",
        default=[],
        metavar="NAME",
        help="What the model serves; may be repeated (default: retrieve).",
    )
    vmos_adapt.add_argument(
        "--tool",
        action="append",
        default=[],
        metavar="NAME",
        help="A tool the model may be asked to work with; may be repeated.",
    )
    vmos_adapt.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
    vmos_adapt.add_argument("--holdout", type=int, default=1)
    vmos_adapt.add_argument("--min-accuracy", type=float, default=0.8)
    vmos_adapt.add_argument("--min-train-examples", type=int, default=2)
    vmos_adapt.add_argument("--note", default="")
    vmos_adapt.add_argument("--json", action="store_true")
    add_training_hyperparameters(vmos_adapt)
    vmos_register = vmos_commands.add_parser(
        "register",
        help=(
            "Register an existing checkpoint, or the no-model lexical rule, "
            "as a card with its measured cost."
        ),
    )
    vmos_register.add_argument("--name", required=True)
    vmos_register.add_argument("--weights", type=Path)
    vmos_register.add_argument("--lexical", action="store_true")
    vmos_register.add_argument(
        "--model", help="A provider card: the model id that answers."
    )
    vmos_register.add_argument(
        "--endpoint", help="A provider card: the http(s) base URL."
    )
    vmos_register.add_argument("--protocol", choices=("openai", "ollama"), default=None)
    vmos_register.add_argument(
        "--key-env",
        help=(
            "A provider card: the environment variable holding its key, "
            "never the key itself."
        ),
    )
    vmos_register.add_argument(
        "--capability", action="append", default=[], metavar="NAME"
    )
    vmos_register.add_argument("--tool", action="append", default=[], metavar="NAME")
    vmos_register.add_argument(
        "--latency-ms",
        type=float,
        help="A measurement taken by `kosika vmos bench`; never an estimate.",
    )
    vmos_register.add_argument("--accuracy", type=float)
    vmos_register.add_argument("--examples", type=int, default=0)
    vmos_register.add_argument("--note", default="")
    vmos_register.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
    vmos_register.add_argument("--replace", action="store_true")
    vmos_register.add_argument("--json", action="store_true")
    for artifact_command in (
        "import-kosika",
        "sample-kosika",
        "rollback-kosika",
        "list-kosika",
    ):
        artifact_parser = vmos_commands.add_parser(
            artifact_command,
            help="Pinned Kosika toy-artifact lifecycle (not a chat provider).",
        )
        artifact_parser.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
        if artifact_command != "list-kosika":
            artifact_parser.add_argument("--name", required=True)
        if artifact_command == "import-kosika":
            artifact_parser.add_argument("--artifact", type=Path, required=True)
            artifact_parser.add_argument("--source", type=Path, required=True)
        elif artifact_command == "sample-kosika":
            artifact_parser.add_argument("--prefix", default="a")
            artifact_parser.add_argument("--tokens", type=int, default=7)
        elif artifact_command == "rollback-kosika":
            artifact_parser.add_argument("--digest", required=True)
    vmos_list = vmos_commands.add_parser(
        "list", help="Every registered model, its cost, and what is unusable."
    )
    vmos_list.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
    vmos_list.add_argument("--json", action="store_true")
    vmos_config = vmos_commands.add_parser(
        "config",
        help=(
            "Set the tail-spread guardrail this registry uses when a call "
            "does not give one; print it when no value is given."
        ),
    )
    vmos_config.add_argument(
        "--tail-spread",
        type=float,
        default=None,
        metavar="X",
        help=(
            "Warn when a chosen card's p95 exceeds its median by more than this factor."
        ),
    )
    vmos_config.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
    vmos_resolve = vmos_commands.add_parser(
        "resolve",
        help="The model that should answer a need, and why.",
    )
    vmos_resolve.add_argument("--capability", required=True)
    vmos_resolve.add_argument("--tool", action="append", default=[], metavar="NAME")
    vmos_resolve.add_argument(
        "--prefer", choices=("fastest", "smartest", "steady"), default="fastest"
    )
    vmos_resolve.add_argument(
        "--tail-spread",
        type=float,
        default=None,
        metavar="X",
        help=(
            "Warn when the chosen card's p95 exceeds its median by more than "
            "this factor (default 2)."
        ),
    )
    vmos_resolve.add_argument(
        "--require-calm",
        action="store_true",
        help=(
            "Refuse rather than choose a card whose measured p95 exceeds the "
            "tail-spread factor; a card with no measured tail still qualifies."
        ),
    )
    vmos_resolve.add_argument(
        "--record",
        action="store_true",
        help="Append the decision to the dispatch journal, for replay.",
    )
    vmos_resolve.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
    vmos_resolve.add_argument("--json", action="store_true")
    vmos_call = vmos_commands.add_parser(
        "call",
        help="Ask one registered model to answer, through the kernel.",
    )
    vmos_call.add_argument("--prompt", required=True)
    vmos_call.add_argument(
        "--name", help="Use this card instead of resolving a capability."
    )
    vmos_call.add_argument("--capability")
    vmos_call.add_argument("--tool", action="append", default=[], metavar="NAME")
    vmos_call.add_argument(
        "--prefer", choices=("fastest", "smartest", "steady"), default="fastest"
    )
    vmos_call.add_argument(
        "--tail-spread",
        type=float,
        default=None,
        metavar="X",
        help=(
            "Warn when the chosen card's p95 exceeds its median by more than "
            "this factor (default 2)."
        ),
    )
    vmos_call.add_argument(
        "--require-calm",
        action="store_true",
        help=(
            "Refuse rather than choose a card whose measured p95 exceeds the "
            "tail-spread factor; a card with no measured tail still qualifies."
        ),
    )
    vmos_call.add_argument("--timeout", type=float, default=60.0)
    vmos_call.add_argument(
        "--record", action="store_true", help="Journal the call and its latency."
    )
    vmos_call.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
    vmos_call.add_argument("--json", action="store_true")
    vmos_bench = vmos_commands.add_parser(
        "bench",
        help=(
            "Measure both ranking rules on a profile's real passages, so a card "
            "records a number taken here."
        ),
    )
    vmos_bench.add_argument("profile", type=Path, nargs="?")
    vmos_bench.add_argument(
        "--card",
        help=(
            "A provider card to ask once and re-time, instead of a profile's "
            "ranking rules."
        ),
    )
    vmos_bench.add_argument(
        "--prompt",
        default="Reply with the single word: ready.",
        help="What to ask a provider card when timing it.",
    )
    vmos_bench.add_argument("--timeout", type=float, default=60.0)
    vmos_bench.add_argument("--samples", type=int, default=5)
    vmos_bench.add_argument("--json", action="store_true")

    vmos_score = vmos_commands.add_parser(
        "score",
        help=(
            "Ask a provider card questions a person already answered, and "
            "record the accuracy it measured, so `--prefer smartest` rests "
            "on evidence rather than on a claim."
        ),
    )
    vmos_score.add_argument("--name", required=True)
    vmos_score.add_argument(
        "--profile",
        type=Path,
        required=True,
        help="The profile whose verified answers the card is scored against.",
    )
    vmos_score.add_argument("--root", type=Path, default=Path(".kosika/vmos"))
    vmos_score.add_argument(
        "--limit",
        type=int,
        help="Score at most this many verified questions (each one costs a call).",
    )
    vmos_score.add_argument("--timeout", type=float, default=60.0)
    vmos_score.add_argument(
        "--min-accuracy",
        type=float,
        help=(
            "Exit 1 when the measured accuracy is below this. The "
            "measurement is still recorded: a miss is a fact, not a discard."
        ),
    )
    vmos_score.add_argument("--json", action="store_true")

    virtual_model_parser = subparsers.add_parser(
        "virtual-model",
        help="Review and keep the verified examples of a virtual-model profile.",
    )
    virtual_model_commands = virtual_model_parser.add_subparsers(
        dest="virtual_model_command", required=True
    )
    virtual_model_add = virtual_model_commands.add_parser(
        "add-example",
        help=(
            "Check one proposed example against the profile's own sources, "
            "show it, and save it only if you say yes."
        ),
    )
    virtual_model_add.add_argument("profile", type=Path)
    virtual_model_add.add_argument("candidate", type=Path)
    virtual_model_serve = virtual_model_commands.add_parser(
        "serve",
        help=(
            "Serve this profile's model at /v1/chat/completions, metered per "
            "caller, so any agent -- in this project or outside it -- can use it."
        ),
    )
    virtual_model_serve.add_argument("profile", type=Path)
    virtual_model_serve.add_argument(
        "--model",
        help=(
            "The model that answers, on this computer or a service. "
            "Use --capability instead to let a registered card decide."
        ),
    )
    virtual_model_serve.add_argument(
        "--capability",
        help=(
            "Serve the fastest registered virtual model that serves this "
            "capability, instead of naming a model here."
        ),
    )
    virtual_model_serve.add_argument(
        "--vmos-root",
        type=Path,
        default=Path(".kosika/vmos"),
        help="Where registered virtual-model cards are kept.",
    )
    virtual_model_serve.add_argument("--base-url", default=None)
    virtual_model_serve.add_argument(
        "--protocol", choices=("openai", "ollama"), default=None
    )
    virtual_model_serve.add_argument(
        "--model-key",
        default="KOSIKA_MODEL_API_KEY",
        help="The environment variable holding the model's key, never the key itself.",
    )
    virtual_model_serve.add_argument("--model-timeout", type=float, default=240.0)
    virtual_model_serve.add_argument(
        "--host",
        default="127.0.0.1",
        help="Loopback unless you mean to expose it: 0.0.0.0 opens it to the network.",
    )
    virtual_model_serve.add_argument("--port", type=int, default=8765)
    virtual_model_serve.add_argument("--calls-per-day", type=int, default=200)
    virtual_model_serve.add_argument("--tokens-per-day", type=int, default=200_000)
    virtual_model_serve.add_argument("--tokens-per-call", type=int, default=8_000)
    virtual_model_serve.add_argument(
        "--key",
        action="append",
        default=[],
        metavar="NAME=KEY",
        help=(
            "A caller's name and key; repeat for more. Without one, a key is "
            "made and printed once, and never written anywhere."
        ),
    )
    virtual_model_serve.add_argument(
        "--state",
        type=Path,
        help="Where the usage journal goes (default: .kosika/<profile>-usage.jsonl).",
    )
    virtual_model_serve.add_argument(
        "--warm",
        action="store_true",
        help=(
            "Load the model and read the profile's documents before the first "
            "caller asks, then say how long that took. The answers are unchanged."
        ),
    )
    virtual_model_serve.add_argument(
        "--answers",
        type=Path,
        help=(
            "Where answers already paid for are kept (default: beside the "
            "usage journal). Asking the same question again costs nothing."
        ),
    )
    virtual_model_serve.add_argument(
        "--no-cache",
        action="store_true",
        help="Ask the model every time, even for a question already answered.",
    )
    virtual_model_serve.add_argument(
        "--answer-age-hours",
        type=float,
        default=24.0,
        help=(
            "How long a kept answer may be served (default: 24). A kept answer "
            "is never re-checked, so an old one is a miss; zero keeps it until "
            "the cache is pruned by hand."
        ),
    )
    virtual_model_usage = virtual_model_commands.add_parser(
        "usage",
        help=(
            "What each caller asked for and spent, day by day, read back from "
            "the journal rather than remembered."
        ),
    )
    virtual_model_usage.add_argument("profile", type=Path)
    virtual_model_usage.add_argument(
        "--state",
        type=Path,
        help="The usage journal to read (default: .kosika/<profile>-usage.jsonl).",
    )
    virtual_model_usage.add_argument(
        "--days",
        type=int,
        help="Only the most recent this many days with activity.",
    )
    virtual_model_usage.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    virtual_model_serve.add_argument(
        "--no-citations",
        action="store_true",
        help=(
            "Accept an answer that names a file, flag or folder the profile's "
            "documents do not contain. By default such an answer is refused."
        ),
    )
    virtual_model_serve.add_argument(
        "--require-citations",
        action="store_true",
        help=(
            "Refuse an answer that names a file or flag without a citation whose "
            "line shows that name. Measured to refuse real names as well as "
            "invented ones, so the default only reports them (kosika.unbacked)."
        ),
    )
    virtual_model_eval = virtual_model_commands.add_parser(
        "eval",
        help=(
            "Score a recorded benchmark run as evidence for a virtual-model "
            "combination, and refuse it when it showed a wrong answer."
        ),
    )
    virtual_model_eval.add_argument("results", type=Path)
    virtual_model_eval.add_argument(
        "--profile",
        type=Path,
        help=(
            "Bind the evidence to this profile, so editing the profile "
            "invalidates the pass instead of inheriting it."
        ),
    )
    virtual_model_eval.add_argument(
        "--state",
        type=Path,
        default=Path(".kosika/virtual-models.json"),
        help="Where recorded evaluations are kept.",
    )
    virtual_model_eval.add_argument(
        "--record",
        action="store_true",
        help="Keep this evaluation, and say what changed since the last one.",
    )
    virtual_model_eval.add_argument(
        "--min-right",
        type=float,
        help="Refuse the combination below this share of right answers (0..1).",
    )
    virtual_model_eval.add_argument(
        "--allow-wrong",
        action="store_true",
        help=(
            "Qualify even when a wrong answer was shown. Off by default, "
            "because a wrong answer is what this exists to prevent."
        ),
    )
    virtual_model_eval.add_argument(
        "--gate",
        action="store_true",
        help="Exit 1 when the combination does not qualify.",
    )
    virtual_model_eval.add_argument(
        "--json",
        action="store_true",
        help="Print the evaluation as JSON instead of a human-readable summary.",
    )
    component_parser = subparsers.add_parser(
        "component",
        help="Validate, describe, or declare a pinned cross-language component contract.",
    )
    component_subparsers = component_parser.add_subparsers(
        dest="component_command", required=True
    )
    component_check_parser = component_subparsers.add_parser(
        "check",
        help="Validate a component contract and its pinned implementation artifact.",
    )
    component_check_parser.add_argument("manifest", type=Path)
    component_check_parser.add_argument(
        "--json",
        action="store_true",
        help="Print the validated component identity as JSON.",
    )
    component_describe_parser = component_subparsers.add_parser(
        "describe",
        help="Generate a contract from a Python component's --describe output.",
        description=(
            "Run the script's own --describe in a bounded subprocess, then "
            "validate the contract and re-hash the pinned artifact. The "
            "script is executed, but no tool call is served."
        ),
    )
    component_describe_parser.add_argument("source", type=Path)
    component_describe_parser.add_argument(
        "--tool",
        help="Tool name when the artifact defines more than one.",
    )
    component_describe_parser.add_argument(
        "--output",
        type=Path,
        help="Write the contract here instead of standard output.",
    )
    component_describe_parser.add_argument(
        "--python",
        type=Path,
        help="Interpreter used to run the artifact (default: this Python).",
    )
    component_declaration_parser = component_subparsers.add_parser(
        "declaration",
        help="Write Kosika declarations for a pinned component contract.",
        description=(
            "Read a validated contract and emit the Kosika enums, records and "
            "tool declaration its schemas describe. Shapes only: the host still "
            "grants the manifest, its effects and capabilities."
        ),
    )
    component_declaration_parser.add_argument("manifest", type=Path)
    component_declaration_parser.add_argument(
        "--output",
        type=Path,
        help="Write the declarations here instead of standard output.",
    )

    extension_parser = subparsers.add_parser(
        "extension",
        help="Validate a Kosika extension manifest.",
    )
    extension_subparsers = extension_parser.add_subparsers(
        dest="extension_command", required=True
    )
    extension_check_parser = extension_subparsers.add_parser(
        "check",
        help="Validate an extension manifest without activating it.",
    )
    extension_check_parser.add_argument("manifest", type=Path)
    extension_check_parser.add_argument(
        "--json",
        action="store_true",
        help="Print the structured validation summary as JSON.",
    )

    selfdev_parser = subparsers.add_parser(
        "selfdev",
        help="Improve this tree's own source: propose, check, keep or undo, and remember.",
    )
    selfdev_commands = selfdev_parser.add_subparsers(
        dest="selfdev_command", required=True
    )
    selfdev_survey = selfdev_commands.add_parser(
        "survey", help="List the work the tree itself names. No model is asked."
    )
    selfdev_survey.add_argument("--root", type=Path, default=Path("."))
    selfdev_survey.add_argument(
        "--folder",
        action="append",
        help="A folder to read for markers. Repeatable; defaults to kosika and tests.",
    )
    selfdev_survey.add_argument("--limit", type=int, default=50)
    selfdev_survey.add_argument("--state", type=Path, help="Where the ledger is kept.")
    selfdev_survey.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    selfdev_status = selfdev_commands.add_parser(
        "status", help="What earlier runs tried, kept, undid and gave up on."
    )
    selfdev_status.add_argument("--root", type=Path, default=Path("."))
    selfdev_status.add_argument("--state", type=Path, help="Where the ledger is kept.")
    selfdev_status.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    selfdev_run = selfdev_commands.add_parser(
        "run",
        help=(
            "Try the work in the backlog: each change is checked, and only one "
            "that passes is kept."
        ),
    )
    selfdev_run.add_argument("--root", type=Path, default=Path("."))
    selfdev_run.add_argument(
        "--allow",
        action="append",
        help="A path this run may edit, as a prefix. Repeatable; defaults to kosika and tests.",
    )
    selfdev_run.add_argument(
        "--folder",
        action="append",
        help="A folder to read for markers. Repeatable; defaults to kosika and tests.",
    )
    selfdev_run.add_argument("--state", type=Path, help="Where the ledger is kept.")
    selfdev_run.add_argument(
        "--kind",
        action="append",
        help=(
            "Only attempt tasks of this kind, for example roadmap or "
            "notimplemented. Repeatable; default is every kind."
        ),
    )
    selfdev_run.add_argument(
        "--task",
        action="append",
        help=(
            "Only attempt this task, named by the id a survey gives it. "
            "Repeatable; how a swarm hands a worker the task it claimed."
        ),
    )
    selfdev_run.add_argument(
        "--model",
        help=(
            "A model on this computer, asked for one patch at a time. No quota "
            "and no bill: a local Ollama server unless --base-url says otherwise."
        ),
    )
    selfdev_run.add_argument(
        "--base-url", help="OpenAI-compatible base URL. Default http://127.0.0.1:11434"
    )
    selfdev_run.add_argument(
        "--protocol",
        choices=("openai", "ollama"),
        help="Model wire format. Defaults to ollama with no --base-url, else openai.",
    )
    selfdev_run.add_argument(
        "--command",
        dest="command_line",
        help=(
            "An agent already installed, started in this folder with one request: "
            'for example --command "claude -p". Its edits are checked the same way.'
        ),
    )
    selfdev_run.add_argument(
        "--virtual-model",
        dest="virtual_model",
        type=Path,
        help=(
            "A virtual-model profile whose sources and verified examples are "
            "given to the answering model, so it answers from this project's "
            "own documents. Needs --model."
        ),
    )
    selfdev_run.add_argument(
        "--gate",
        action="append",
        help=(
            "A command a change must also pass, run in the project. Repeatable, "
            'for example --gate "python -m pytest -q tests/test_cli_coverage.py".'
        ),
    )
    selfdev_run.add_argument("--gate-timeout", type=float, default=300.0)
    selfdev_run.add_argument(
        "--timeout", type=float, default=1800.0, help="How long one --command may run."
    )
    selfdev_run.add_argument("--model-timeout", type=float, default=180.0)
    selfdev_run.add_argument(
        "--max-output-tokens",
        type=int,
        default=2048,
        help=(
            "How long one answer may be. A patch is short; a smaller number is "
            "what makes a model on a CPU finish at all."
        ),
    )
    selfdev_run.add_argument(
        "--excerpt-chars",
        type=int,
        default=12000,
        help=(
            "How much of the file the proposer is shown. Smaller asks less of "
            "a slow model; the window is centred on the reported line."
        ),
    )
    selfdev_run.add_argument(
        "--cycles", type=int, default=1, help="How many tasks to attempt."
    )
    selfdev_run.add_argument(
        "--until-hours",
        type=float,
        help="Keep going until this many hours have passed, then stop.",
    )
    selfdev_run.add_argument("--max-attempts", type=int, default=2)
    selfdev_run.add_argument(
        "--decompose",
        type=int,
        default=0,
        metavar="N",
        help=(
            "Ask the model which existing code each of the first N tasks "
            "would extend, and attempt only those that name one. The rest "
            "belong to a person and are printed as dropped."
        ),
    )
    selfdev_run.add_argument(
        "--max-task-failures",
        type=int,
        default=3,
        help="Leave a task alone after this many attempts were given up on.",
    )
    selfdev_run.add_argument("--max-consecutive-failures", type=int, default=3)
    selfdev_run.add_argument(
        "--sleep", type=float, default=0.0, help="Seconds to wait between attempts."
    )
    selfdev_run.add_argument(
        "--commit",
        action="store_true",
        help="Commit each change that passes, naming the task it came from.",
    )
    selfdev_run.add_argument(
        "--dry-run",
        action="store_true",
        help="Ask nothing and change nothing: print what the next task would be asked.",
    )
    selfdev_run.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )

    # Every subparser is registered by this point, so the usage list can be
    # derived from them rather than maintained by hand.
    subparsers.metavar = command_metavar(subparsers)
    return parser


def _warm_specialist(specialist: Any) -> None:
    """Ask the profile one throwaway question, so the first caller is not the one
    that pays for loading the model and reading the documents.

    Run in the background: the port answers `/v1/models` while this is happening,
    and a caller that arrives during it waits behind one short request rather than
    behind a cold model. Failing is not fatal -- the first real call simply pays
    what this would have paid, which is what happens without the flag.
    """

    import threading
    import time as _time

    from .model import ChatMessage, ModelRequest

    def run() -> None:
        started = _time.monotonic()
        try:
            specialist.complete(
                ModelRequest(
                    messages=(
                        ChatMessage(
                            role="user",
                            content=(
                                "Warm this context with the profile's own documents "
                                "and reply with the single word ready."
                            ),
                        ),
                    ),
                    max_output_tokens=1,
                )
            )
        except Exception as exc:  # noqa: BLE001 - warming is best effort
            print(
                f"warm        : not done ({type(exc).__name__}: {exc}); "
                "the first caller pays it",
                file=sys.stderr,
            )
            return
        print(f"warm        : ready in {_time.monotonic() - started:.0f}s")

    print("warming     : loading the model and reading the documents")
    threading.Thread(target=run, name="kosika-warm", daemon=True).start()


def _virtual_serve(args: argparse.Namespace) -> int:
    """Serve one virtual model under a daily allowance, until stopped.

    The profile is the same one `selfdev` and `run --virtual-model` use, so what
    is served is the grounding this project already trusts; only the door is
    new, and it is metered per caller rather than per process.
    """

    from .model import OpenAICompatibleProvider
    from .virtual_model import VirtualModelError, VirtualModelProvider
    from .virtual_serve import (
        AnswerCache,
        Gateway,
        Meter,
        Quota,
        UsageJournal,
        address,
        keys_from,
        make_server,
        new_key,
    )

    if min(args.calls_per_day, args.tokens_per_day, args.tokens_per_call) < 1:
        print("Serve refused: every allowance must be at least one.", file=sys.stderr)
        return 2
    try:
        keys = keys_from(",".join(args.key))
    except ValueError as exc:
        print(f"Serve refused: {exc}", file=sys.stderr)
        return 2
    made = None
    if not keys:
        made = new_key()
        keys = {made: "owner"}

    profile = Path(args.profile).resolve()
    state = (
        Path(args.state).resolve()
        if args.state
        else Path(".kosika") / f"{profile.stem}-usage.jsonl"
    )
    if bool(args.model) == bool(args.capability):
        print(
            "Serve refused: give exactly one of --model or --capability",
            file=sys.stderr,
        )
        return 2
    if args.capability:
        from .virtual_os import VirtualOS, VirtualOSError

        kernel = VirtualOS(args.vmos_root)
        try:
            decision = kernel.resolve(args.capability)
            for warning in decision.warnings:
                print(f"warn: {warning}", file=sys.stderr)
            provider = kernel.provider_for(
                decision.card, timeout=args.model_timeout, think=False
            )
        except VirtualOSError as exc:
            print(f"Serve refused: {exc}", file=sys.stderr)
            return 2
        print(
            f"model       : {decision.card.name} "
            f"({decision.card.model}, {decision.reason})"
        )
    else:
        protocol = args.protocol or ("ollama" if args.base_url is None else "openai")
        provider = OpenAICompatibleProvider(
            args.base_url or "http://127.0.0.1:11434",
            args.model,
            api_key=os.environ.get(args.model_key) or None,
            protocol=protocol,
            timeout=args.model_timeout,
            think=False,
        )
    try:
        specialist = VirtualModelProvider(provider, profile)
    except VirtualModelError as exc:
        print(f"Serve refused: {exc}", file=sys.stderr)
        return 2

    journal = UsageJournal(state)
    quota = Quota(
        calls_per_day=args.calls_per_day,
        tokens_per_day=args.tokens_per_day,
        tokens_per_call=args.tokens_per_call,
    )
    answers = (
        Path(args.answers).resolve()
        if args.answers
        else state.with_name(f"{state.stem}-answers.json")
    )
    cache = (
        None
        if args.no_cache
        else AnswerCache(answers, max_age_seconds=args.answer_age_hours * 3600.0)
    )

    def _saved(tokens: int) -> None:
        print(
            f"saved       : repeat answered from the cache, {tokens} tokens not "
            f"spent ({gateway.hits} so far)",
            flush=True,
        )

    gateway = Gateway(
        specialist,
        Meter(journal, quota),
        name=specialist.name or profile.stem,
        keys=keys,
        cache=cache,
        ground=not args.no_citations,
        require_citations=args.require_citations,
        on_hit=_saved,
    )
    try:
        server = make_server(gateway, host=args.host, port=args.port)
    except OSError as exc:
        print(f"Serve refused: {exc}", file=sys.stderr)
        return 2

    url = address(server)
    print(f"serving     : {gateway.name}")
    print(f"address     : {url}")
    print(f"models      : {url}/v1/models")
    print(f"chat        : {url}/v1/chat/completions")
    print(f"callers     : {', '.join(sorted(keys.values()))}")
    print(
        "allowance   : "
        f"{quota.calls_per_day} calls and {quota.tokens_per_day} tokens per caller "
        f"per day, at most {quota.tokens_per_call} per call"
    )
    print(f"usage       : {journal.path}")
    if cache is None:
        print("answers     : not kept; every call asks the model")
    else:
        kept_for = (
            "until pruned by hand"
            if args.answer_age_hours <= 0
            else f"for {args.answer_age_hours:g}h"
        )
        print(f"answers     : {answers} ({len(cache)} kept, {kept_for})")
    print(
        "grounding   : "
        + (
            "a file, flag, folder or path named in an answer must appear in the "
            "documents, or the answer is refused"
            if not args.no_citations
            else "off; names in an answer are not checked against the documents"
        )
    )
    if made is not None:
        print(f"key         : {made}")
        print("              shown once; keep it out of logs and shared files")
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print(
            "warning     : bound beyond loopback, so anyone who can reach the port may ask"
        )
    sys.stdout.flush()
    if args.warm:
        _warm_specialist(specialist)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if gateway.hits:
            print(
                f"\nsaved       : {gateway.hits} repeats answered from the cache, "
                f"{gateway.saved_tokens} tokens not spent"
            )
        print("stopped")
    finally:
        server.server_close()
    return 0


def _virtual_usage(args: argparse.Namespace) -> int:
    """What each caller spent, and what the cache gave back, from the journal."""

    from .virtual_serve import UsageJournal, report

    profile = Path(args.profile).resolve()
    state = (
        Path(args.state).resolve()
        if args.state
        else Path(".kosika") / f"{profile.stem}-usage.jsonl"
    )
    journal = UsageJournal(state)
    if not journal.path.is_file():
        print(f"Nothing recorded yet: {journal.path} does not exist.", file=sys.stderr)
        return 2
    spends = report(journal, days=args.days)
    if args.format == "json":
        print(
            json.dumps(
                {
                    "journal": str(journal.path),
                    "spends": [
                        {
                            "day": spend.day,
                            "caller": spend.caller,
                            "calls": spend.calls,
                            "tokens": spend.tokens,
                            "repeats": spend.repeats,
                            "tokens_not_spent": spend.saved_tokens,
                            "refused": spend.refusals,
                        }
                        for spend in spends
                    ],
                },
                indent=2,
            )
        )
        return 0
    if not spends:
        print(f"No calls recorded in {journal.path}.")
        return 0
    print(f"journal     : {journal.path}")
    print(
        f"{'day':<12}{'caller':<12}{'calls':>7}{'tokens':>10}{'repeats':>9}"
        f"{'not spent':>11}{'refused':>9}"
    )
    for spend in spends:
        print(
            f"{spend.day:<12}{spend.caller:<12}{spend.calls:>7}{spend.tokens:>10,}"
            f"{spend.repeats:>9}{spend.saved_tokens:>11,}{spend.refusals:>9}"
        )
    if len(spends) > 1:
        print(
            f"{'total':<12}{'-':<12}"
            f"{sum(spend.calls for spend in spends):>7}"
            f"{sum(spend.tokens for spend in spends):>10,}"
            f"{sum(spend.repeats for spend in spends):>9}"
            f"{sum(spend.saved_tokens for spend in spends):>11,}"
            f"{sum(spend.refusals for spend in spends):>9}"
        )
    if any(spend.refusals for spend in spends):
        print(
            "refused     : answers the documents did not support; they were "
            "replaced by a refusal and are still charged"
        )
    return 0


def _selfdev_command(args: argparse.Namespace) -> int:
    """Survey this tree for its own unfinished work, and improve it safely.

    Nothing here trusts a model: `survey` names the work from the tree, a
    change is only kept when the changed files compile, import and pass the
    linter and any `--gate` command, and a change that does not is undone from
    the bytes taken before it was applied.
    """

    import shlex

    from .selfdev import (
        DEFAULT_ALLOW,
        DEFAULT_FOLDERS,
        DelegateProposer,
        Ledger,
        ModelProposer,
        SelfDevEngine,
        SilentProposer,
        VirtualModelProposer,
        decompose,
        default_state_folder,
        make_ask,
        rank,
        survey,
    )

    root = Path(getattr(args, "root", Path("."))).resolve()
    if not root.is_dir():
        print(f"Selfdev refused: there is no folder at {str(root)!r}", file=sys.stderr)
        return 2
    state = (
        Path(args.state).resolve()
        if getattr(args, "state", None)
        else default_state_folder(root)
    )
    ledger = Ledger(state / "ledger.jsonl")
    folders = tuple(getattr(args, "folder", None) or DEFAULT_FOLDERS)

    if args.selfdev_command == "survey":
        tasks = rank(survey(root, folders=folders, max_findings=args.limit), ledger)
        if args.format == "json":
            print(
                json.dumps(
                    {
                        "root": str(root),
                        "folders": list(folders),
                        "tasks": [task.to_dict() for task in tasks],
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        print(
            f"{len(tasks)} task(s) named by {root}"
            + (f" under {', '.join(folders)}" if tasks else "")
        )
        for task in tasks:
            print("  " + task.describe())
        if not tasks:
            print("  Nothing unfinished was named. That is the good outcome.")
        return 0

    if args.selfdev_command == "status":
        records = ledger.records()
        stats = ledger.stats()
        payload = {
            "root": str(root),
            "state": str(state),
            "ledger": str(ledger.path),
            "attempts": len(records),
            "by_kind": stats,
            "last": records[-1] if records else None,
        }
        if args.format == "json":
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0
        print(f"root        : {root}")
        print(f"ledger      : {ledger.path}")
        print(f"attempts    : {len(records)}")
        for kind, bucket in sorted(stats.items()):
            print(
                f"  {kind:<14} kept {int(bucket['kept'])}/{int(bucket['attempts'])}  "
                f"kept-rate {bucket['rate']:.2f}"
            )
        last = records[-1] if records else None
        if last is not None:
            print(f"last        : {last.get('status')} {last.get('title', '')}")
        return 0

    allow = tuple(getattr(args, "allow", None) or DEFAULT_ALLOW)
    if getattr(args, "virtual_model", None) and not args.model:
        print(
            "Selfdev refused: --virtual-model needs --model to answer for it.",
            file=sys.stderr,
        )
        return 2
    if args.command_line and getattr(args, "virtual_model", None):
        print(
            "Selfdev refused: choose one of --command and --virtual-model, not both.",
            file=sys.stderr,
        )
        return 2
    if args.command_line and args.model:
        print(
            "Selfdev refused: choose one of --model and --command, not both.",
            file=sys.stderr,
        )
        return 2
    ask = None
    proposer: Any
    if args.command_line:
        proposer = DelegateProposer(
            shlex.split(args.command_line), root=root, timeout=args.timeout
        )
    elif args.model:
        protocol = args.protocol or ("ollama" if args.base_url is None else "openai")
        provider = OpenAICompatibleProvider(
            args.base_url or "http://127.0.0.1:11434",
            args.model,
            api_key=os.environ.get("KOSIKA_MODEL_API_KEY") or None,
            protocol=protocol,
            timeout=args.model_timeout,
            think=False,
        )
        # The same provider answers the decomposition question, with a short
        # answer and no specialist sources: this is a lookup, not a patch.
        ask = make_ask(provider, max_output_tokens=min(args.max_output_tokens, 800))
        if getattr(args, "virtual_model", None):
            from .virtual_model import VirtualModelError, VirtualModelProvider

            try:
                specialist = VirtualModelProvider(provider, args.virtual_model)
            except VirtualModelError as exc:
                print(f"Selfdev refused: {exc}", file=sys.stderr)
                return 2
            proposer = VirtualModelProposer(
                specialist, max_output_tokens=args.max_output_tokens
            )
        else:
            proposer = ModelProposer(provider, max_output_tokens=args.max_output_tokens)
    elif args.dry_run:
        proposer = SilentProposer()
    else:
        print(
            "Selfdev needs a way to propose a change: --model for a model on this "
            "computer, or --command for an agent already installed.\n"
            "  kosika selfdev run --model qwen2.5-coder:7b\n"
            '  kosika selfdev run --command "claude -p"\n'
            "  kosika selfdev run --dry-run     (shows the next request, asks nothing)",
            file=sys.stderr,
        )
        return 2

    plan = None
    if args.decompose:
        if ask is None:
            print(
                "Selfdev refused: --decompose needs --model to answer for it.",
                file=sys.stderr,
            )
            return 2
        found = rank(
            survey(root, folders=folders, max_findings=getattr(args, "limit", 200)),
            ledger,
            max_task_failures=args.max_task_failures,
        )
        kinds = tuple(getattr(args, "kind", None) or ())
        if kinds:
            found = [task for task in found if task.kind in kinds]
        chosen = found[: args.decompose]
        asked = decompose(root, chosen, ask, folders=folders)
        plan = asked.kept
        if args.format == "text":
            print(
                f"decomposed: {len(asked.kept)} of {len(chosen)} task(s) name "
                f"code that exists; {len(asked.dropped)} belong to a person"
            )
            for task in asked.kept:
                print("  keep  " + task.describe())
                print("        " + task.detail.split(chr(10))[-1])
            for task, why in asked.dropped:
                print("  drop  " + task.title[:70])
                print("        " + why[:110])
        if not plan:
            print("Nothing to attempt: no task named code that exists.")
            return 0
    engine = SelfDevEngine(
        root,
        proposer,
        allow=allow,
        gate_commands=tuple(args.gate or ()),
        state_folder=state,
        max_attempts=args.max_attempts,
        max_task_failures=args.max_task_failures,
        commit=args.commit,
        dry_run=args.dry_run,
        sleep_seconds=args.sleep,
        gate_timeout=args.gate_timeout,
        excerpt_chars=args.excerpt_chars,
        kinds=tuple(getattr(args, "kind", None) or ()),
        task_ids=tuple(getattr(args, "task", None) or ()),
        plan=plan,
        log=print if args.format == "text" else None,
    )
    summary = engine.run(
        cycles=None if args.until_hours else args.cycles,
        until_hours=args.until_hours,
        max_consecutive_failures=args.max_consecutive_failures,
        folders=folders,
    )
    if args.format == "json":
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0
    print(
        f"\nkept {summary['kept']}  reverted {summary['reverted']}  "
        f"refused {summary['refused']}  in {summary['cycles']} attempt(s)\n"
        f"stopped: {summary['stopped']}\n"
        f"ledger : {ledger.path}"
    )
    return 0


def _run_component_describe(args: argparse.Namespace) -> int:
    source = args.source
    if not source.is_file():
        print(f"Component describe failed: not a file: {source}", file=sys.stderr)
        return 2
    python = str(args.python) if args.python is not None else sys.executable
    command = [python, str(source.absolute()), "--describe"]
    if args.tool:
        command.extend(["--tool", args.tool])
    environment = dict(os.environ)
    package_root = str(Path(__file__).resolve().parent.parent)
    existing = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        package_root + os.pathsep + existing if existing else package_root
    )
    try:
        completed = subprocess.run(
            command,
            cwd=source.parent,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Component describe failed: {exc}", file=sys.stderr)
        return 2
    if completed.returncode != 0:
        detail = (
            completed.stderr.strip()
            or completed.stdout.strip()
            or f"exit status {completed.returncode}"
        )
        print(f"Component describe failed: {detail}", file=sys.stderr)
        return 2
    if len(completed.stdout.encode("utf-8")) > MAX_MESSAGE_BYTES:
        print(
            "Component describe failed: contract exceeds 1 MiB",
            file=sys.stderr,
        )
        return 2
    try:
        contract = parse_component_contract(strict_json(completed.stdout))
        if contract.implementation.artifact != source.name:
            raise ComponentContractError(
                "The generated contract pins "
                f"{contract.implementation.artifact!r}, not {source.name!r}"
            )
        artifact = verify_component_artifact(contract, source.parent)
    except (ComponentContractError, ValueError) as exc:
        print(f"Component describe failed: {exc}", file=sys.stderr)
        return 2
    text = json.dumps(component_contract_to_dict(contract), indent=2) + "\n"
    if args.output is not None:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"Component describe failed: {exc}", file=sys.stderr)
            return 2
        print(f"Wrote component contract: {args.output}")
        print(f"Component: {contract.component_id} {contract.version}")
        print(f"Tool: {contract.tool_name} ({contract.operation})")
        print(f"Artifact: {artifact.name} {contract.implementation.sha256}")
    else:
        sys.stdout.write(text)
    return 0


def _run_component_declaration(args: argparse.Namespace) -> int:
    try:
        contract = load_component_contract(args.manifest)
        artifact = verify_component_artifact(contract, args.manifest.parent)
        text = declaration_for_contract(contract)
    except (ComponentContractError, ComponentDeclarationError, OSError) as exc:
        print(f"Component declaration failed: {exc}", file=sys.stderr)
        return 2
    if args.output is not None:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"Component declaration failed: {exc}", file=sys.stderr)
            return 2
        print(f"Wrote Kosika declarations: {args.output}")
        print(f"Tool: {contract.tool_name} ({contract.operation})")
        print(f"Artifact: {artifact.name} {contract.implementation.sha256}")
    else:
        sys.stdout.write(text)
    return 0


def _run_mcp_declaration(args: argparse.Namespace) -> int:
    """`kosika mcp declaration` writes the typed tools a declared server needs."""

    from .mcp_generator import MCPDeclarationError, declared_server

    try:
        server = declared_server(
            json.loads(args.declaration.read_text(encoding="utf-8"))
        )
        text = server.declarations()
    except (MCPDeclarationError, OSError, ValueError) as exc:
        print(f"MCP declaration failed: {exc}", file=sys.stderr)
        return 2
    if args.output is not None:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"MCP declaration failed: {exc}", file=sys.stderr)
            return 2
        print(f"Wrote Kosika declarations: {args.output}")
        print(f"Server: {server.id} ({len(server.tools)} tool(s))")
    else:
        sys.stdout.write(text)
    return 0


def _outside_settings() -> tuple[tuple[str, ...], Path | None]:
    """The outside agents the owner allowed, and the root they may see."""

    from .outside import load_settings

    return load_settings()


def _capabilities_command(args: argparse.Namespace) -> int:
    """`kosika capabilities` says what a program can reach, or what a brain can
    do, in the one shape `capabilities.py` defines."""

    from .capabilities import CapabilityRegistry, from_mcp, from_tool
    from .checker import check as check_program
    from .system_tools import SYSTEM_PREFIX

    registry = CapabilityRegistry()
    try:
        if args.brain:
            from .brain_skills import load_brain_skills
            from .brains import build_default_brain
            from .knowledge_graph import KnowledgeGraph
            from .memory_tiers import MemoryStack

            brain = build_default_brain()
            # The capability skills join the brain's own bus rather than a
            # second registry, so one table shows everything it can do.
            load_brain_skills(brain.registry, KnowledgeGraph(), MemoryStack())
            registry.extend(brain.capabilities().all())
            subject = "the default brain"
        else:
            if args.source is None:
                print(
                    "Capabilities refused: name a program, or pass --brain",
                    file=sys.stderr,
                )
                return 2
            program = load_program(args.source)
            check_program(program)
            for tool in program.tools:
                # `source system "files"` parses to `system:files`, a kind the
                # language knows. Anything else is an MCP server name, which
                # stays a declaration until a host grants it.
                registry.add(
                    from_tool(tool)
                    if tool.source.startswith(SYSTEM_PREFIX)
                    else from_mcp(tool)
                )
            subject = str(args.source)
    except (ValueError, OSError) as exc:
        print(f"Capabilities failed: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(
            json.dumps(
                {"subject": subject, "capabilities": registry.describe()},
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    print(f"{subject}:")
    for line in registry.table():
        print(line)
    return 0


def _data_command(args: argparse.Namespace) -> int:
    """`kosika data check` validates a data file's rows against its schema line,
    and against the record a program declares when one is named."""

    from .checker import check as check_program
    from .datafile import verify
    from .schema import schema_for_record

    if args.program is not None and not args.record:
        print(
            "Data refused: --program needs --record, the declared record the "
            "rows must fit",
            file=sys.stderr,
        )
        return 2
    schema = None
    if args.program is not None:
        try:
            program = load_program(args.program)
            check_program(program)
            schema = schema_for_record(program, args.record)
        except (ValueError, OSError) as exc:
            print(f"Data refused: {exc}", file=sys.stderr)
            return 2
    report = verify(args.file, schema=schema, record=args.record)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    elif report["ok"]:
        print(f"OK: {args.file} ({report['rows']} rows of {report['record']})")
    else:
        for problem in report["problems"]:
            print(f"Data refused: {problem}", file=sys.stderr)
    return 0 if report["ok"] else 2


def _db_command(args: argparse.Namespace) -> int:
    """`kosika db inspect` says what is in a file; `kosika db init` writes the
    tables a program's stores declare. Neither alters a column silently: a
    table that is there is only read, and a column that disagrees is a refusal
    naming it."""

    from .database import (
        DatabaseError,
        apply_init,
        describe,
        named_file,
        plan_init,
        store_for,
        store_problems,
    )

    try:
        where = named_file(args.file)
        program = load_program(args.from_program) if args.from_program else None
        store = (
            store_for(program, where, Path(args.from_program).resolve().parent)
            if program is not None
            else None
        )
    except (ValueError, OSError) as exc:
        print(f"Database refused: {exc}", file=sys.stderr)
        return 2
    if args.db_command == "init":
        if store is None:
            print(
                "Database refused: --from needs a program that declares a "
                "store, since a store says which tables to write",
                file=sys.stderr,
            )
            return 2
        plan = plan_init(where, store)
        written: list[str] = []
        if not plan.problems:
            try:
                written = apply_init(plan)
            except DatabaseError as exc:
                print(f"Database refused: {exc}", file=sys.stderr)
                return 2
        if args.json:
            print(
                json.dumps(
                    {
                        "database": str(where),
                        "store": store.name,
                        "creates": [
                            {"table": name, "statement": statement}
                            for name, statement in plan.creates
                        ],
                        "keeps": plan.keeps,
                        "problems": plan.problems,
                        "written": written,
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
            return 2 if plan.problems else 0
        print(f"Plan for {where}:")
        for name, statement in plan.creates:
            print(f"  write table {name}: {statement}")
        for name in plan.keeps:
            print(f"  keep table {name}: it is there and agrees")
        for problem in plan.problems:
            print(f"  cannot: {problem}")
        if plan.problems:
            print(
                "Nothing was written: a column that is there is never changed "
                "by this command, so change the column, or the store",
                file=sys.stderr,
            )
            return 2
        if not written:
            print("Nothing to write: every table the store declares is there.")
            return 0
        print(
            f"Wrote {len(written)} table"
            f"{'s' if len(written) != 1 else ''}: {', '.join(written)}"
        )
        return 0
    if not where.is_file():
        print(
            f"Database refused: there is no database at {str(where)!r}",
            file=sys.stderr,
        )
        return 2
    try:
        payload = describe(where)
        problems = store_problems(where, store) if store is not None else []
    except DatabaseError as exc:
        print(f"Database refused: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(
            json.dumps(
                {
                    **payload,
                    "store": (
                        {"name": store.name, "problems": problems}
                        if store is not None
                        else None
                    ),
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 2 if problems else 0
    print(str(where))
    for table in payload["tables"]:
        print(f"  table {table['name']} ({table['rows']} rows)")
        for column in table["columns"]:
            print(
                f"    {column['name']:20} {column['declared']:12} {column['affinity']}"
            )
    if store is None:
        return 0
    if problems:
        print(f"store {store.name}: the database does not agree")
        for problem in problems:
            print(f"  {problem}")
        return 2
    print(f"store {store.name}: the database agrees")
    return 0


def configure_console() -> None:
    """Set how the streams the CLI prints through handle a character.

    A console keeps its own encoding, since its code page is what the person
    at it is reading. A stream that is not a console -- a page, a file, a
    pipe -- is written as UTF-8, so a Greek alpha or a subscript survives
    instead of becoming a question mark, and a character nothing can encode
    is still shown as a stand-in rather than crashing the program.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")  # type: ignore[union-attr]
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def _run_coder(args: argparse.Namespace) -> int:
    """The `coder` command: a session in one folder, then a task or a loop.

    Its imports live here rather than in `main`, which reads and binds
    programs for the other commands: a name bound here would otherwise be a
    local of `main` before it is assigned.
    """

    from .coder_cli import (
        ALL_TOOLS,
        READ_ONLY_TOOLS,
        Coder,
        CoderError,
        log_path,
        model_name,
        repl,
        run_prompt,
        show_plan,
    )
    from .coder_cli import program as coder_program
    from .model import OpenAICompatibleProvider
    from .system_tools import SystemToolError, bind_system_tools

    # A read-only session declares only the tools that look, so there is
    # nothing to approve and nothing to refuse.
    names = READ_ONLY_TOOLS if args.read_only else ALL_TOOLS
    try:
        built = coder_program(names)
        if args.model_fixture is not None:
            provider = _agent_model_fixture(args.model_fixture, model_name())
        elif args.model:
            provider = OpenAICompatibleProvider(
                args.model_url
                or os.environ.get("KOSIKA_MODEL_URL")
                or DEFAULT_LOCAL_MODEL_URL,
                args.model,
                api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
                timeout=args.model_timeout,
            )
        else:
            # No model granted is a session that can still read the folder
            # and answer commands; a task says what is missing.
            provider = None
        tools = bind_system_tools(
            built, folder=args.folder, allow_shell=not args.read_only
        )
    except (CoderError, SystemToolError, OSError, ValueError) as exc:
        print(f"Coder unavailable: {exc}", file=sys.stderr)
        return 2

    def ask_here(request: dict[str, Any]) -> bool:
        if args.yes:
            return True
        for row in show_plan(request):
            print(row)
        print(f"  inside : {Path(args.folder).resolve()}")
        plan = request.get("tool") == "$plan"
        try:
            answer = input(
                "Approve this whole plan? [y/N] "
                if plan
                else "Allow this one action? [y/N] "
            )
        except EOFError:
            return False
        return answer.strip().lower() in ("y", "yes")

    try:
        coder = Coder(
            folder=args.folder,
            provider=provider,
            tools=tools,
            declared=names,
            approve=ask_here,
            write=lambda text: print(text),
            log=None if args.no_log else log_path(args.folder),
        )
    except CoderError as exc:
        print(f"Coder unavailable: {exc}", file=sys.stderr)
        return 2

    if args.serve is not None:
        from .coder_panel import serve as serve_panel

        return serve_panel(coder, port=args.serve, auto=args.yes)

    if args.task:
        finished, said = run_prompt(coder, args.task)
        print(said)
        return 0 if finished else 1

    def read_line() -> str | None:
        try:
            return input("kosika> ")
        except EOFError:
            return None

    # A console's default encoding must not turn an answer into a crash.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")
    indexed = len(coder.index.files) if coder.index is not None else 0
    banner = (
        f"kosika coder: {Path(args.folder).resolve()}\n"
        f"  {indexed} file(s) indexed. Every change and command asks first.\n"
        "  /help for the commands, /quit to leave.\n"
    )
    repl(coder, read=read_line, write=lambda text: print(text), banner=banner)
    return 0


def main() -> int:
    # Tracing, when RESPAN_API_KEY is set, begins before any model is asked
    # anything; without the key this does nothing at all (kosika/tracing.py).
    start_tracing()
    configure_console()
    parser = build_parser()
    from .engines import EngineError, delegate, describe, get, take_engine

    try:
        chosen, argv = take_engine(sys.argv[1:])
    except EngineError as exc:
        print(f"Not run: {exc}", file=sys.stderr)
        return 2
    if chosen is not None and chosen != "python":
        # `--engine go`: the command as written, run by the engine built for
        # it, with the flag taken out so every other argument is its own.
        try:
            return delegate(get(chosen), argv)
        except EngineError as exc:
            print(f"Not run: {exc}", file=sys.stderr)
            return 2
    args = parser.parse_args(argv)
    from .agent import AgentLoopError, ApprovalRecord
    from .checker import check
    from .development import execute_development_json
    from .durable import (
        ApprovalPending,
        ExecutionSession,
        inspect_journal,
        reconcile_journal,
    )

    if args.command == "engines":
        print("\n".join(describe()))
        return 0
    if args.command == "context":
        from .coder_context import brief, build

        if not args.folder.is_dir():
            print(f"Not read: {_no_folder(args.folder)}", file=sys.stderr)
            return 2
        plan = brief(build(args.folder), args.task, budget=args.budget, most=args.files)
        print(
            json.dumps(plan.to_dict(), indent=2) if args.format == "json" else plan.text
        )
        return 0
    if args.command == "edit":
        from .edit import EditError, apply_edit, plan_body_edit, plan_edit
        from .edit import to_text as edit_to_text
        from .file_journal import FileJournal, FileJournalError, default_journal

        try:
            if (
                str(args.path) == "recover"
                and args.lines is None
                and args.body is None
            ):
                report = FileJournal(
                    args.journal or default_journal(Path.cwd())
                ).recover()
                if args.json:
                    print(json.dumps(report.to_dict(), indent=2))
                else:
                    print(report.to_text())
                return 0
            if (args.lines is None) == (args.body is None):
                raise EditError("Give exactly one of --lines or --body")
            if args.text is not None and args.text_file is not None:
                raise EditError("Give --text or --from, not both")
            if args.text is not None:
                replacement = args.text
            elif args.text_file is not None:
                replacement = args.text_file.read_text(encoding="utf-8")
            elif sys.stdin.isatty():
                raise EditError(
                    "Give --text or --from, or pipe the replacement text on standard input"
                )
            else:
                replacement = sys.stdin.read()
            expected = (
                args.expected.read_text(encoding="utf-8")
                if args.expected is not None
                else None
            )
            if args.body is not None:
                preview = plan_body_edit(
                    args.path,
                    args.body,
                    replacement,
                    root=args.root,
                    expected=expected,
                )
            else:
                try:
                    start_text, end_text = args.lines.split(":", 1)
                    start, end = int(start_text), int(end_text)
                except ValueError as exc:
                    raise EditError(
                        "--lines must be START:END, both whole numbers"
                    ) from exc
                preview = plan_edit(
                    args.path,
                    start,
                    end,
                    replacement,
                    root=args.root,
                    expected=expected,
                )
            if args.apply:
                journal = (
                    FileJournal(args.journal)
                    if args.journal is not None
                    else FileJournal.beside(preview.path)
                )
                journal.record(preview)
                apply_edit(preview)
                journal.finish_all()
        except (FileJournalError, EditError, OSError, UnicodeError) as exc:
            print(f"Not edited: {exc}", file=sys.stderr)
            return 2
        if args.json:
            payload = preview.to_dict()
            payload["applied"] = bool(args.apply)
            print(json.dumps(payload, indent=2))
        else:
            print(edit_to_text(preview))
            if args.apply:
                print()
                print(f"Applied {preview.path} lines {preview.start}-{preview.end}")
        return 0
    if args.command == "gate":
        from .coder_gate import as_json, changed_paths, gate

        if not args.root.is_dir():
            print(f"Not checked: {_no_folder(args.root)}", file=sys.stderr)
            return 2
        paths = list(args.paths) or changed_paths(args.root)
        if not paths:
            print(
                "Nothing to check: name the changed paths, or run where git "
                "can say what changed.",
                file=sys.stderr,
            )
            return 2
        verdict = gate(
            args.root, paths, tests=args.test, full=args.full, timeout=args.timeout
        )
        print(as_json(verdict) if args.json else verdict.text())
        return 0 if verdict.ok else 1
    if args.command == "start":
        from .quickstart import default_folder, installed_models, start_plan

        start_arguments, start_lines = start_plan(
            args.folder or default_folder(), installed_models()
        )
        print("\n".join(start_lines))
        if args.port:
            start_arguments += ["--port", str(args.port)]
        if args.no_browser:
            start_arguments.append("--no-browser")
        if args.until_closed:
            start_arguments.append("--until-closed")
        if args.look_after:
            start_arguments += ["--look-after", str(args.look_after)]
        # From here it is an ordinary `kosika studio` with those choices.
        args = parser.parse_args(start_arguments)
    if args.command == "outside":
        from . import outside as outside_agents

        try:
            if args.off:
                outside_agents.save_settings((), None)
            elif args.allow:
                outside_agents.save_settings(args.allow, args.within)
        except outside_agents.OutsideError as exc:
            print(f"Not done: {exc}", file=sys.stderr)
            return 2
        allowed, within = outside_agents.load_settings()
        installed = outside_agents.installed()
        print(
            "Outside agents Kosika knows how to ask: "
            + ", ".join(outside_agents.COMMANDS)
        )
        print("Installed here: " + (", ".join(installed) or "none"))
        if allowed:
            print("Allowed: " + ", ".join(allowed))
            print(f"They are shown only folders inside: {within}")
            print("What they read is sent to the company that runs each of them.")
            print("They work in a copy; nothing changes until you approve it.")
        else:
            print("Allowed: none. No outside agent is ever asked.")
            print("To allow some: kosika outside --allow devin omp --within FOLDER")
        return 0
    if args.command == "pill":
        from .pill import main as pill_main

        if args.folder is not None and not args.folder.is_dir():
            print(f"Not started: {_no_folder(args.folder)}", file=sys.stderr)
            return 2
        return pill_main([str(args.folder)] if args.folder is not None else [])
    if args.command == "desktop":
        from . import native_window
        from .desktop_app import (
            NAME,
            PILL_MODULE,
            PILL_NAME,
            STUDIO_MODULE,
            make_shortcuts,
            remove_shortcuts,
        )

        if args.window:
            # The window itself, now, without putting anything on the Desktop:
            # from here it is an ordinary `kosika studio` that stops when its
            # window closes.
            from .quickstart import default_folder

            folder = args.folder or default_folder()
            if not folder.is_dir():
                print(f"Not done: {_no_folder(folder)}", file=sys.stderr)
                return 2
            if not native_window.available():
                print(
                    "No window on this computer: it has no WebView2, so Studio "
                    "opens in the browser instead. Try: kosika studio",
                    file=sys.stderr,
                )
                return 2
            arguments = ["studio", str(folder), "--until-closed", "--virtual-router"]
            if args.self_test:
                arguments += ["--look-after", str(args.self_test)]
            # From here it is an ordinary `kosika studio`, in a process of its
            # own: the window outlives this command's argument parsing, and a
            # window owns the main thread.
            return subprocess.run(  # noqa: S603 - this interpreter, running Kosika
                [sys.executable, "-m", "kosika.cli", *arguments], check=False
            ).returncode

        app_name = PILL_NAME if args.kosi else NAME
        try:
            if args.remove:
                gone = remove_shortcuts(app_name)
                print(
                    "Removed:\n  " + "\n  ".join(str(path) for path in gone)
                    if gone
                    else f"There was no {app_name} shortcut to remove."
                )
                return 0
            if args.folder is not None and not args.folder.is_dir():
                print(f"Not done: {_no_folder(args.folder)}", file=sys.stderr)
                return 2
            shortcuts = make_shortcuts(
                args.folder, app_name, PILL_MODULE if args.kosi else STUDIO_MODULE
            )
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"Not done: {exc}", file=sys.stderr)
            return 2
        print(f"{app_name} is now an app on this computer:")
        for path in shortcuts:
            print(f"  {path}")
        if args.kosi:
            print("Open it and a small pill appears at the bottom of the screen.")
            print("Click it or press Ctrl+Alt+K to ask. Right-click to quit.")
            print("To take it away again: kosika desktop --kosi --remove")
        else:
            print("Open it like any other app. It starts with nothing granted;")
            print("choose a folder inside Studio, on the Permissions page.")
            print("To take it away again: kosika desktop --remove")
        return 0
    if args.command == "development":
        try:
            request_source = (
                sys.stdin.read()
                if args.request == "-"
                else Path(args.request).read_text(encoding="utf-8")
            )
            response = execute_development_json(request_source)
        except OSError as exc:
            print(f"Development request failed: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(response, indent=2, sort_keys=True))
        return 0 if response["ok"] else 2

    if args.command == "new":
        from .starter import StarterError, create_starter

        try:
            created = create_starter(args.directory, args.kind)
        except (StarterError, OSError) as exc:
            print(f"Could not create the project: {exc}", file=sys.stderr)
            return 2
        print(f"Created a starter project in {args.directory}:")
        for path in created:
            print(f"  {path.name}")
        if args.kind != "hello":
            print(
                "Next:\n"
                f"  cd {args.directory}\n"
                "  kosika test main.kos\n"
                "Then read README.md for how to run it on a model."
            )
            return 0
        print(
            "Next:\n"
            f"  cd {args.directory}\n"
            "  kosika run main.kos --input input.json --model-fixture responses.json"
        )
        return 0

    if args.command == "spec-eval":
        from .spec_benchmark import (
            SpecBenchmarkError,
            TaskResult,
            command_solver,
            load_tasks,
            model_solver,
            reference_solver,
            run_benchmark,
        )
        from .spec_benchmark import to_text as spec_to_text

        try:
            spec_tasks = load_tasks(args.tasks)
            if args.task:
                unknown_tasks = sorted(
                    set(args.task) - {item.id for item in spec_tasks}
                )
                if unknown_tasks:
                    raise SpecBenchmarkError(
                        f"Unknown task id(s): {', '.join(unknown_tasks)}"
                    )
                spec_tasks = [item for item in spec_tasks if item.id in args.task]
            if args.limit is not None:
                if args.limit < 1:
                    raise SpecBenchmarkError("--limit must be at least 1")
                spec_tasks = spec_tasks[: args.limit]
            if args.solver == "model":
                if not args.base_url or not args.model:
                    raise SpecBenchmarkError(
                        "--solver model requires --base-url and --model"
                    )
                spec_solver = model_solver(
                    OpenAICompatibleProvider(
                        args.base_url,
                        args.model,
                        api_key=os.environ.get("KOSIKA_MODEL_API_KEY"),
                        timeout=args.timeout,
                        think=False,
                        protocol=args.protocol,
                    ),
                    args.guide.read_text(encoding="utf-8"),
                    model=args.model,
                    max_output_tokens=args.max_tokens,
                )
            elif args.solver == "command":
                if not args.solver_command:
                    raise SpecBenchmarkError(
                        "--solver command requires --solver-command PROGRAM [ARGS]"
                    )
                spec_solver = command_solver(
                    args.solver_command,
                    args.guide.read_text(encoding="utf-8"),
                    timeout=args.timeout,
                )
            else:
                spec_solver = reference_solver(args.reference_dir)

            def spec_progress(result: TaskResult) -> None:
                state = (
                    "first try"
                    if result.first_try
                    else "passed"
                    if result.passed
                    else f"failed ({result.attempts[-1].verdict.stage})"
                )
                print(f"{result.id}: {state}", file=sys.stderr, flush=True)

            spec_report = run_benchmark(
                spec_tasks,
                spec_solver,
                max_attempts=args.attempts,
                progress=spec_progress,
            )
        except (SpecBenchmarkError, OSError, ValueError) as exc:
            print(f"Spec evaluation failed safely: {exc}", file=sys.stderr)
            return 2
        spec_json = json.dumps(spec_report, indent=2, sort_keys=True)
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(spec_json + "\n", encoding="utf-8")
        print(spec_json if args.format == "json" else spec_to_text(spec_report))
        return 0 if spec_report["passed"] == spec_report["tasks"] else 1

    if args.command == "compare-python":
        from .comparison import ComparisonError, compare
        from .comparison import to_text as comparison_to_text

        try:
            comparison = compare(args.tasks)
        except (ComparisonError, OSError) as exc:
            print(f"Comparison failed safely: {exc}", file=sys.stderr)
            return 2
        print(
            json.dumps(comparison, indent=2, sort_keys=True)
            if args.format == "json"
            else comparison_to_text(comparison)
        )
        return 0

    if args.command == "develop":
        from . import develop as swarm

        if args.land:
            try:
                done = swarm.land(
                    args.root, args.land, gate=(args.gates[0] if args.gates else None)
                )
            except swarm.DevelopError as trouble:
                print(f"Develop stopped: {trouble}", file=sys.stderr)
                return 2
            print(f"landed and committed: {done['patch']}")
            return 0
        if args.plan:
            found = swarm.plan(args.root, args.board)
            if args.format == "json":
                print(json.dumps(found, indent=2, sort_keys=True))
                return 0
            print(f"{found['tasks']} task(s) on the board: {found['by_status']}")
            for next_one in found["next"]:
                print(f"  {next_one['kind']:<14} {next_one['id']}  {next_one['title']}")
            print(f"  board: {found['board']}")
            return 0
        try:
            summary = swarm.develop(
                args.root,
                agents=args.agents,
                limit=args.tasks,
                seconds=(args.for_minutes * 60) if args.for_minutes else None,
                model=args.model,
                base_url=args.base_url,
                protocol=args.protocol,
                gates=list(args.gates),
                kinds=list(args.kinds or []),
                land_kept=bool(args.auto_land),
                gate=(args.gates[0] if args.auto_land and args.gates else ""),
                board_path=args.board,
            )
        except swarm.DevelopError as trouble:
            print(f"Develop stopped: {trouble}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(json.dumps(summary, indent=2, sort_keys=True))
            return 0
        print(
            f"\nkept {len(summary['green'])}  stopped {len(summary['red'])}  "
            f"in {summary['attempts']} attempt(s)"
        )
        if summary["green"]:
            print("Green patches are waiting beside the board; nothing was committed.")
        print(f"board: {summary['board']}")
        return 0

    if args.command in ("do", "teach"):
        from . import doing

        kept = doing.home()
        recipes = doing.Recipes(kept / "recipes.jsonl")
        if args.command == "do" and args.learned:
            taught = recipes.all()
            if not taught:
                print("Kosika has not been shown anything on this desktop yet.")
            for recipe in taught:
                tried = (
                    f"{recipe.used} worked, {recipe.broken} stopped"
                    if recipe.used or recipe.broken
                    else "not tried yet"
                )
                print(f"{recipe.request}  ({recipe.learned}; {tried})")
                for step in recipe.steps:
                    print(f"    {step.text()}")
            return 0
        if args.command == "do" and not args.request:
            print(
                'Say what to do: kosika do "say hello in notepad"  '
                "(or kosika do --learned to see what it knows)"
            )
            return 2
        if args.command == "do" and args.forget:
            forgotten = recipes.forget(args.request)
            print(f"forgot {forgotten} for {args.request!r}")
            return 0
        if args.command == "do" and args.steps:
            known = recipes.best(args.request)
            if known is None:
                print(f"Kosika has not been shown {args.request!r} on this desktop.")
                return 2
            for step in known.steps:
                print(f"  {step.text()}")
            return 0
        if args.command == "teach" and not args.steps:
            print(
                'Show it with steps: kosika teach "say hello" '
                '--step "open notepad" --step "type-into notepad hello"'
            )
            return 2
        folder = Path(args.folder) if args.folder else kept / "work"
        hands = doing.Hands(agent=args.agent, folder=folder)
        try:
            if args.command == "teach":
                shown = [doing.parse(line) for line in args.steps]
                made = doing.teach(
                    args.request,
                    shown,
                    hands=hands,
                    recipes=recipes,
                    trace=kept / "trace.jsonl",
                )
                print(
                    f"Kosika can do {args.request!r} now, in {len(made.steps)} steps."
                )
            else:
                doing.do(
                    args.request,
                    hands=hands,
                    recipes=recipes,
                    trace=kept / "trace.jsonl",
                )
        except doing.NotLearned as trouble:
            print(trouble)
            return 2
        except (doing.Refused, FileNotFoundError) as trouble:
            print(trouble)
            return 1
        return 0

    if args.command == "swarm":
        from .approval_ledger import ApprovalLedger
        from .checker import CheckError
        from .swarm import (
            SwarmApproval,
            SwarmRunError,
            run_swarm,
            swarm_plan_hash,
        )

        try:
            program = load_program(args.source)
            swarm_hash = swarm_plan_hash(program, args.swarm)
            if args.plan:
                declared_swarm = next(
                    item for item in program.swarms if item.name == args.swarm
                )
                plan_payload = {
                    "swarm": declared_swarm.name,
                    "workflow": declared_swarm.workflow,
                    "agents": list(declared_swarm.agents),
                    "max_rounds": declared_swarm.max_rounds,
                    "approval_required": declared_swarm.approval_required,
                    "plan_hash": swarm_hash,
                    "notice": (
                        "Approving this hash authorizes exactly one run of this "
                        "swarm against this checked program. No swarm executes "
                        "until an approval naming this hash is supplied."
                    ),
                }
                print(json.dumps(plan_payload, indent=2, sort_keys=True))
                return 0

            missing = [
                name
                for name, value in (
                    ("--approved-by", args.approved_by),
                    ("--plan-hash", args.plan_hash),
                    ("--approval-ledger", args.approval_ledger),
                )
                if not value
            ]
            if missing:
                raise SwarmRunError(
                    "running a swarm requires "
                    + ", ".join(missing)
                    + f"; review the plan first with --plan (hash {swarm_hash})"
                )
            approval = SwarmApproval(
                plan_hash=args.plan_hash,
                approved_by=args.approved_by,
                reason=args.reason,
            )
            if bool(args.mcp_server) != bool(args.mcp_manifest):
                raise SwarmRunError("--mcp-server and --mcp-manifest are used together")
            if args.tool_fixture is not None and args.mcp_server is not None:
                raise SwarmRunError("Use either --tool-fixture or --mcp-server")
            swarm_tool_bindings: dict[str, Any] | None = None
            if args.tool_fixture is not None:
                swarm_tool_fixture = _agent_tool_fixture(args.tool_fixture)

                def swarm_fixture_tool(
                    declaration: ToolDecl, _arguments: dict[str, Any]
                ) -> Any:
                    return _agent_tool_fixture_result(swarm_tool_fixture, declaration)

                swarm_tool_bindings = {
                    tool.name: swarm_fixture_tool
                    for tool in program.tools
                    if tool.name in swarm_tool_fixture
                    or tool.operation in swarm_tool_fixture
                }
            swarm_mcp_commands: dict[str, Sequence[str]] | None = (
                {args.mcp_source: [sys.executable, str(args.mcp_server)]}
                if args.mcp_server is not None
                else None
            )
            swarm_manifest = (
                load_manifest(args.mcp_manifest)
                if args.mcp_manifest is not None
                else None
            )
            args.model_binding = None
            swarm_models = _workflow_model_bindings(args, program)
            outcome = run_swarm(
                program,
                args.swarm,
                approval=approval,
                ledger=ApprovalLedger(args.approval_ledger),
                mcp_commands=swarm_mcp_commands,
                manifest=swarm_manifest,
                model_bindings=swarm_models or None,
                tool_bindings=swarm_tool_bindings,
                inputs=json.loads(args.input.read_text(encoding="utf-8"))
                if args.input is not None
                else None,
            )
            if args.format == "json":
                print(json.dumps(outcome.to_dict(), indent=2, sort_keys=True))
            else:
                print(
                    f"swarm       : {outcome.swarm}\n"
                    f"workflow    : {outcome.workflow}\n"
                    f"agents      : {', '.join(outcome.agents)}\n"
                    f"rounds      : {len(outcome.rounds)} of at most "
                    f"{outcome.max_rounds}\n"
                    f"terminated  : {outcome.terminated_by}\n"
                    f"approved by : {outcome.approved_by}\n"
                    f"plan hash   : {outcome.plan_hash}\n"
                    f"counts      : {json.dumps(outcome.counts, sort_keys=True)}\n"
                    f"digest      : {outcome.digest}\n"
                    f"result      : {json.dumps(outcome.result, sort_keys=True)}"
                )
            if args.output is not None:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(
                    json.dumps(outcome.to_dict(), indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
        except (
            SwarmRunError,
            AgentLoopError,
            CheckError,
            OSError,
            ValueError,
        ) as exc:
            print(f"Swarm run failed safely: {exc}", file=sys.stderr)
            return 2
        return 0

    if args.command == "project":
        try:
            report = analyze_python_project(args.root)
            rendered = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
            if args.output is not None:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(rendered + "\n", encoding="utf-8")
                print(f"Project analysis written: {args.output}")
                print(json.dumps(report["summary"], sort_keys=True))
            else:
                print(rendered)
            return 0
        except (OSError, ProjectAnalysisError, ValueError) as exc:
            print(f"Project analysis failed safely: {exc}", file=sys.stderr)
            return 2
    if args.command == "network":
        try:
            if args.network_command == "init":
                network_manifest = new_network_manifest(args.id, args.name)
                write_network_manifest(network_manifest, args.path)
                print(f"Initialized network manifest: {args.path}")
                return 0
            if args.network_command == "validate":
                network_manifest = load_network_manifest(args.path)
                print(f"Valid network manifest: {args.path}")
                print(
                    f"Network {network_manifest.network_id} has "
                    f"{len(network_manifest.nodes)} node(s), "
                    f"{len(network_manifest.links)} link(s), "
                    f"{len(network_manifest.modules)} module(s), "
                    f"and {len(network_manifest.memory_graphs)} memory graph(s)"
                )
                return 0
            if args.network_command == "show":
                print(render_network(load_network_manifest(args.path), args.format))
                return 0
            directory = NetworkDirectory.load(args.directory, recursive=args.recursive)
            print(render_directory(directory, args.format))
            return 0
        except (OSError, ValueError) as exc:
            print(f"Network failed: {exc}", file=sys.stderr)
            return 2
    if args.command == "analyze":
        try:
            analysis = analyze_source_file(args.source)
            if args.format == "json":
                print(json.dumps(analysis, indent=2, sort_keys=True))
            else:
                print(
                    f"{analysis['language'].title()} structure: {analysis['source']['path']} "
                    f"({analysis['source']['sha256'][:12]})"
                )
                print(
                    f"Support: {analysis['support_level']}; "
                    f"{len(analysis['symbols'])} symbol(s), "
                    f"{len(analysis['imports'])} import(s), "
                    f"{len(analysis['observed_effects'])} obvious effect(s) observed"
                )
                for symbol in analysis["symbols"]:
                    print(
                        f"- {symbol['kind']} {symbol['qualified_name']} "
                        f"({symbol['start_line']}-{symbol['end_line']})"
                    )
                if analysis.get("uncertainties"):
                    print("Uncertainties reported during scanning:")
                    for item in analysis["uncertainties"]:
                        print(f"- line {item['line']}: {item['reason']}")
                print(
                    "Limitations: syntax-backed structure only; no execution or full semantic analysis."
                )
            return 0
        except (OSError, ValueError) as exc:
            print(f"Source analysis failed safely: {exc}", file=sys.stderr)
            return 2
    if args.command == "sourcemap":
        try:
            report = build_source_map(args.root)
            if args.format == "json":
                print(json.dumps(report, indent=2, sort_keys=True))
            elif args.format == "mermaid":
                print(render_source_map_mermaid(report))
            else:
                print(render_source_map_text(report))
            if args.output is not None:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(
                    json.dumps(report, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                print(f"Source map written: {args.output}", file=sys.stderr)
            return 0
        except (OSError, SourceMapError, ValueError) as exc:
            print(f"Source map failed safely: {exc}", file=sys.stderr)
            return 2
    if args.command == "skills":
        try:
            catalog = SkillCatalog.from_directories(args.skill_dir)
            selection = None
            if args.task is not None:
                selection = SkillRouter(catalog).select(
                    args.task,
                    explicit=tuple(args.skill),
                    policy=args.policy,
                    max_skills=args.max_skills,
                )
            payload: dict[str, Any] = {
                "skills": [skill.manifest() for skill in catalog],
            }
            if selection is not None:
                payload["selection"] = {
                    "policy": selection.policy,
                    "selected": list(selection.plan_entries),
                    "reasons": dict(selection.reasons),
                    "scores": dict(selection.scores),
                }
            if args.format == "json":
                print(json.dumps(payload, indent=2, sort_keys=True))
            else:
                for skill in payload["skills"]:
                    print(f"- {skill['id']} v{skill['version']}: {skill['summary']}")
                if selection is not None:
                    print("Selected:")
                    for skill_id in selection.ids:
                        reason = dict(selection.reasons).get(skill_id, "selected")
                        print(f"- {skill_id}: {reason}")
            return 0
        except (SkillCatalogError, SkillRoutingError) as exc:
            print(f"Skill selection failed safely: {exc}", file=sys.stderr)
            return 2
    if args.command == "vmos":
        from .virtual_os import DEFAULT_ROOT, VirtualOS, VirtualOSError, measure

        root = getattr(args, "root", None)
        kernel = VirtualOS(root if root is not None else DEFAULT_ROOT)
        try:
            if args.vmos_command in {
                "import-kosika",
                "sample-kosika",
                "rollback-kosika",
                "list-kosika",
            }:
                from .model_artifacts import KosikaArtifactStore

                artifact_store = KosikaArtifactStore(kernel.root)
                if args.vmos_command == "import-kosika":
                    imported_digest = artifact_store.register(
                        args.name, args.artifact, args.source
                    )
                    artifact_output = {"name": args.name, "digest": imported_digest}
                elif args.vmos_command == "sample-kosika":
                    artifact_output = artifact_store.sample(
                        args.name, args.prefix, args.tokens
                    )
                elif args.vmos_command == "rollback-kosika":
                    artifact_store.activate(args.name, args.digest)
                    artifact_output = {"name": args.name, "digest": args.digest}
                else:
                    artifact_models, artifact_problems = artifact_store.inventory()
                    artifact_output = {
                        "models": artifact_models,
                        "problem_count": artifact_problems,
                    }
                print(json.dumps(artifact_output, indent=2, sort_keys=True))
                return 2 if artifact_output.get("problem_count", 0) else 0
            if args.vmos_command == "config":
                if args.tail_spread is not None:
                    spread = kernel.set_tail_spread(args.tail_spread)
                    print(
                        f"tail spread guardrail set to {spread:g}x in "
                        f"{kernel.root / 'registry.json'}"
                    )
                else:
                    print(f"tail spread guardrail: {kernel.default_tail_spread():g}x")
                return 0
            if args.vmos_command == "register":
                guards = [
                    args.lexical,
                    args.weights is not None,
                    args.model is not None,
                ]
                if sum(guards) != 1:
                    print(
                        "give exactly one of --weights, --lexical, or --model",
                        file=sys.stderr,
                    )
                    return 2
                kind = (
                    "lexical"
                    if args.lexical
                    else ("provider" if args.model is not None else "ranker")
                )
                card = kernel.register(
                    name=args.name,
                    kind=kind,
                    capabilities=args.capability or ["retrieve"],
                    tools=args.tool,
                    weights=(None if kind != "ranker" else args.weights),
                    model=args.model,
                    endpoint=args.endpoint,
                    protocol=args.protocol,
                    key_env=args.key_env,
                    latency_ms=args.latency_ms,
                    accuracy=args.accuracy,
                    examples=args.examples,
                    note=args.note,
                    replace=args.replace,
                )
                if args.json:
                    print(json.dumps(card.as_dict(), indent=2, sort_keys=True))
                else:
                    print(f"registered {card.summary()}")
                    print(
                        "card " + str(kernel.root / "models" / f"{card.name}.card.json")
                    )
                return 0
            if args.vmos_command == "adapt":
                from .training import TrainingConfig

                adaptation = kernel.adapt(
                    args.profile,
                    args.name,
                    args.capability or ["retrieve"],
                    args.tool,
                    holdout=args.holdout,
                    min_accuracy=args.min_accuracy,
                    min_train_examples=args.min_train_examples,
                    config=TrainingConfig(
                        epochs=args.epochs,
                        batch_size=args.batch_size,
                        learning_rate=args.learning_rate,
                        hidden=args.hidden,
                        feature_dim=args.feature_dim,
                        negative_ratio=args.negatives,
                        seed=args.seed,
                    ),
                    note=args.note,
                )
                if args.json:
                    print(
                        json.dumps(
                            {
                                "name": adaptation.name,
                                "passed": adaptation.passed,
                                "threshold": adaptation.threshold,
                                "accuracy": adaptation.accuracy,
                                "lexical_accuracy": adaptation.lexical_accuracy,
                                "held_out_examples": adaptation.held_out_examples,
                                "trained_examples": adaptation.trained_examples,
                                "training_pairs": adaptation.training_pairs,
                                "latency_ms": adaptation.latency_ms,
                                "model": (
                                    adaptation.card.as_dict()
                                    if adaptation.card is not None
                                    else None
                                ),
                            },
                            indent=2,
                            sort_keys=True,
                        )
                    )
                elif adaptation.passed:
                    print(
                        f"adapted {adaptation.name}: {adaptation.training_pairs} "
                        f"pairs from {adaptation.trained_examples} examples"
                    )
                    print(
                        f"held-out accuracy {adaptation.accuracy:.2f} over "
                        f"{adaptation.held_out_examples} examples; lexical "
                        f"{adaptation.lexical_accuracy:.2f}; lift "
                        f"{adaptation.accuracy - adaptation.lexical_accuracy:+.2f}"
                    )
                    if adaptation.latency_ms is not None:
                        print(
                            f"measured {adaptation.latency_ms:.2f} ms/question "
                            "on this machine"
                        )
                    assert adaptation.card is not None
                    print(
                        f"registered {adaptation.card.summary()} "
                        f"(sha256 {(adaptation.card.digest or '')[:16]})"
                    )
                else:
                    print(
                        f"adaptation refused: held-out accuracy "
                        f"{adaptation.accuracy:.2f} is below "
                        f"{adaptation.threshold:.2f}"
                    )
                    print("nothing registered: whatever answered before still answers")
                return 0 if adaptation.passed else 1
            if args.vmos_command == "resolve":
                decision = kernel.resolve(
                    args.capability,
                    args.tool,
                    args.prefer,
                    args.tail_spread,
                    require_calm=args.require_calm,
                )
                recorded = (
                    kernel.record(decision, args.capability, args.tool, args.prefer)
                    if args.record
                    else None
                )
                if args.json:
                    print(
                        json.dumps(
                            {
                                "capability": args.capability,
                                "tools": args.tool,
                                "prefer": args.prefer,
                                "model": decision.card.as_dict(),
                                "reason": decision.reason,
                                "warnings": list(decision.warnings),
                                "alternatives": list(decision.alternatives),
                                "recorded": (
                                    None if recorded is None else str(recorded)
                                ),
                            },
                            indent=2,
                            sort_keys=True,
                        )
                    )
                else:
                    print(
                        f"{decision.card.summary()} for {args.capability}: "
                        f"{decision.reason}"
                    )
                    for warning in decision.warnings:
                        print(f"warn: {warning}", file=sys.stderr)
                    if decision.card.weights is not None:
                        print(
                            f"weights {kernel.root / decision.card.weights} "
                            f"(sha256 {(decision.card.digest or '')[:16]})"
                        )
                    others = [
                        name
                        for name in decision.alternatives
                        if name != decision.card.name
                    ]
                    if others:
                        print("also qualified: " + ", ".join(others))
                    if recorded is not None:
                        print(f"recorded the decision in {recorded}")
                return 0
            if args.vmos_command == "call":
                if (args.name is None) == (args.capability is None):
                    print(
                        "give exactly one of --name or --capability",
                        file=sys.stderr,
                    )
                    return 2
                warnings: tuple[str, ...] = ()
                if args.name is not None:
                    cards, problems = kernel.scan()
                    if problems:
                        raise VirtualOSError(
                            "registry has unusable cards: " + "; ".join(problems)
                        )
                    matching = [item for item in cards if item.name == args.name]
                    if not matching:
                        raise VirtualOSError(
                            f"no card named {args.name!r} is registered"
                        )
                    card = matching[0]
                else:
                    decision = kernel.resolve(
                        args.capability,
                        args.tool,
                        args.prefer,
                        args.tail_spread,
                        require_calm=args.require_calm,
                    )
                    card = decision.card
                    warnings = decision.warnings
                answer = kernel.answer(
                    card,
                    args.prompt,
                    timeout=args.timeout,
                    record=args.record,
                )
                if args.json:
                    print(
                        json.dumps(
                            {
                                "model": card.name,
                                "provider_model": card.model,
                                "latency_ms": answer.latency_ms,
                                "text": answer.text,
                            },
                            indent=2,
                            sort_keys=True,
                        )
                    )
                else:
                    print(answer.text)
                    print(
                        f"-- {card.name} ({card.model}) answered in "
                        f"{answer.latency_ms:.2f} ms"
                    )
                for warning in warnings:
                    print(f"warn: {warning}", file=sys.stderr)
                return 0
            if args.vmos_command == "score":
                from .virtual_model import VirtualModelProvider, _NoopProvider

                specialist = VirtualModelProvider(_NoopProvider(), args.profile)
                scored = kernel.score(
                    args.name,
                    [(example.task, example.answer) for example in specialist.examples],
                    timeout=args.timeout,
                    limit=args.limit,
                )
                if args.json:
                    print(
                        json.dumps(
                            {
                                "name": scored.name,
                                "provider_model": scored.card.model,
                                "examples": scored.examples,
                                "accuracy": scored.accuracy,
                                "recalls": list(scored.recalls),
                                "latency_ms": scored.latency_ms,
                                "model": scored.card.as_dict(),
                            },
                            indent=2,
                            sort_keys=True,
                        )
                    )
                else:
                    print(
                        f"{scored.name} said {scored.accuracy:.2f} of the "
                        f"verified answers' words, over {scored.examples} "
                        f"question(s), at {scored.latency_ms:.2f} ms/answer"
                    )
                    print(f"kept the measurement on the card: {scored.card.summary()}")
                if args.min_accuracy is not None and (
                    scored.accuracy < args.min_accuracy
                ):
                    print(
                        f"below the gate: {scored.accuracy:.2f} < "
                        f"{args.min_accuracy:.2f}; the measurement was still "
                        "recorded",
                        file=sys.stderr,
                    )
                    return 1
                return 0
            if args.vmos_command == "bench":
                if (args.profile is None) == (args.card is None):
                    print("give exactly one of PROFILE or --card", file=sys.stderr)
                    return 2
                if args.card is not None:
                    answer, measured = kernel.probe(
                        args.card, args.prompt, timeout=args.timeout
                    )
                    if args.json:
                        print(
                            json.dumps(
                                {
                                    "card": measured.as_dict(),
                                    "latency_ms": answer.latency_ms,
                                    "answer_chars": len(answer.text),
                                },
                                indent=2,
                                sort_keys=True,
                            )
                        )
                    else:
                        print(
                            f"{measured.name} answered in "
                            f"{answer.latency_ms:.2f} ms "
                            f"({len(answer.text)} characters)"
                        )
                        print(f"kept the measurement on the card: {measured.summary()}")
                    return 0
                found = measure(args.profile, args.samples)
                if args.json:
                    print(json.dumps(found, indent=2, sort_keys=True))
                else:
                    print(
                        f"{found['passages']} passages, {found['queries']} "
                        f"questions, median of {found['samples']} rounds"
                    )
                    print(
                        f"lexical ranking {found['lexical_ms']:.2f} ms/question "
                        "on this machine"
                    )
                    if found["ranker_ms"] is not None:
                        print(
                            f"trained ranker {found['ranker_ms']:.2f} "
                            "ms/question on this machine"
                        )
                    else:
                        print(
                            "no trained ranker in this profile: lexical only; "
                            "run `kosika vmos adapt` to give it one"
                        )
                return 0
            cards, problems = kernel.scan()
            tail_spread = kernel.default_tail_spread()
            trips = kernel.guardrail_trips()
        except (OSError, TypeError, ValueError, RuntimeError) as exc:
            print(f"vmos failed safely: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(
                json.dumps(
                    {
                        "root": str(kernel.root),
                        "tail_spread": tail_spread,
                        "guardrail_trips": trips,
                        "models": [card.as_dict() for card in cards],
                        "problems": list(problems),
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            print(f"tail spread guardrail: {tail_spread:g}x")
            for card in cards:
                line = f"{card.summary()}  {', '.join(card.capabilities)}"
                if card.tools:
                    line += f"  tools: {', '.join(card.tools)}"
                trip = trips.get(card.name)
                if trip is not None:
                    line += f"  tail trips: {trip['count']}"
                    if trip["last_spread"] is not None:
                        line += f" (last {trip['last_spread']:.1f}x)"
                print(line)
            if not cards:
                print(
                    f"no virtual models in {kernel.root}: run "
                    "`kosika vmos adapt` to make one"
                )
            for problem in problems:
                print(f"unusable: {problem}", file=sys.stderr)
        return 2 if problems else 0

    if args.command == "train":
        from .training import (
            TrainingConfig,
            build_training_set,
            evaluate_lexical,
            evaluate_ranker,
            split_training_set,
        )
        from .training import train_ranker as train_ranker_model

        try:
            config = TrainingConfig(
                epochs=args.epochs,
                batch_size=args.batch_size,
                learning_rate=args.learning_rate,
                hidden=args.hidden,
                feature_dim=args.feature_dim,
                negative_ratio=args.negatives,
                seed=args.seed,
            )
            training = build_training_set(args.profile, config)
        except (OSError, TypeError, ValueError) as exc:
            print(f"Training failed safely: {exc}", file=sys.stderr)
            return 2
        if args.train_command == "eval":
            if not 0.0 <= args.min_accuracy <= 1.0:
                print("--min-accuracy must be from 0 to 1", file=sys.stderr)
                return 2
            try:
                fit, held_out = split_training_set(
                    training,
                    args.holdout,
                    config.seed,
                    args.min_train_examples,
                )
                model = train_ranker_model(fit, config)
                held_out_scores = evaluate_ranker(model, held_out.pairs)
                lexical = evaluate_lexical(held_out.pairs)
            except (OSError, TypeError, ValueError) as exc:
                print(f"Evaluation failed safely: {exc}", file=sys.stderr)
                return 2
            passed = held_out_scores["accuracy"] >= args.min_accuracy
            written = (
                model.save(args.output) if passed and args.output is not None else None
            )
            if args.json:
                print(
                    json.dumps(
                        {
                            "gate": "pass" if passed else "fail",
                            "threshold": args.min_accuracy,
                            "min_train_examples": args.min_train_examples,
                            "held_out_examples": len(
                                {pair.example for pair in held_out.pairs}
                            ),
                            "trained_examples": len(
                                {pair.example for pair in fit.pairs}
                            ),
                            "training_pairs": len(fit.pairs),
                            "held_out": held_out_scores,
                            "lexical": lexical,
                            "lift": held_out_scores["accuracy"] - lexical["accuracy"],
                            "model": model.summary() if written is not None else None,
                            "written": str(written) if written is not None else None,
                        },
                        indent=2,
                        sort_keys=True,
                    )
                )
                return 0 if passed else 1
            print(
                f"held out {len({pair.example for pair in held_out.pairs})} of "
                f"{len({pair.example for pair in training.pairs})} verified examples"
            )
            print(
                f"trained on {len(fit.pairs)} pairs "
                f"({fit.positives} cited, {fit.negatives} uncited)"
            )
            print(
                f"held-out accuracy {held_out_scores['accuracy']:.2f} over "
                f"{int(held_out_scores['pairs'])} pairs "
                f"(cited {held_out_scores['mean_positive']:.2f}, "
                f"uncited {held_out_scores['mean_negative']:.2f})"
            )
            print(
                f"lexical baseline {lexical['accuracy']:.2f} on the same pairs; "
                f"trained lift {held_out_scores['accuracy'] - lexical['accuracy']:+.2f}"
            )
            if passed:
                print(f"threshold {args.min_accuracy:.2f}: gate passes")
            else:
                print(
                    f"threshold {args.min_accuracy:.2f}: gate fails "
                    f"({held_out_scores['accuracy']:.2f} is below it)"
                )
            if written is not None:
                print(f"wrote {written} (sha256 {model.identity()[:16]})")
            elif passed:
                print("nothing written: give --output to keep this checkpoint")
            else:
                print("nothing written: a checkpoint that misses the gate is not kept")
            return 0 if passed else 1
        try:
            model = train_ranker_model(training, config)
            written = model.save(args.output)
        except (OSError, TypeError, ValueError) as exc:
            print(f"Training failed safely: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(model.summary(), indent=2, sort_keys=True))
            return 0
        pairs = int(model.metrics["pairs"])
        positives = int(model.metrics["positives"])
        negatives = int(model.metrics["negatives"])
        print(
            f"trained {model.name}: {pairs} pairs "
            f"({positives} cited, {negatives} uncited)"
        )
        print(
            f"  loss {model.metrics['initial_loss']:.4f} -> {model.metrics['loss']:.4f}"
        )
        print(
            f"  accuracy {model.metrics['accuracy']:.2f} "
            f"(cited {model.metrics['mean_positive']:.2f}, "
            f"uncited {model.metrics['mean_negative']:.2f})"
        )
        print(f"wrote {written} (sha256 {model.identity()[:16]})")
        print(f'use it by adding "ranker": {json.dumps(written.name)} to the profile')
        return 0
    if args.command == "virtual-model":
        if args.virtual_model_command == "serve":
            return _virtual_serve(args)
        if args.virtual_model_command == "usage":
            return _virtual_usage(args)
        if args.virtual_model_command == "eval":
            from .virtual_eval import compare as compare_evals
            from .virtual_eval import qualify as qualify_evals
            from .virtual_eval import record_eval, render_text
            from .virtual_eval import score as score_virtual_model

            if args.min_right is not None and not 0.0 <= args.min_right <= 1.0:
                print("--min-right must be from 0 to 1", file=sys.stderr)
                return 2
            try:
                scores = score_virtual_model(args.results, profile=args.profile)
            except (OSError, TypeError, ValueError) as exc:
                print(f"Evaluation not read: {exc}", file=sys.stderr)
                return 2
            ok, reasons = qualify_evals(
                scores,
                min_right=args.min_right,
                require_no_wrong=not args.allow_wrong,
            )
            changes: list[str] = []
            if args.record:
                try:
                    previous = record_eval(args.state, scores)
                except (OSError, TypeError, ValueError) as exc:
                    print(f"Evaluation not recorded: {exc}", file=sys.stderr)
                    return 2
                if previous is not None:
                    changes = compare_evals(previous, scores)
            if args.json:
                payload = scores.as_dict()
                payload["qualified"] = ok
                payload["reasons"] = reasons
                payload["changes"] = changes
                print(json.dumps(payload, indent=2, ensure_ascii=False))
            else:
                print(render_text(scores, reasons=[] if ok else reasons))
                if changes:
                    print("changed since the last evaluation of this combination:")
                    for change in changes:
                        print(f"  {change}")
                if args.record:
                    print(f"recorded in {args.state.as_posix()}")
                print("qualifies: yes" if ok else "qualifies: no")
            return 0 if ok or not args.gate else 1
        from .virtual_model import (
            accept_verified_example,
            read_example_candidate,
            review_example_candidate,
        )

        try:
            candidate = read_example_candidate(args.candidate)
            example, digest, source_identity = review_example_candidate(
                args.profile, candidate
            )
        except (OSError, TypeError, ValueError) as exc:
            print(f"Example not reviewed: {exc}", file=sys.stderr)
            return 2
        if not sys.stdin.isatty():
            print(
                "Example not reviewed: this needs an interactive terminal, so "
                "you can read the example before it is saved.",
                file=sys.stderr,
            )
            return 2
        print("Proposed verified example:")
        print(f"  task   : {example.task}")
        print(f"  answer : {example.answer}")
        for reference in example.evidence:
            print(f"  source : {reference.source}:{reference.line}")
            print(f"           {reference.quote}")
        try:
            said = input("Save this example to the profile? [y/N] ")
        except EOFError:
            said = ""
        if said.strip().lower() not in ("y", "yes"):
            print("Profile not changed.")
            return 1
        try:
            accepted = accept_verified_example(
                args.profile,
                candidate,
                expected_profile_digest=digest,
                expected_source_identity=source_identity,
            )
        except (OSError, TypeError, ValueError) as exc:
            print(f"Example not saved: {exc}", file=sys.stderr)
            return 2
        print(
            f"Accepted and saved. The profile now has {accepted} verified "
            f"example{'' if accepted == 1 else 's'}."
        )
        return 0

    if args.command == "agent":
        return _run_agent_command(args, parser)
    if args.command == "component":
        if args.component_command == "describe":
            return _run_component_describe(args)
        if args.component_command == "declaration":
            return _run_component_declaration(args)
        try:
            component_contract = load_component_contract(args.manifest)
            artifact = verify_component_artifact(
                component_contract, args.manifest.parent
            )
        except (ComponentContractError, OSError) as exc:
            print(f"Component check failed: {exc}", file=sys.stderr)
            return 2
        component_summary = {
            "valid": True,
            "schema": component_contract.schema,
            "id": component_contract.component_id,
            "version": component_contract.version,
            "tool": component_contract.tool_name,
            "operation": component_contract.operation,
            "artifact": artifact.name,
            "identity": component_contract.identity,
            "access": component_contract.access,
            "effects": list(component_contract.effects),
            "capabilities": list(component_contract.capabilities),
            "errors": [
                {"code": error.code, "retryable": error.retryable}
                for error in component_contract.errors
            ],
            "cancellation": {
                "mode": component_contract.cancellation.mode,
                "timeoutMs": component_contract.cancellation.timeout_ms,
            },
        }
        if args.json:
            print(json.dumps(component_summary, indent=2, sort_keys=True))
        else:
            print(f"Valid component contract: {args.manifest}")
            print(
                f"Component: {component_contract.component_id} "
                f"{component_contract.version}"
            )
            print(
                f"Tool: {component_contract.tool_name} ({component_contract.operation})"
            )
            print(
                "Implementation: "
                f"{component_contract.implementation.sha256} "
                f"via {component_contract.implementation.protocol}"
            )
            print(f"Contract digest: {component_contract.identity['contractDigest']}")
        return 0

    if args.command == "extension":
        try:
            extension_manifest = load_extension_manifest(args.manifest)
        except ExtensionManifestError as exc:
            print(f"Extension check failed: {exc}", file=sys.stderr)
            return 2
        extension_summary: dict[str, Any] = {
            "valid": True,
            "id": extension_manifest.id,
            "version": extension_manifest.version,
            "compatibility": {
                "minVersion": extension_manifest.compatibility.min_version,
                "maxVersion": extension_manifest.compatibility.max_version,
            },
            "contributions": [
                {
                    "kind": contribution.kind,
                    "name": contribution.name,
                    "permissions": list(contribution.permissions),
                }
                for contribution in extension_manifest.contributions
            ],
            "permissions": list(extension_manifest.permissions),
            "healthChecks": len(extension_manifest.health_checks),
            "digest": extension_manifest_digest(extension_manifest),
        }
        if args.extension_command == "check" and args.json:
            print(json.dumps(extension_summary, indent=2, sort_keys=True))
        else:
            print(f"Valid extension manifest: {args.manifest}")
            print(f"Extension: {extension_manifest.id} {extension_manifest.version}")
            print(f"Contributions: {len(extension_manifest.contributions)}")
            print(f"Health checks: {len(extension_manifest.health_checks)}")
            print(f"Digest: {extension_summary['digest']}")
        return 0
    if args.command == "manifest":
        if args.manifest_command == "generate":
            with MCPStdioClient([sys.executable, str(args.mcp_server)]) as client:
                manifest = manifest_from_client(client, args.source)
            write_manifest(manifest, args.output)
            print(f"Generated manifest: {args.output}")
            print(
                f"Pinned {len(manifest.tools)} MCP tool(s) from {manifest.server_name} {manifest.server_version}"
            )
            return 0

        manifest = load_manifest(args.manifest)
        if args.manifest_command in {"diff", "check"}:
            with MCPStdioClient([sys.executable, str(args.mcp_server)]) as client:
                observed = manifest_from_client(client, manifest.source)
            diff = diff_manifests(manifest, observed)
            if args.json:
                print(json.dumps(diff, indent=2, sort_keys=True))
            else:
                print(format_manifest_diff(diff))
            if args.manifest_command == "check" and diff["drift"]:
                return 1
            return 0
        with MCPStdioClient([sys.executable, str(args.mcp_server)]) as client:
            verify_server(client, manifest)
        print(f"Valid manifest: {args.manifest}")
        print(
            f"Verified {len(manifest.tools)} MCP tool(s) against {manifest.server_name} {manifest.server_version}"
        )
        return 0
    if args.command == "mcp":
        return _run_mcp_declaration(args)
    if args.command == "journal":
        try:
            report = inspect_journal(args.path)
        except (ExecutionError, OSError, ValueError) as exc:
            print(f"Journal inspection failed safely: {exc}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            print(_render_journal_text(report))
        return 0
    if args.command == "reconcile":
        scope = tuple(args.step.split("/"))
        if any(not part for part in scope):
            print(
                f"Step {args.step!r} needs a name between its slashes", file=sys.stderr
            )
            return 2
        try:
            voided = reconcile_journal(args.path, scope)
        except (ApprovalLedgerError, ExecutionError, OSError, ValueError) as exc:
            print(f"Reconcile failed: {exc}", file=sys.stderr)
            return 2
        print(f"Reconciled {args.step}: the next run will do this step again.")
        if voided is not None:
            print(
                f"Voided its approval claim for {voided}; "
                "the next run will ask for that action again."
            )
        return 0

    if args.command in ("app", "studio"):
        if args.virtual_model is not None and not (args.model or args.models):
            print("--virtual-model requires --model or --models", file=sys.stderr)
            return 2
        import webbrowser

        from . import native_window
        from .app import App, address, make_server, open_window

        root = args.folder
        if not root.is_dir():
            print(f"App unavailable: {_no_folder(root)}", file=sys.stderr)
            return 2
        if args.allow_folder is not None and not args.allow_folder.is_dir():
            print(f"App unavailable: {_no_folder(args.allow_folder)}", file=sys.stderr)
            return 2
        if args.allow_shell and args.allow_folder is None:
            print(
                "App unavailable: --allow-shell also needs --allow-folder, the "
                "folder programs run in",
                file=sys.stderr,
            )
            return 2
        if getattr(args, "model_os", None) is not None and not (
            args.model or args.models
        ):
            print(
                "App unavailable: --model-os also needs --model or --models, "
                "the models whose answers it keeps",
                file=sys.stderr,
            )
            return 2
        if args.session_system and not args.in_session:
            print(
                "App unavailable: --session-system only means something with "
                "--in-session",
                file=sys.stderr,
            )
            return 2
        if args.in_session:
            from .sessions import SessionError, unavailable, use_system

            if args.session_system:
                try:
                    use_system(args.session_system)
                except SessionError as exc:
                    print(f"App unavailable: {exc}", file=sys.stderr)
                    return 2
            if args.allow_folder is None:
                print(
                    "App unavailable: --in-session also needs --allow-folder, "
                    "the folder each session gets a copy of",
                    file=sys.stderr,
                )
                return 2
            blocker = unavailable()
            if blocker is not None:
                print(f"App unavailable: {blocker}", file=sys.stderr)
                return 2
        from .mcp_tools import MCPGrantError, parse_grant

        try:
            mcp_servers = dict(parse_grant(grant) for grant in args.mcp)
        except MCPGrantError as exc:
            print(f"App unavailable: {exc}", file=sys.stderr)
            return 2
        if args.virtual_router and not (args.model or args.models):
            # An app somebody double-clicked has nobody to name a model. It
            # starts Kosika's own router, in this process, and uses it; nothing
            # is reached that router.json does not already name.
            from . import virtual_defaults

            router_url = virtual_defaults.start()
            if router_url is None:
                print(
                    "  Model: none. Kosika's virtual model router could not start "
                    "here, so agents can be read, mapped and tested, but not run.",
                    file=sys.stderr,
                )
            else:
                args.model = virtual_defaults.MODEL
                args.model_url = router_url
                print(
                    f"  Model: {virtual_defaults.MODEL}, through Kosika's virtual "
                    f"model router at {router_url}"
                )
        binder = None
        if args.model or args.models:
            args.model_binding = getattr(args, "model_binding", None)
            args.model_fixture = getattr(args, "model_fixture", None)
            args.model_command = getattr(args, "model_command", None)
            if args.model:
                args.model_binding = args.model_fixture = args.models = None

            def binder(program: Program) -> dict[str, Any]:
                if not any(model.provider is None for model in program.models):
                    return {}
                with contextlib.redirect_stderr(io.StringIO()):
                    bindings = _workflow_model_bindings(args, program)
                if args.virtual_model is not None:
                    from .virtual_model import VirtualModelProvider

                    bindings = {
                        name: VirtualModelProvider(provider, args.virtual_model)
                        for name, provider in bindings.items()
                    }
                if getattr(args, "model_os", None) is not None:
                    # Each declared model keeps its own service; the folder
                    # keeps the answers, so asking twice costs one call.
                    from .model_os import remembered

                    return remembered(bindings, args.model_os)
                return bindings

        studio = App(
            root,
            bind_models=binder,
            model_label=args.model or ("catalog" if args.models else ""),
            allow_folder=args.allow_folder,
            sites=tuple(args.allow_site),
            allow_shell=args.allow_shell,
            mcp=mcp_servers,
            meaning=_meaning(args),
            embed_label=args.embed_model or "",
            in_session=args.in_session,
            outside=_outside_settings()[0],
            outside_within=_outside_settings()[1],
        )
        try:
            server = make_server(studio, args.port)
        except OSError as exc:
            print(f"App unavailable: {exc}", file=sys.stderr)
            return 2
        url = address(studio, server)
        print(f"Kosika Studio for {studio.root}")
        print(f"  {url}")
        print(
            "  It can run agents with model " + (args.model or "the configured catalog")
            if args.model or args.models
            else "  View and test only. Add --model NAME to run agents."
        )
        print("  Press Ctrl+C to stop.")
        if not args.no_browser and args.until_closed and native_window.available():
            # A window this computer draws, with a menu of its own: an app,
            # rather than a browser showing a page that looks like one. The
            # server runs beside it and stops when the window closes.
            from .desktop_app import home as app_home
            from .desktop_app import write_icon

            try:
                icon = write_icon()
            except OSError:
                # A profile that cannot be written to has no icon to keep,
                # and that is not a reason to have no window.
                icon = None
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                seen = native_window.run(
                    url,
                    app_home() / "window",
                    menu=native_window.develop_menu(),
                    icon=icon,
                    look_after=args.look_after,
                )
            except Exception as trouble:  # noqa: BLE001 - a window that will not draw
                # The system's own window could not be drawn here: a .NET
                # bridge that will not load, a graphics stack that is not
                # there. A browser window that looks like an app is worse than
                # the app's own window, and better than no window at all.
                print(
                    f"  No window of its own on this computer ({trouble});"
                    " opening Studio in a browser window instead.",
                    file=sys.stderr,
                )
                if args.look_after:
                    server.shutdown()
                    server.server_close()
                    studio.close()
                    return 1
            else:
                server.shutdown()
                server.server_close()
                studio.close()
                if args.look_after:
                    print(
                        "Window closed after "
                        f"{args.look_after:g} s. The page said: "
                        + json.dumps(seen, ensure_ascii=False)
                    )
                return 0
        if not args.no_browser:
            # Studio opens as a window of its own when a browser that can do
            # that is installed, and as an ordinary tab otherwise.
            window = None
            if args.until_closed:
                from .app import open_app_window
                from .desktop_app import home as app_home

                window = open_app_window(url, app_home() / "window")
            if window is not None:
                # The app ends when its window does.
                def stop_with_window() -> None:
                    window.wait()
                    server.shutdown()

                threading.Thread(target=stop_with_window, daemon=True).start()
            elif args.command != "studio" or not open_window(url):
                webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            studio.close()
        return 0

    if args.command == "coder":
        return _run_coder(args)

    if args.command == "chat":
        from .chat import ChatError, chat_loop, message_parameter

        try:
            program = load_program(args.source)
            message_parameter(program, args.workflow)
            args.model_binding = None
            chat_models = _workflow_model_bindings(args, program)
            chat_tools = {
                **bind_system_tools(
                    program,
                    folder=args.allow_folder,
                    sites=args.allow_site,
                    meaning=_meaning(args),
                ),
                **bind_memory_tools(program, args.memory),
            }
        except (ChatError, ValueError, OSError) as exc:
            print(f"Chat unavailable: {exc}", file=sys.stderr)
            return 2

        def read_line() -> str | None:
            try:
                return input("you> ")
            except EOFError:
                return None

        def ask_first(request: dict[str, Any]) -> bool:
            print("\nThe assistant wants to do this, and nothing else:")
            print(f"  action : {request['tool']}")
            for name, value in request["arguments"].items():
                shown = value if isinstance(value, str) else json.dumps(value)
                lines = shown.splitlines() or [""]
                print(f"  {name:<7}: {lines[0]}")
                for more in lines[1:12]:
                    print(f"           {more}")
                if len(lines) > 12:
                    print(f"           ... {len(lines) - 12} more line(s)")
            if args.allow_folder is not None:
                print(f"  inside : {args.allow_folder.resolve()}")
            try:
                answer = input("Allow this one action? [y/N] ")
            except EOFError:
                return False
            return answer.strip().lower() in ("y", "yes")

        # Answers may hold any character; a console's default encoding
        # must not turn that into a crash.
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
        if chat_models and args.model_fixture is None:
            # A local model is loaded on its first request, which can take
            # half a minute. Doing that now, and saying so, is kinder than
            # letting the first "hello" seem to hang.
            from .model import ChatMessage as WarmMessage
            from .model import ModelRequest as WarmRequest

            print("Getting the model ready...", file=sys.stderr, flush=True)
            warm_started = time.monotonic()
            warmed: set[int] = set()
            for warm_provider in chat_models.values():
                if id(warm_provider) in warmed:
                    continue
                warmed.add(id(warm_provider))
                try:
                    warm_provider.complete(
                        WarmRequest(
                            messages=(WarmMessage(role="user", content="hi"),),
                            max_output_tokens=1,
                        )
                    )
                except (RuntimeError, OSError) as exc:
                    print(f"The model did not answer: {exc}", file=sys.stderr)
            print(
                f"Ready in {time.monotonic() - warm_started:.0f} s.",
                file=sys.stderr,
            )
        print('Type a message, or "exit" to stop.', file=sys.stderr)
        chat_loop(
            program,
            args.workflow,
            model_bindings=chat_models,
            tool_bindings=chat_tools,
            read=read_line,
            write=print,
            trace=args.trace,
            approve=ask_first if args.approve else None,
            approved_by=getpass.getuser(),
        )
        return 0

    if args.command == "story":
        from .story import StoryError, build_story, read_trace
        from .story import to_text as story_to_text

        try:
            told = build_story(read_trace(args.trace))
        except StoryError as exc:
            print(f"Story unavailable: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(told, indent=2) if args.json else story_to_text(told))
        return 0

    if args.command == "selfdev":
        return _selfdev_command(args)
    if args.command == "init":
        from .project import ProjectError, init_project

        try:
            started = init_project(args.folder, force=args.force)
        except (ProjectError, OSError, ValueError) as exc:
            print(f"Not started: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(
                json.dumps(
                    {
                        "folder": str(started.folder),
                        "project": started.project.name,
                        "entry": started.project.entry,
                        "workflow": started.workflow,
                        "written": [path.name for path in started.written],
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        print(f"Started a project in {started.folder}:")
        for path in started.written:
            print(f"  {path.name}")
        print(f"Entry     {started.project.entry}")
        print(f"Workflow  {started.workflow}")
        print(f"Next:\n  kosika build {started.folder}")
        return 0

    if args.command == "build":
        from .build import BuildError
        from .build import build as build_project
        from .build import to_text as build_to_text
        from .pack import PackError
        from .project import ProjectError

        try:
            built = build_project(args.folder, out=args.out, key_path=args.key)
        except (BuildError, ProjectError, PackError, OSError, ValueError) as exc:
            print(f"Build failed safely: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(built.to_dict(), indent=2, sort_keys=True))
        else:
            print(build_to_text(built))
        return 0

    if args.command == "pack":
        from .pack import PackError, check_pack, unpack, write_pack
        from .pack import to_text as pack_to_text

        try:
            if args.pack_command == "make":
                packed = write_pack(args.source, args.out)
                print(f"Wrote {args.out}")
                print(f"Program  {packed['program_hash']}")
                return 0
            if args.pack_command == "sign":
                from .pack import DEFAULT_KEY, sign_pack

                signed = sign_pack(args.pack, args.key or DEFAULT_KEY)
                print(f"Signed {args.pack}")
                print(f"Signer  {signed['signature']['public_key']}")
                return 0
            if args.pack_command == "unpack":
                pack_report = unpack(args.pack, args.directory)
                print(pack_to_text(pack_report))
                print(f"\nUnpacked into {args.directory}")
                return 0
            pack_report = check_pack(
                args.pack, run_tests=args.test, require_signature=args.require_signature
            )
        except (PackError, ValueError, OSError) as exc:
            print(f"Pack rejected: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(pack_report.to_dict(), indent=2))
        else:
            print(pack_to_text(pack_report))
        return 0 if all(test["passed"] for test in pack_report.tests) else 1

    if args.command == "measure":
        from .testing import measure as measure_program
        from .testing import measure_to_text

        if not 1 <= args.repeat <= 50:
            print("Measure unavailable: --repeat must be from 1 to 50", file=sys.stderr)
            return 2
        try:
            measured_program = load_program(args.source)
        except (ValueError, OSError) as exc:
            print(f"Check failed: {exc}", file=sys.stderr)
            return 2
        wanted = list(args.model)

        def bind_for(name: str) -> dict[str, ModelProvider]:
            args.model = name
            args.model_binding = args.model_fixture = args.models = None
            with contextlib.redirect_stderr(io.StringIO()):
                return _workflow_model_bindings(args, measured_program)

        try:
            # An eval scripts what its file tools find, so that every model
            # reads the same lines. A tool that only compares meanings
            # reaches nothing but the embedding model, so it may be real.
            measurement = measure_program(
                measured_program,
                bind_for,
                wanted,
                repeat=args.repeat,
                only=args.only,
                live_tools=bind_system_tools(
                    measured_program, folder=None, meaning=_meaning(args)
                )
                if args.embed_model
                else None,
            )
        except (ValueError, RuntimeError, OSError) as exc:
            print(f"Measure failed: {exc}", file=sys.stderr)
            return 2
        print(
            json.dumps(measurement, indent=2)
            if args.json
            else measure_to_text(measurement)
        )
        return 0

    if args.command == "motion":
        from .motion import check_scene, to_html

        try:
            scene_program = load_program(args.source)
            given = (
                json.loads(args.input.read_text(encoding="utf-8"))
                if args.input is not None
                else {}
            )
            with tempfile.TemporaryDirectory(prefix="kosika-motion-") as scratch:
                scene = run(
                    scene_program,
                    args.workflow,
                    Path(scratch) / "run.jsonl",
                    inputs=given,
                )
        except (ValueError, RuntimeError, OSError) as exc:
            print(f"Motion failed: {exc}", file=sys.stderr)
            return 2
        faults = check_scene(scene)
        if faults:
            print("The scene cannot be played:", file=sys.stderr)
            for problem in faults[:20]:
                print(f"  {problem}", file=sys.stderr)
            return 1
        args.out.write_text(
            to_html(scene, args.source.stem), encoding="utf-8", newline="\n"
        )
        print(
            f"Wrote {args.out}: {len(scene['shapes'])} shape(s), "
            f"{len(scene['moves'])} move(s), {scene['seconds']:g} seconds. "
            "Open it in a browser."
        )
        return 0

    if args.command == "learn-calibrate":
        from .recall_calibration import CalibrationError, calibrate, report_to_text

        try:
            calibration = calibrate(args.pairs, meaning=_meaning(args))
        except CalibrationError as exc:
            print(f"Calibration rejected: {exc}", file=sys.stderr)
            return 2
        except (RuntimeError, OSError, ValueError) as exc:
            print(f"Calibration failed: {exc}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(json.dumps(calibration, indent=2, sort_keys=True))
        else:
            print(report_to_text(calibration))
        return 0

    if args.command == "learn-eval":
        from .learning_evaluation import (
            LearningEvaluationError,
            evaluate_learning,
            report_to_text,
        )

        try:
            learned = evaluate_learning(args.source, args.tasks, args.output)
        except LearningEvaluationError as exc:
            print(f"Learn evaluation rejected: {exc}", file=sys.stderr)
            return 2
        except FileExistsError as exc:
            print(f"Learn evaluation refused: {exc}", file=sys.stderr)
            return 2
        except (ValueError, OSError) as exc:
            print(f"Learn evaluation failed: {exc}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(json.dumps(learned, indent=2, sort_keys=True))
        else:
            print(report_to_text(learned))
        passed = learned["cold_passed"] == learned["tasks"] == learned["warm_passed"]
        return 0 if passed else 1

    if args.command == "learn-promote":
        from .promotion import PromotionError, promote, promote_to_text

        try:
            inputs = json.loads(args.inputs.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"Learn promote refused: no inputs to read: {exc}", file=sys.stderr)
            return 2
        if not isinstance(inputs, dict):
            print(
                "Learn promote refused: the inputs must be a JSON object",
                file=sys.stderr,
            )
            return 2
        try:
            promoted = promote(args.trace, inputs, args.out, task_id=args.id or "")
        except PromotionError as exc:
            print(f"Learn promote refused: {exc}", file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"Learn promote failed: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(promoted, indent=2, sort_keys=True))
        else:
            print(promote_to_text(promoted))
        return 0

    if args.command == "learn-skill":
        from .skill_compile import (
            SkillError,
            learn_skill,
            read_skill,
            skill_drift,
            skill_to_text,
        )

        if args.check is not None:
            try:
                held = read_skill(args.check)
            except SkillError as exc:
                print(f"Learn skill refused: {exc}", file=sys.stderr)
                return 2
            drift = skill_drift(held)
            if drift:
                for problem in drift:
                    print(f"Learn skill drift: {problem}", file=sys.stderr)
                return 1
            print(
                f"{held['id']} still matches its program and "
                f"{len(held['fixtures'])} task file(s)."
            )
            return 0
        if args.source is None or not args.tasks or args.out is None:
            print(
                "Learn skill refused: give --source, --tasks and --out, or --check",
                file=sys.stderr,
            )
            return 2
        try:
            compiled = learn_skill(
                args.source, args.tasks, args.out, skill_id=args.id or ""
            )
        except SkillError as exc:
            print(f"Learn skill refused: {exc}", file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"Learn skill failed: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(compiled, indent=2, sort_keys=True))
        else:
            print(skill_to_text(compiled))
        return 0

    if args.command == "test":
        from .testing import run_tests
        from .testing import to_text as tests_to_text

        sources = args.source
        many = len(sources) > 1
        reports: list[dict[str, Any]] = []
        failed = 0
        unreadable = 0
        # Each traced run is named by its position in the whole command, so
        # several files' traces sit beside each other and none is lost.
        traced = 1
        for source in sources:
            folder = source
            if source.is_dir():
                source = folder / "main.kos"
                if not source.is_file():
                    print(
                        f"Check failed: {folder} is a folder without a main.kos file",
                        file=sys.stderr,
                    )
                    unreadable += 1
                    continue
            try:
                results = run_tests(
                    load_program(source),
                    only=args.only,
                    path=str(Path(source).resolve()),
                    trace=args.trace,
                    start=traced,
                )
            except (ValueError, OSError) as exc:
                at = f"{source}: " if many else ""
                print(
                    f"Check failed: {at}{exc}{_quoted_source(exc, source)}",
                    file=sys.stderr,
                )
                unreadable += 1
                continue
            passed = all(result.passed for result in results)
            if not passed:
                failed += 1
            traced += len(results)
            if not many:
                print(
                    json.dumps([result.to_dict() for result in results], indent=2)
                    if args.json
                    else tests_to_text(results)
                )
                continue
            reports.append(
                {
                    "source": str(source),
                    "ok": passed,
                    "tests": [result.to_dict() for result in results],
                }
            )
            # Each file is named above its report: several files' tests are
            # read for which file a failing test was written in.
            if not args.json:
                print(f"tests in {source}:")
                print(tests_to_text(results))
        if many and args.json:
            print(json.dumps(reports, indent=2))
        if unreadable:
            return 2
        return 0 if not failed else 1

    if args.command == "replay":
        try:
            print(replay(args.trace))
        except (ValueError, OSError) as exc:
            print(f"Replay rejected: {exc}", file=sys.stderr)
            return 2
        return 0

    if args.command == "benchmark":
        from .benchmark import run_reference_baselines, validate
        from .corpus import build_corpus

        cases = build_corpus(Path(__file__).resolve().parent.parent)
        if args.validate:
            report_data = validate(cases)
            if args.format == "json":
                print(json.dumps(report_data, indent=2, sort_keys=True))
            else:
                print(
                    f"cases   : {report_data['cases']}\n"
                    f"identity: {report_data['identity_score']}\n"
                    f"oracle  : {report_data['oracle_score']}"
                )
                for problem in report_data["problems"]:
                    print(f"  PROBLEM {problem}")
            return 0 if report_data["ok"] else 1

        if args.solver == "model":
            return _run_model_benchmark(args, cases)

        baselines = run_reference_baselines(cases)
        if args.format == "json":
            print(
                json.dumps(
                    {name: report.to_dict() for name, report in baselines.items()},
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        for name, baseline_report in baselines.items():
            print(
                f"{name:10} score={baseline_report.score:.3f}  "
                f"{baseline_report.solved}/{baseline_report.total}"
            )
            if args.per_code:
                for code, value in baseline_report.by_code().items():
                    print(
                        f"    {code:36} {value['solved']:>3}/{value['total']:<3} {value['rate']:.2f}"
                    )
        return 0
    if args.command == "corpus":
        from .corpus import build_corpus, corpus_summary, to_jsonl

        cases = build_corpus(Path(__file__).resolve().parent.parent)
        summary = corpus_summary(cases)
        if args.check and summary["mislabelled_cases"]:
            print(
                f"corpus: {summary['mislabelled_cases']} case(s) contradict their "
                f"mutation intent: {', '.join(summary['mislabelled_by_mutation'])}",
                file=sys.stderr,
            )
            return 1
        if args.output is not None:
            args.output.write_text(to_jsonl(cases), encoding="utf-8")
            if not args.summary:
                print(f"Corpus written: {args.output} ({len(cases)} cases)")
                return 0
        if args.summary:
            if args.format == "json":
                print(json.dumps(summary, indent=2, sort_keys=True))
            else:
                print(
                    f"cases           : {summary['cases']}\n"
                    f"  valid         : {summary['valid_cases']}\n"
                    f"  repair        : {summary['repair_cases']}\n"
                    f"distinct codes  : {summary['distinct_codes']}"
                    f" / {summary['registered_codes']}\n"
                    f"mislabelled     : {summary['mislabelled_cases']}\n"
                    f"origins         : {len(summary['origins'])}"
                )
                for code in summary["codes"]:
                    print(f"  {code}")
                uncovered = summary["uncovered_codes"]
                if uncovered:
                    print(f"uncovered codes : {len(uncovered)}")
                    for code in uncovered:
                        print(f"  - {code}")
            return 0
        print(to_jsonl(cases), end="")
        return 0
    if args.command == "diagnostics-coverage":
        from .diagnostics_source import (
            coverage_report,
            iter_templates,
            raise_sites,
        )

        root = Path(__file__).resolve().parent.parent
        coverage_data = coverage_report(raise_sites(root), list(iter_templates()))
        if args.format == "json":
            print(json.dumps(coverage_data, indent=2, sort_keys=True))
        else:
            print(
                f"raise sites: {coverage_data['site_count']}\n"
                f"classified : {coverage_data['classified']}"
            )
            for item in coverage_data["unclassified"]:
                print(f"  UNCLASSIFIED {item['label']}: {item['sample']}")
            for code in coverage_data["unreachable_templates"]:
                print(f"  DEAD CODE   {code}")
        if args.check and (
            coverage_data["unclassified"] or coverage_data["unreachable_templates"]
        ):
            return 1
        return 0
    if args.command == "editor":
        try:
            source = (
                sys.stdin.read()
                if args.stdin
                else args.source.read_text(encoding="utf-8")
            )
            features = build_editor_features(
                source,
                path=args.source.as_posix(),
                source_path=args.source,
                root=args.source.parent,
            )
            print(json.dumps(features, indent=2, sort_keys=True))
        except (EditorFeatureError, OSError, UnicodeError) as exc:
            print(f"Editor feature analysis failed: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.command == "analyze":
        return 0

    if args.command == "capabilities":
        return _capabilities_command(args)
    if args.command == "data":
        return _data_command(args)
    if args.command == "db":
        return _db_command(args)
    if args.command == "explain":
        from . import explain as explain_module

        if args.list or args.code is None:
            print(explain_module.listing(), end="")
            return 0
        try:
            print(explain_module.text(args.code, programs=args.programs), end="")
        except explain_module.ExplainError as exc:
            print(f"Explain failed: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.command == "check":
        return _check_command(args)
    try:
        program = load_program(args.source)
        check(program)
    except (ValueError, OSError) as exc:
        print(f"Check failed: {exc}{_failure_line(args.source)}", file=sys.stderr)
        return 2
    if getattr(args, "require_qualified", False):
        # Before the first model is asked: what has actually been qualified.
        from .qualified import asked_models, qualify

        qualified = qualify(args.qualifications, asked_models(program, args.model))
        if not qualified.allowed:
            print(f"Not run: {qualified.as_text()}", file=sys.stderr)
            return 2
    if args.command == "mindmap":
        try:
            extension_manifests = tuple(
                load_extension_manifest(path) for path in args.extension_manifest
            )
            mindmap = build_mindmap(program, extension_manifests=extension_manifests)
            rendered = {
                "json": to_json,
                "mermaid": to_mermaid,
                "text": to_text,
            }[args.format](mindmap)
            if args.output is not None:
                args.output.write_text(rendered, encoding="utf-8")
                print(f"Mindmap written: {args.output}")
            else:
                print(rendered, end="")
        except (OSError, ValueError) as exc:
            print(f"Mindmap failed: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.component_manifest is None and (
        args.component_runtime is not None
        or args.allow_component_effect
        or args.allow_component_capability
    ):
        parser.error(
            "--component-runtime and component grants require --component-manifest"
        )

    environment: Environment | None = None
    if getattr(args, "env", None):
        decided = [
            flag
            for attribute, flag in ENVIRONMENT_DECIDED
            if getattr(args, attribute, None) not in (None, False, [])
        ]
        if getattr(args, "artifact_model", None) is not None:
            decided.append("--artifact-model")
        if decided:
            print(
                f"Workflow failed: {decided[0]} cannot be used with --env; "
                "name it in the environment",
                file=sys.stderr,
            )
            return 2
        try:
            environment = find_environment(args.source, args.env)
        except EnvironmentError_ as exc:
            print(f"Workflow failed: {exc}", file=sys.stderr)
            return 2
        args.allow_folder = environment.allow_folder
        args.allow_shell = environment.allow_shell
        args.allow_site = list(environment.sites)
        args.memory = environment.memory_folder()
        args.max_model_calls = min(
            args.max_model_calls,
            int(environment.budget.get("model_calls", args.max_model_calls)),
        )
        args.max_tool_calls = min(
            args.max_tool_calls,
            int(environment.budget.get("tool_calls", args.max_tool_calls)),
        )
        if "seconds" in environment.budget:
            args.deadline_seconds = (
                float(environment.budget["seconds"])
                if args.deadline_seconds is None
                else min(args.deadline_seconds, float(environment.budget["seconds"]))
            )
        if args.trace == Path("run_trace.jsonl") and environment.keep is not None:
            args.trace = environment.trace_path()

    if program.stores and args.command == "run":
        # A store is a promise about a file, so the file is asked whether it
        # keeps it before the first step runs. Only the host knows the file,
        # so this is a preflight rather than a check (see
        # kosika.database.check_stores); `kosika check` still passes a program
        # whose tables are not there yet, since no file is named there.
        from .database import check_stores

        try:
            check_stores(
                program,
                getattr(args, "database", None),
                Path(args.source).resolve().parent,
            )
        except ValueError as exc:
            print(f"Workflow failed: {exc}", file=sys.stderr)
            return 2

    mcp_commands: dict[str, Sequence[str]] | None = None
    run_manifest: MCPManifest | dict[str, MCPManifest] | None = None
    if environment is not None and environment.mcp:
        try:
            mcp_commands = {
                source: list(route.command) for source, route in environment.mcp.items()
            }
            run_manifest = {
                source: load_manifest(route.manifest)
                for source, route in environment.mcp.items()
            }
        except ManifestError as exc:
            print(f"Workflow failed: {exc}", file=sys.stderr)
            return 2
    if args.mcp_server is not None:
        if args.mcp_manifest is None:
            parser.error("--mcp-manifest is required when --mcp-server is used")
        mcp_commands = {args.mcp_source: [sys.executable, str(args.mcp_server)]}
        run_manifest = load_manifest(args.mcp_manifest)
    elif args.mcp_manifest is not None:
        parser.error("--mcp-manifest requires --mcp-server")
    bindings: dict[str, ControlledProvider] = {}
    telemetry_error = False
    component_tool_bindings: dict[str, Any] = {}
    try:
        if args.input is not None and args.input_result is not None:
            raise ValueError("Use either --input or --input-result, not both")
        if args.input_result is not None:
            inputs = _read_run_result_input(args.input_result, program, args.workflow)
        else:
            inputs = (
                strict_json(args.input.read_text(encoding="utf-8"))
                if args.input
                else {}
            )
        if not isinstance(inputs, dict):
            raise ValueError("Workflow input must be a JSON object")
        if environment is not None and environment.keep is not None:
            # A run keeps a journal of its own, named by what it runs, so
            # one paused for an approval is found again when run again.
            args.journal = environment.journal_path(args.source, args.workflow, inputs)
            args.binding_id = environment.name
        if args.component_manifest is not None:
            component_contract = load_component_contract(args.component_manifest)
            component_binding = bind_component(
                program,
                component_contract,
                args.component_manifest.parent,
                (
                    [args.component_runtime]
                    if args.component_runtime is not None
                    else []
                ),
                allowed_effects=args.allow_component_effect,
                allowed_capabilities=args.allow_component_capability,
            )
            component_tool_bindings[component_contract.tool_name] = component_binding
        system_bindings = bind_system_tools(
            program,
            folder=args.allow_folder,
            allow_shell=args.allow_shell,
            sites=getattr(args, "allow_site", ()),
            meaning=_meaning(args),
            notify=getattr(args, "notify", None),
            services=getattr(args, "services", None),
            linux=getattr(args, "linux", None),
            computer=getattr(args, "computer", False),
            database=getattr(args, "database", None),
        )
        system_bindings = {
            **system_bindings,
            **bind_memory_tools(
                program, getattr(args, "memory", None), meaning=_meaning(args)
            ),
        }
        # What the run records about the database it was given: the tables the
        # file has, so that a replay can put a recorded statement back to
        # SQLite with no database present (see kosika.database.sent_problem).
        # Only a program that reaches a database is asked.
        from .database import granted_tables

        granted_database = getattr(args, "database", None)
        database_tables = (
            granted_tables(granted_database)
            if granted_database is not None
            and any(system_kind(tool) == "db" for tool in program.tools)
            else None
        )
        if args.approve and not args.journal:
            # Approval needs a journal to remember what was approved between
            # the pause and the resume; an asked-for run keeps one for itself.
            approve_scratch = tempfile.TemporaryDirectory(prefix="kosika-approve-")
            args.journal = Path(approve_scratch.name) / "run.sqlite"
            args.binding_id = args.binding_id or "interactive"
        if bool(args.journal) != bool(args.binding_id) or (
            args.approval_record and not args.journal
        ):
            raise ValueError(
                "Use --journal with --binding-id; approvals also require a journal"
            )
        approvals = []
        if args.approval_record:
            record = strict_json(args.approval_record.read_text(encoding="utf-8"))
            if (
                not isinstance(record, dict)
                or set(record) - {"plan_hash", "action_hash", "approved_by", "reason"}
                or any(
                    not isinstance(record.get(key), str) or not record[key].strip()
                    for key in ("plan_hash", "action_hash", "approved_by")
                )
            ):
                raise ValueError(
                    "Approval record needs plan_hash, action_hash and approved_by strings"
                )
            approvals.append(ApprovalRecord(**record))
        limits = ModelLimits(
            max_requests=args.max_requests,
            max_tokens=args.max_tokens,
            max_output_tokens=args.max_output_tokens,
        )
        bindings = {
            name: ControlledProvider(provider, limits)
            for name, provider in (
                _environment_model_bindings(environment, program)
                if environment is not None
                else _workflow_model_bindings(args, program)
            ).items()
        }
        host_tool_bindings = {**component_tool_bindings, **system_bindings}
        while True:
            # A fresh session per attempt: after an approval the journal
            # returns finished steps from its checkpoint and resumes at the
            # one that was waiting, so nothing already done runs twice.
            session = (
                ExecutionSession(
                    args.journal, binding_id=args.binding_id, approvals=approvals
                )
                if args.journal
                else None
            )
            try:
                run_result = run(
                    program,
                    args.workflow,
                    args.trace,
                    skills=load_skill_notes(Path(args.source).parent / SKILLS_FOLDER),
                    # Learning steps learn where the program remembers.
                    # A granted embedding model lets a lesson answer a
                    # question put in other words; without one the words
                    # alone are compared.
                    lessons=Lessons(args.memory, _meaning(args))
                    if args.memory
                    else None,
                    mcp_commands=mcp_commands,
                    manifest=run_manifest,
                    inputs=inputs,
                    model_bindings=bindings,
                    tool_bindings=host_tool_bindings or None,
                    database_tables=database_tables,
                    session=session,
                    limits=ExecutionLimits(
                        max_function_calls=args.max_function_calls,
                        max_steps=args.max_workflow_steps,
                        max_model_calls=args.max_model_calls,
                        max_tool_calls=args.max_tool_calls,
                        deadline_seconds=args.deadline_seconds,
                    ),
                )
                break
            except ApprovalPending as pending:
                granted = (
                    _ask_approval(pending.request, args.approved_by)
                    if args.approve
                    else None
                )
                if granted is None:
                    raise
                approvals.append(granted)
        if args.event_trace is not None:
            _publish_run_events(args, args.trace)
    except ApprovalPending as exc:
        if args.event_trace is not None:
            try:
                write_event_jsonl(
                    args.event_trace,
                    [_cli_approval_event(1)],
                )
            except (EventValidationError, OSError) as stream_exc:
                print(f"Event stream write failed: {stream_exc}", file=sys.stderr)
                return 2
        print(json.dumps({"status": exc.code, **exc.request}, indent=2))
        return 3
    except ExecutionError as exc:
        print(f"Workflow stopped ({exc.code}): {exc}", file=sys.stderr)
        return 130 if exc.code == "cancelled" else 2
    except (ValueError, RuntimeError, OSError) as exc:
        print(
            f"Workflow failed: {exc}{_missing_model_hint(program, str(exc))}",
            file=sys.stderr,
        )
        return 2
    finally:
        if args.telemetry:
            try:
                args.telemetry.write_text(
                    json.dumps(
                        {
                            name: provider.telemetry
                            for name, provider in bindings.items()
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            except OSError as exc:
                print(f"Telemetry write failed: {exc}", file=sys.stderr)
                telemetry_error = True
    if telemetry_error:
        return 2
    if environment is not None and args.journal is not None:
        # The run is finished: there is nothing to begin again. Its
        # approvals' ledger stays, so an approval is never used twice.
        Path(args.journal).unlink(missing_ok=True)
        Path(str(args.journal) + ".lock.sqlite").unlink(missing_ok=True)
    if args.result_json is not None:
        try:
            result_hash = _write_run_result_json(
                args.result_json, program, args.workflow, inputs, run_result
            )
        except (OSError, TypeError, ValueError) as exc:
            print(f"Result export failed: {exc}", file=sys.stderr)
            return 2
        print(f"Result JSON: {args.result_json} (sha256 {result_hash})")
    print(run_result)
    print(f"Trace: {args.trace}")
    census = lesson_census(args.trace)
    if census is not None:
        print(
            "Lesson census: "
            f"{census['from_lessons']}/{census['total']} model answers from lessons "
            f"({census['lesson_ratio']:.1%}); "
            f"{census['live_model']} from live model. "
            + (
                "by how: "
                + ", ".join(f"{k}={v}" for k, v in sorted(census["how"].items()))
                if census["how"]
                else ""
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
