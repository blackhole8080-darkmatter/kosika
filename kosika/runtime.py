import hashlib
import json
import os
import tempfile
import threading
from copy import deepcopy
from dataclasses import asdict, dataclass
from dataclasses import replace as dataclass_replace
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Mapping, Sequence, cast

if TYPE_CHECKING:  # pragma: no cover - typing only; mind imports runtime's shapes
    from .mind import MindHooks

from .agent import ApprovalRequiredError, ToolExecutor
from .agent_steps import (
    DID_FIELD,
    SaidBefore,
    call_agent,
    did_from,
    takes_did,
    validate_agent_transcript,
)
from .ambient import bind_ambient_tools
from .ast import (
    AgentCall,
    ArrayExpr,
    Assignment,
    BinaryExpr,
    Block,
    BreakExpr,
    ConditionalExpr,
    ContinueExpr,
    Expression,
    FailExpr,
    Field,
    FieldExpr,
    ForExpr,
    FunctionCall,
    FunctionCallExpr,
    FunctionDecl,
    FunctionExpr,
    FunctionRefExpr,
    IndexExpr,
    LiteralExpr,
    LocalBinding,
    MatchExpr,
    MethodCallExpr,
    ModelCall,
    ModelDecl,
    Program,
    RecordExpr,
    RepeatExpr,
    ReturnExpr,
    SetExpr,
    Step,
    ToolCall,
    ToolDecl,
    TryExpr,
    UnaryExpr,
    VariableExpr,
    WorkflowCall,
    function_body,
    method_function,
    program_payload,
)
from .board import BoardStore, bind_board_tools
from .builtin_methods import call as call_method
from .builtin_methods import resolve_for_value as resolve_method_for_value
from .builtin_methods import set_of as set_value
from .checker import check
from .controls import ExecutionError
from .durable import PLAN_TOOL, ApprovalPending, Claimed, ExecutionSession
from .evidence import EvidenceError, answer_schema, split, verify
from .execution import ExecutionControl, ExecutionLimits, within_budget
from .function_types import function_type, public_type
from .identity import program_identity
from .intelligence_runtime import FunctionResultCache, IntelligenceRecorder
from .lessons import Lessons
from .manifest import ManifestError, MCPManifest, verify_server
from .mcp_stdio import MCPStdioClient
from .model import ChatMessage, ModelProvider, ModelProviderError, ModelRequest
from .model_steps import RejectedAnswer, call_model
from .schema import (
    schema_for_record,
    schema_for_tool_input,
    schema_for_type,
    schemas_equal,
    validate,
)
from .sets import conform
from .skills import (
    SkillCatalog,
    choose_question,
    pick_skills,
    plan_problems,
    read_choice,
    selection_of,
    skills_text,
    with_chosen,
)
from .sugar import resolve_unnamed
from .thinking import ThinkingAnswerError, check_answer
from .trace_replay import replay_trace

_MAP_METHODS = ("get", "has", "set", "remove", "keys", "values", "length")


class _Ahead:
    """A slow call begun early, on a thread of its own.

    `result()` waits for it and gives what it gave, or raises what it raised,
    exactly as making the call there and then would have.
    """

    def __init__(self, call: Callable[[], Any]) -> None:
        self._done = threading.Event()
        self._value: Any = None
        self._error: BaseException | None = None

        def work() -> None:
            try:
                self._value = call()
            except BaseException as exc:  # noqa: BLE001 - handed to result()
                self._error = exc
            finally:
                self._done.set()

        threading.Thread(target=work, daemon=True).start()

    def result(self) -> Any:
        self._done.wait()
        if self._error is not None:
            raise self._error
        return self._value


def _in_order(thing: Any) -> bool:
    """True for a model or tool whose answers come in a fixed order, as a
    scripted one's do. It is never asked from two places at once."""

    for _ in range(6):
        if thing is None:
            return False
        if getattr(thing, "ordered", False):
            return True
        thing = getattr(thing, "provider", None)
    return False


class Failure(RuntimeError):
    """A program said `fail "reason"`."""


class _BreakLoop(Exception):
    """Raised by ``break`` to leave the innermost loop."""


class _FunctionReturn(Exception):
    """Raised by an early ``return`` to leave the enclosing function."""

    def __init__(self, value: Any) -> None:
        super().__init__()
        self.value = value


class _ContinueLoop(Exception):
    """Raised by ``continue`` to skip to the next loop iteration."""


class _FunctionRegistry(dict[str, FunctionDecl]):
    """Pure execution bounds shared by steps in one workflow invocation."""

    def __init__(
        self,
        declarations: Sequence[FunctionDecl],
        control: ExecutionControl,
        cache: FunctionResultCache | None = None,
        intel: IntelligenceRecorder | None = None,
    ):
        super().__init__((item.name, item) for item in declarations)
        self.active: list[str] = []
        self.control = control
        self.cache = cache
        self.intel = intel


@dataclass(frozen=True)
class MockMCP:
    """A deterministic fallback used by the original v0.1 example."""

    def call(self, source: str, operation: str) -> dict:
        if source == "local_mock" and operation == "get_disk_info":
            return {"mount": "/", "used_percent": 42.0}
        if source == "local_mock" and operation == "get_structured_info":
            return {
                "mount": "/",
                "tags": ["disk", "local"],
                "metadata": {"name": "root-disk"},
            }
        raise RuntimeError(
            f"Mock MCP operation is not allowlisted: {source}/{operation}"
        )


def _next_inline_name(functions: Mapping[str, Any]) -> str:
    """A name for an anonymous function literal, counted within this run.

    The name reaches the trace, so it must depend only on the program and the
    order it is reached: the same program run twice must trace the same twice.
    A counter kept for the process would name the same literal `__inline_1`
    and then `__inline_2`, and two identical runs would stop being identical.
    """

    taken = sum(1 for name in functions if name.startswith("__inline_"))
    name = f"__inline_{taken + 1}"
    while name in functions:
        taken += 1
        name = f"__inline_{taken + 1}"
    return name


def _event(event: str, **data: object) -> dict:
    return {
        "event": event,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **data,
    }


class LiveEvents(list):  # type: ignore[type-arg]
    """A run's event list that also tells a watcher about each event as it
    happens, with how deeply nested the workflow is that produced it.

    Watching changes nothing about the run: the same events are recorded in
    the same order, and the watcher is only told. A watcher that raises is
    ignored, so a broken display can never break a run.
    """

    def __init__(self, watcher: Callable[[dict[str, Any], int], None], depth: int = 0):
        super().__init__()
        self.watcher, self.depth = watcher, depth

    def append(self, event: Any) -> None:
        super().append(event)
        try:
            self.watcher(event, self.depth)
        except Exception:  # noqa: BLE001 - a display must not break a run
            pass

    def same_depth(self) -> "LiveEvents":
        return LiveEvents(self.watcher, self.depth)

    def child(self) -> "LiveEvents":
        return LiveEvents(self.watcher, self.depth + 1)


def _value_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return left.keys() == right.keys() and all(
            _value_equal(value, right[key]) for key, value in left.items()
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _value_equal(a, b) for a, b in zip(left, right)
        )
    return bool(left == right)


def _format_number(value: int | float) -> str:
    """Render a Number for concatenation without a host-locale surprise.

    A whole float keeps no trailing ``.0`` so ``"n=" + 5.0`` reads as ``n=5``,
    matching how the value is written in source.
    """

    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class _Scope(dict):
    """A dict-compatible environment view over a chain of enclosing scopes.

    Reads fall through to the parent, so a loop body can see an outer `var`.
    `assign` walks back up to whichever scope actually owns the name and writes
    there, which is what makes `for x in v { total = total + x }` accumulate
    instead of writing into a throwaway copy.

    Subclasses ``dict`` so every existing ``name in environment`` and
    ``environment[name]`` call keeps working; only scope creation needs to know
    this class exists, and those go through `child()`.
    """

    __slots__ = ("_parent",)

    def __init__(self, source=None, parent: "_Scope | None" = None):
        super().__init__(source or {})
        self._parent = parent

    def __contains__(self, key: object) -> bool:
        if super().__contains__(key):
            return True
        return self._parent is not None and key in self._parent

    def __missing__(self, key: str) -> Any:
        if self._parent is None:
            raise KeyError(key)
        return self._parent[key]

    def assign(self, key: str, value: Any) -> None:
        if super().__contains__(key) or self._parent is None:
            self[key] = value
        else:
            self._parent.assign(key, value)

    def child(self) -> "_Scope":
        return _Scope(parent=self)


def _child_scope(environment: Any) -> _Scope:
    """Push a new scope, tolerating a plain dict for existing call paths."""
    return (
        environment.child() if isinstance(environment, _Scope) else _Scope(environment)
    )


def _choice_alternative(program: Program, name: str):
    """The alternative a constructor name names, or None."""

    for choice in program.choices:
        for alternative in choice.alternatives:
            if alternative.name == name:
                return alternative
    return None


def _evaluate_expression(
    expression: Expression | Assignment,
    environment: dict[str, Any],
    program: Program,
    functions: Mapping[str, FunctionDecl],
    function_events: list[dict[str, Any]],
    *,
    depth: int,
) -> Any:
    if isinstance(functions, _FunctionRegistry):
        functions.control.checkpoint()
    if isinstance(expression, MatchExpr):
        subject = _evaluate_expression(
            expression.subject,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        for arm in expression.arms:
            if arm.alternative is not None:
                if not (
                    isinstance(subject, dict)
                    and subject.get("$case") == arm.alternative
                ):
                    continue
                alternative = _choice_alternative(program, arm.alternative)
                if alternative is None:
                    continue
                scope = _child_scope(environment)
                for field, binding in zip(alternative.fields, arm.bindings):
                    scope[binding] = subject[field.name]
                return _evaluate_expression(
                    arm.value,
                    scope,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
            if arm.pattern is None or _value_equal(subject, arm.pattern.value):
                return _evaluate_expression(
                    arm.value,
                    environment,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
        raise RuntimeError("Non-exhaustive match reached execution")
    if isinstance(expression, Assignment):
        # The checker already proved the target exists, is a `var`, and that the
        # value matches its type, so this only has to perform the write.
        if not isinstance(environment, _Scope):
            raise RuntimeError("Assignment outside a scoped function body")
        environment.assign(
            expression.target,
            _evaluate_expression(
                expression.value,
                environment,
                program,
                functions,
                function_events,
                depth=depth,
            ),
        )
        return None
    if isinstance(expression, Block):
        inner = _child_scope(environment)
        for statement in expression.statements:
            if isinstance(statement, LocalBinding):
                value = _evaluate_expression(
                    statement.value,
                    inner,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
                if statement.type_name is not None:
                    validate(value, schema_for_type(program, statement.type_name))
                inner[statement.name] = value
            else:
                _evaluate_expression(
                    statement,
                    inner,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
        if expression.result is None:
            return None
        return _evaluate_expression(
            expression.result,
            inner,
            program,
            functions,
            function_events,
            depth=depth,
        )
    if isinstance(expression, LiteralExpr):
        return expression.value
    if isinstance(expression, FunctionExpr):
        # Anonymous function literal: evaluate to a closure value. The body
        # may only reference its own parameters and global functions (the
        # checker rejects captures for ``FunctionExpr``), so no environment
        # capture is needed at runtime.
        output_type = expression.output_type or "Text"
        synthetic_name = _next_inline_name(functions)
        inline_fn = FunctionDecl(
            name=synthetic_name,
            parameters=expression.parameters,
            output_type=output_type,
            return_value=expression.body,
            bindings=(),
            nested=(),
            recursion_limit=1,
            statements=(),
            order=(),
        )
        functions[synthetic_name] = inline_fn  # type: ignore[index]
        return {
            "$function": synthetic_name,
            "$type": function_type(
                tuple(Field(p.name, p.type_name) for p in expression.parameters),
                output_type,
            ),
            "$captures": {},
        }
    if isinstance(expression, VariableExpr):
        if expression.name not in environment:
            alternative = _choice_alternative(program, expression.name)
            if alternative is not None and not alternative.fields:
                return {"$case": alternative.name}
            raise RuntimeError(f"Workflow variable {expression.name!r} is unavailable")
        return environment[expression.name]
    if isinstance(expression, FieldExpr):
        base = _evaluate_expression(
            expression.base,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        if not isinstance(base, dict):
            raise RuntimeError(
                f"Cannot read field {expression.field_name!r} from "
                f"{type(base).__name__}"
            )
        if expression.field_name not in base:
            raise RuntimeError(
                f"Workflow result has no field {expression.field_name!r}"
            )
        return base[expression.field_name]
    if isinstance(expression, IndexExpr):
        base = _evaluate_expression(
            expression.base,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        index = _evaluate_expression(
            expression.index,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        if not isinstance(base, list):
            raise RuntimeError(f"Cannot index non-array value {type(base).__name__}")
        if not isinstance(index, int) or isinstance(index, bool):
            raise RuntimeError("Array indexes must be integers")
        try:
            return base[index]
        except IndexError as exc:
            raise RuntimeError(f"Array index {index} is out of range") from exc
    if isinstance(expression, ArrayExpr):
        return [
            _evaluate_expression(
                item,
                environment,
                program,
                functions,
                function_events,
                depth=depth,
            )
            for item in expression.items
        ]
    if isinstance(expression, SetExpr):
        # A set is kept as its elements, once each, in their one order, so it
        # prints, compares and serializes exactly as the list it is.
        return set_value(
            [
                _evaluate_expression(
                    item,
                    environment,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
                for item in expression.items
            ]
        )
    if isinstance(expression, RecordExpr):
        copied: dict[str, Any] = {}
        if expression.base is not None:
            # A copy with some fields changed; the record it copies is not.
            copied = dict(
                _evaluate_expression(
                    expression.base,
                    environment,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
            )
        return {
            **copied,
            **{
                name: _evaluate_expression(
                    value,
                    environment,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
                for name, value in expression.fields
            },
        }
    if isinstance(expression, MethodCallExpr):
        receiver = _evaluate_expression(
            expression.target,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        if isinstance(receiver, dict) and expression.method not in _MAP_METHODS:
            # A record's own function. Which record this is, is told from
            # its fields; the checker made sure that cannot be mistaken.
            keys = set(receiver)
            owner = next(
                (
                    record
                    for record in program.records
                    if expression.method in record.methods
                    and {field.name for field in record.fields} == keys
                ),
                None,
            )
            if owner is not None:
                belonging = functions[method_function(owner.name, expression.method)]
                return _evaluate_expression(
                    FunctionCallExpr(
                        belonging.name,
                        (
                            ("self", LiteralExpr(receiver)),
                            *resolve_unnamed(
                                expression.arguments,
                                [item.name for item in belonging.parameters[1:]],
                            ),
                        ),
                    ),
                    environment,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
        method = resolve_method_for_value(receiver, expression.method)
        method_arguments = {
            name: _evaluate_expression(
                argument,
                environment,
                program,
                functions,
                function_events,
                depth=depth,
            )
            for name, argument in resolve_unnamed(
                expression.arguments, [name for name, _ in method.parameters]
            )
        }
        return call_method(method, receiver, method_arguments)
    if isinstance(expression, UnaryExpr):
        operand = _evaluate_expression(
            expression.operand,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        return not operand if expression.operator == "not" else -operand
    if isinstance(expression, BinaryExpr):
        left = _evaluate_expression(
            expression.left,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        if expression.operator == "and" and not left:
            return False
        if expression.operator == "or" and left:
            return True
        right = _evaluate_expression(
            expression.right,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        if expression.operator == "+":
            # The checker admits Text+Text and Text+Number as concatenation.
            # The runtime must honor exactly what the checker allows, so a
            # Number operand is rendered rather than raising a host TypeError.
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if (
                isinstance(left, str)
                and isinstance(right, (int, float))
                and not isinstance(right, bool)
            ):
                return left + _format_number(right)
            if (
                isinstance(left, (int, float))
                and isinstance(right, str)
                and not isinstance(left, bool)
            ):
                return _format_number(left) + right
            return left + right
        if expression.operator == "-":
            return left - right
        if expression.operator == "*":
            return left * right
        if expression.operator == "/":
            if right == 0:
                raise RuntimeError("Division by zero")
            return left / right
        if expression.operator == "%":
            if right == 0:
                raise RuntimeError("Remainder by zero")
            # Floored remainder: the result takes the sign of the divisor.
            return left % right
        if expression.operator == "<":
            return left < right
        if expression.operator == "<=":
            return left <= right
        if expression.operator == ">":
            return left > right
        if expression.operator == ">=":
            return left >= right
        if expression.operator in {"==", "!="}:
            equal = _value_equal(left, right)
            return equal if expression.operator == "==" else not equal
        if expression.operator == "and":
            return bool(right)
        if expression.operator == "or":
            return bool(right)
        raise RuntimeError(f"Unknown binary operator {expression.operator!r}")
    if isinstance(expression, ConditionalExpr):
        condition = _evaluate_expression(
            expression.condition,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        branch = expression.when_true if condition else expression.when_false
        return _evaluate_expression(
            branch,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
    if isinstance(expression, FunctionRefExpr):
        captures = {
            name: _evaluate_expression(
                value, environment, program, functions, function_events, depth=depth
            )
            for name, value in expression.captures
        }
        return {
            "$function": expression.function_name,
            "$type": public_type(functions[expression.function_name]),
            "$captures": deepcopy(captures),
        }
    if isinstance(expression, FunctionCallExpr):
        argument_events: list[dict[str, Any]] = []
        alternative = (
            None
            if expression.function_name in environment
            else _choice_alternative(program, expression.function_name)
        )
        if alternative is not None:
            named = resolve_unnamed(
                expression.arguments,
                [field.name for field in alternative.fields],
            )
            fields = {
                name: _evaluate_expression(
                    value,
                    environment,
                    program,
                    functions,
                    argument_events,
                    depth=depth,
                )
                for name, value in named
            }
            return {"$case": alternative.name, **fields}
        arguments = {
            name: _evaluate_expression(
                value,
                environment,
                program,
                functions,
                argument_events,
                depth=depth,
            )
            for name, value in expression.arguments
        }
        function, captures = _resolve_function(
            expression.function_name, environment, functions
        )
        if set(arguments) & set(captures):
            raise RuntimeError("Cannot override lexical captures")
        call_result, call_events = _execute_function(
            program,
            function,
            {**arguments, **captures},
            functions,
            argument_events=argument_events,
            depth=depth + 1,
        )
        function_events.extend(call_events)
        return call_result
    if isinstance(expression, ForExpr):
        # Functional map: bind item_name per element in a child scope and
        # collect the body results into a new array.
        sequence = _evaluate_expression(
            expression.sequence,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        if not isinstance(sequence, list):
            raise RuntimeError("for loop requires an array sequence")
        if expression.capped and len(sequence) > expression.limit:
            raise RuntimeError(
                f"for loop exceeded its limit of {expression.limit} iterations"
            )
        collected: list[Any] = []
        for element in sequence:
            if isinstance(functions, _FunctionRegistry):
                functions.control.consume("loop_iterations")
            scope = _child_scope(environment)
            scope[expression.item_name] = element
            if expression.condition is not None and not _evaluate_expression(
                expression.condition,
                scope,
                program,
                functions,
                function_events,
                depth=depth + 1,
            ):
                continue
            try:
                collected.append(
                    _evaluate_expression(
                        expression.body,
                        scope,
                        program,
                        functions,
                        function_events,
                        depth=depth + 1,
                    )
                )
            except _BreakLoop:
                break
            except _ContinueLoop:
                continue
        return collected
    if isinstance(expression, RepeatExpr):
        # Evaluated up to count times; yields the last result.
        raw_count = _evaluate_expression(
            expression.count,
            environment,
            program,
            functions,
            function_events,
            depth=depth,
        )
        if isinstance(raw_count, bool) or not isinstance(raw_count, (int, float)):
            raise RuntimeError("repeat count must be a number")
        count = int(raw_count)
        if count < 0 or count != raw_count:
            raise RuntimeError("repeat count must be a whole number, zero or more")
        result: Any = None
        for _ in range(count):
            if isinstance(functions, _FunctionRegistry):
                functions.control.consume("loop_iterations")
            scope = _child_scope(environment)
            try:
                result = _evaluate_expression(
                    expression.body,
                    scope,
                    program,
                    functions,
                    function_events,
                    depth=depth + 1,
                )
            except _BreakLoop:
                break
            except _ContinueLoop:
                continue
        return result
    if isinstance(expression, FailExpr):
        raise Failure(
            str(
                _evaluate_expression(
                    expression.message,
                    environment,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
            )
        )
    if isinstance(expression, TryExpr):
        attempts = expression.retry + 1
        while True:
            attempts -= 1
            recorded = len(function_events)
            scope = (
                environment.child()
                if isinstance(environment, _Scope)
                else _Scope(environment)
            )
            try:
                value = _evaluate_expression(
                    expression.body,
                    scope,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
            except ExecutionError:
                # A spent budget or a cancelled run is not a failure of the
                # body. Nothing may catch it.
                raise
            except RuntimeError as failure:
                # What the body recorded before it failed did not happen as
                # far as the trace is concerned.
                del function_events[recorded:]
                if attempts > 0:
                    continue
                if expression.fallback is None:
                    raise
                rescue = (
                    environment.child()
                    if isinstance(environment, _Scope)
                    else _Scope(environment)
                )
                if expression.error_name is not None:
                    rescue[expression.error_name] = str(failure)[:500]
                return _evaluate_expression(
                    expression.fallback,
                    rescue,
                    program,
                    functions,
                    function_events,
                    depth=depth,
                )
            return value
    if isinstance(expression, BreakExpr):
        raise _BreakLoop
    if isinstance(expression, ContinueExpr):
        raise _ContinueLoop
    if isinstance(expression, ReturnExpr):
        raise _FunctionReturn(
            _evaluate_expression(
                expression.value,
                environment,
                program,
                functions,
                function_events,
                depth=depth,
            )
        )
    raise RuntimeError("Workflow contains an unsupported expression")


def _resolve_function(
    name: str,
    environment: Mapping[str, Any],
    functions: Mapping[str, FunctionDecl],
) -> tuple[FunctionDecl, dict[str, Any]]:
    if name not in environment:
        return functions[name], {}
    closure = environment[name]
    if not isinstance(closure, dict) or set(closure) != {
        "$function",
        "$type",
        "$captures",
    }:
        raise RuntimeError("Invalid function value")
    target = closure["$function"]
    if not isinstance(target, str) or target not in functions:
        raise RuntimeError("Unknown closure target")
    function = functions[target]
    captures = closure["$captures"]
    if closure["$type"] != public_type(function) or not isinstance(captures, dict):
        raise RuntimeError("Closure signature mismatch")
    if set(captures) != {
        p.name for p in function.parameters if p.name.startswith("$capture:")
    }:
        raise RuntimeError("Closure capture mismatch")
    return function, captures


def _call_declared_tool(
    tool: ToolDecl,
    arguments: dict[str, Any],
    input_schema: dict,
    output_schema: dict,
    mcp_commands: dict[str, Sequence[str]] | None,
    manifest: MCPManifest | Mapping[str, MCPManifest] | None,
) -> tuple[object, str]:
    if isinstance(manifest, Mapping):
        # An environment pins a manifest for each server it names.
        manifest = manifest.get(tool.source)
    if mcp_commands is not None and tool.source in mcp_commands:
        if manifest is None:
            raise ManifestError(
                "Live MCP execution requires a pinned manifest; pass --mcp-manifest"
            )
        if manifest.source != tool.source:
            raise ManifestError(
                f"Pinned manifest source {manifest.source!r} does not match tool source {tool.source!r}"
            )
        pinned = manifest.tools.get(tool.operation)
        if pinned is None:
            raise ManifestError(
                f"No pinned manifest entry for MCP tool {tool.operation!r}"
            )
        if not schemas_equal(pinned.input_schema, input_schema):
            raise ManifestError(
                f"Pinned input schema for {tool.operation!r} does not match "
                f"Kosika record {tool.input!r}"
            )
        if not schemas_equal(pinned.output_schema, output_schema):
            raise ManifestError(
                f"Pinned output schema for {tool.operation!r} does not match Kosika record {tool.output!r}"
            )
        with MCPStdioClient(mcp_commands[tool.source]) as client:
            verify_server(client, manifest)
            advertised = client.require_tool(tool.operation)
            result = client.call_tool(
                advertised.name,
                arguments,
                input_schema=pinned.input_schema,
                output_schema=output_schema,
            )
            return result, "stdio"
    return MockMCP().call(tool.source, tool.operation), "mock"


def _parameter_schema(program: Program, fields: Sequence[Field]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            field.name: schema_for_type(program, field.type_name) for field in fields
        },
        "required": [field.name for field in fields],
        "additionalProperties": False,
    }


def _execute_function(
    program: Program,
    function: FunctionDecl,
    arguments: dict[str, Any],
    functions: Mapping[str, FunctionDecl],
    *,
    argument_events: list[dict[str, Any]],
    depth: int,
) -> tuple[Any, list[dict[str, Any]]]:
    if not isinstance(functions, _FunctionRegistry):
        raise RuntimeError("Function execution requires a bounded registry")
    # Optional pure-function result cache.
    if functions.cache is not None:
        cached = functions.cache.get(function.name, arguments)
        if cached is not None:
            functions.control.checkpoint()
            # A cache hit is still a real invocation, so it is published as a
            # normal call/return pair marked ``cache_hit``. Omitting the event
            # would leave a trace that silently drops every cached execution,
            # and would hide the operation from the intelligence recorder.
            input_schema = _parameter_schema(program, function.parameters)
            output_schema = schema_for_type(program, function.output_type)
            return cached, [
                _event(
                    "function_call",
                    function=function.name,
                    arguments=arguments,
                    input_schema=input_schema,
                    output_schema=output_schema,
                    expression_events=[],
                    cache_hit=True,
                ),
                _event(
                    "function_return",
                    function=function.name,
                    result=cached,
                    events=[],
                    cache_hit=True,
                ),
            ]
    limit = function.recursion_limit or 1
    if functions.active.count(function.name) >= limit:
        raise RuntimeError(f"Recursion limit {limit} exceeded for {function.name!r}")
    functions.control.consume("function_calls")
    functions.active.append(function.name)
    try:
        return _execute_function_body(
            program,
            function,
            arguments,
            functions,
            argument_events=argument_events,
            depth=depth,
        )
    except (Exception, KeyboardInterrupt):
        if not functions.control.failure_stack:
            functions.control.failure_stack = list(functions.active)
        raise
    finally:
        functions.active.pop()


def _execute_function_body(
    program: Program,
    function: FunctionDecl,
    arguments: dict[str, Any],
    functions: Mapping[str, FunctionDecl],
    *,
    argument_events: list[dict[str, Any]],
    depth: int,
) -> tuple[Any, list[dict[str, Any]]]:
    if depth >= 128:
        raise RuntimeError("Function call depth exceeds 128")
    input_schema = _parameter_schema(program, function.parameters)
    output_schema = schema_for_type(program, function.output_type)
    validate(arguments, input_schema)
    body_events: list[dict[str, Any]] = []
    local_environment = _Scope(arguments)
    try:
        for binding in function_body(function):
            if not isinstance(binding, LocalBinding):
                _evaluate_expression(
                    binding,
                    local_environment,
                    program,
                    functions,
                    body_events,
                    depth=depth,
                )
                continue
            value = _evaluate_expression(
                binding.value,
                local_environment,
                program,
                functions,
                body_events,
                depth=depth,
            )
            # An inferred binding has no declared type, so there is no contract to
            # re-check here; the checker already resolved and proved it.
            if binding.type_name is not None:
                validate(value, schema_for_type(program, binding.type_name))
            local_environment[binding.name] = value
        result = _evaluate_expression(
            function.return_value,
            local_environment,
            program,
            functions,
            body_events,
            depth=depth,
        )
    except _FunctionReturn as early:
        # An early return supplies the result; it is validated below
        # exactly like the final one.
        result = early.value
    validate(result, output_schema)
    if function.ensures is not None:
        # The promise is kept or the call fails; a postcondition that is not
        # checked on every call is a comment, not a contract.
        local_environment["result"] = result
        if not _evaluate_expression(
            function.ensures,
            local_environment,
            program,
            functions,
            body_events,
            depth=depth,
        ):
            raise RuntimeError(f"ensures failed: {function.ensures_text}")
    # Optional pure-function result cache — safe because these functions are
    # deterministic and free of model/tool/host authority.
    if isinstance(functions, _FunctionRegistry) and functions.cache is not None:
        functions.cache.put(function.name, arguments, result)
    return result, [
        _event(
            "function_call",
            function=function.name,
            arguments=arguments,
            input_schema=input_schema,
            output_schema=output_schema,
            expression_events=argument_events,
        ),
        _event(
            "function_return",
            function=function.name,
            result=result,
            events=body_events,
        ),
    ]


def _write_trace(trace_path: str | Path, events: list[dict[str, Any]]) -> None:
    path = Path(trace_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (
        "\n".join(json.dumps(item, sort_keys=True, allow_nan=False) for item in events)
        + "\n"
    )
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".kosika-trace-",
            delete=False,
        ) as stream:
            temporary = stream.name
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def _verifier(
    step: Step,
    environment: dict[str, Any],
    program: Program,
    functions: Mapping[str, FunctionDecl],
    call_workflow: Callable[[WorkflowCall, dict[str, Any], tuple[str, ...]], Any]
    | None = None,
    scope: tuple[str, ...] = (),
) -> Callable[[dict[str, Any]], tuple[str, Any]]:
    """The step's own check, as something that judges one answer.

    The check is an ordinary function of the program, or a workflow of it
    when the check needs a tool: a workflow is run here, and what it gives
    back is the reason the answer is refused. Either way it sees the answer
    under the step's name, beside everything earlier steps produced, and a
    function's own work is returned as events so the trace can keep them.
    """

    assert step.verify is not None
    check_call = step.verify

    def judge(candidate: dict[str, Any]) -> tuple[str, Any]:
        seen = {**environment, step.binding_name: candidate}
        argument_events: list[dict[str, Any]] = []
        arguments = {
            name: _evaluate_expression(
                expression, seen, program, functions, argument_events, depth=-1
            )
            for name, expression in check_call.arguments
        }
        if isinstance(check_call, WorkflowCall):
            if call_workflow is None:
                raise RuntimeError(
                    f"Step {step.name!r} is checked by a workflow, and no run "
                    "of one can be made here"
                )
            complaint = _check_complaint(call_workflow(check_call, arguments, scope))
            # A workflow check is kept by what it said: a workflow call is
            # not a function's two events, and it is the verdict that was
            # asked for, not the tool calls it made on the way.
            return complaint, {
                "workflow": check_call.workflow_name,
                "complaint": complaint.strip(),
            }
        function, captures = _resolve_function(
            check_call.function_name, seen, functions
        )
        verdict, function_trace = _execute_function(
            program,
            function,
            {**arguments, **captures},
            functions,
            argument_events=argument_events,
            depth=0,
        )
        return (verdict if isinstance(verdict, str) else ""), list(function_trace)

    return judge


def _check_complaint(verdict: Any) -> str:
    """What a check says is wrong with an answer: its text, or its reasons.

    A function check returns the reason as Text. A workflow check returns a
    record of one field, the reasons as `Text[]`, since a workflow gives
    back a record: they are joined into the one reason a model is shown.
    """

    if isinstance(verdict, str):
        return verdict
    if isinstance(verdict, dict) and len(verdict) == 1:
        verdict = next(iter(verdict.values()))
    if isinstance(verdict, (list, tuple)):
        return "; ".join(str(reason) for reason in verdict if str(reason).strip())
    return ""


def _ask_model(
    provider: ModelProvider,
    model: ModelDecl,
    arguments: dict[str, Any],
    asked_schema: dict[str, Any],
    *,
    retries: int,
    verify_answer: Callable[[dict[str, Any]], tuple[str, Any]] | None = None,
    mind: "MindHooks | None" = None,
    note: str = "",
    step: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Ask a model for one accepted answer.

    `verify`: the program's own check is given each answer that is otherwise
    acceptable. What it returns is the complaint; a complaint rejects the
    answer like any other fault, so `retry` shows it back to the model.

    `retry N`: a rejected answer is shown back to the model with the reason,
    up to N more times. Every attempt is a model call for the limits, and
    every rejected one is kept in the trace.

    `mind`: what the Mind layer has to say about this call. Its `context` is
    folded into what the model is asked, so the model reasons with what it
    resonates with; its `verify` is reflected on every answer the program's own
    check also accepts, and a complaint refuses the answer like any other fault.

    `note`: what this call is asked that the declaration does not say, such as
    why an agent's own work could not answer. It is added to the model's task,
    not to its input, so the answer keeps the shape it was declared with.

    Both are kept in the trace under `mind`, beside the answer. They are not
    kept as `verified`: that field is the program's own check, recorded as the
    function call it was, which a replay proves again. The Mind layer is not a
    function of the program, so it claims no such record.
    """

    asked = arguments
    # The declaration's own words first, then why this call is being made.
    instruction = " ".join(part for part in (model.instruction, note) if part) or None
    retrieved = ""
    if mind is not None and mind.context is not None:
        retrieved = mind.context(arguments)
        asked = {**arguments, "mind_context": retrieved}
    rejected: list[tuple[str, str]] = []
    while True:
        answered = None
        try:
            result, response = call_model(
                provider,
                asked,
                asked_schema,
                instruction=instruction,
                model=model.deployment,
                temperature=model.parameters.temperature,
                max_output_tokens=model.parameters.max_output_tokens,
                top_p=model.parameters.top_p,
                frequency_penalty=model.parameters.frequency_penalty,
                presence_penalty=model.parameters.presence_penalty,
                stop=model.parameters.stop,
                rejected=tuple(rejected),
                plain=_plain_field(model, asked_schema),
                step=step,
            )
            answered = response["content"]
            if model.evidence is not None:
                result, quotes = split(result)
                try:
                    verify(model.evidence, arguments, result, quotes)
                except EvidenceError as exc:
                    # A model that is only a record shape has no verb, and a
                    # message that begins "None answered" tells nobody which
                    # step to look at.
                    raise ThinkingAnswerError(
                        f"{model.verb or model.name} answered without evidence: {exc}"
                    ) from exc
                response = {**response, "evidence": quotes}
            check_answer(model, arguments, result)
            if verify_answer is not None:
                complaint, checked = verify_answer(result)
                if complaint.strip():
                    raise RejectedAnswer(
                        f"The answer was checked and refused: {complaint.strip()}",
                        answered,
                    )
                response = {**response, "verified": checked}
            if mind is not None and mind.verify is not None:
                complaint, judged = mind.verify(result)
                if complaint.strip():
                    raise RejectedAnswer(
                        f"The Mind layer reflected and refused: {complaint.strip()}",
                        answered,
                    )
                response = {**response, "mind": {**judged, "retrieved": retrieved}}
            elif retrieved:
                response = {**response, "mind": {"retrieved": retrieved}}
            break
        except (RejectedAnswer, ThinkingAnswerError) as exc:
            if len(rejected) >= retries:
                raise
            if isinstance(exc, RejectedAnswer):
                answered = exc.content
            rejected.append((cast(str, answered), str(exc)))
    if rejected:
        response = {
            **response,
            "rejected": [
                {"content": content, "reason": reason} for content, reason in rejected
            ],
        }
    return result, response


def _ask_with_votes(
    voters: list[tuple[ModelProvider, ModelDecl]],
    arguments: dict[str, Any],
    asked_schema: dict[str, Any],
    *,
    retries: int,
    votes: int,
    verify_answer: Callable[[dict[str, Any]], tuple[str, Any]] | None = None,
    mind: "MindHooks | None" = None,
    note: str = "",
    step: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """`vote N`: ask N times and accept only what more than half agree on.

    Two answers agree when they give the same label (`classify`), the same
    answer (`decide`), or the same record (anything else). A ballot whose
    answer is rejected counts as a vote for nothing. The step's value is the
    first answer on the winning side. When the step lists several models,
    they take turns: ballot 1 asks the first, ballot 2 the second, and so on.
    """

    provider, model = voters[0]
    if votes == 0:
        return _ask_model(
            provider,
            model,
            arguments,
            asked_schema,
            retries=retries,
            verify_answer=verify_answer,
            mind=mind,
            note=note,
            step=step,
        )
    field = {"classify": "label", "decide": "answer"}.get(model.verb or "")
    ballots: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    failed: list[str] = []
    asked_models: list[str] = []
    for ballot in range(votes):
        provider, voter = voters[ballot % len(voters)]
        asked_models.append(voter.provider or voter.name)
        try:
            result, response = _ask_model(
                provider,
                voter,
                arguments,
                asked_schema,
                retries=retries,
                verify_answer=verify_answer,
                mind=mind,
                note=note,
                step=step,
            )
        except (RejectedAnswer, ThinkingAnswerError) as exc:
            failed.append(str(exc))
            continue
        choice = result[field] if field is not None else result
        ballots.append((json.dumps(choice, sort_keys=True), result, response))
    counts: dict[str, int] = {}
    for key, _, _ in ballots:
        counts[key] = counts.get(key, 0) + 1
    winner = max(counts, key=lambda key: counts[key]) if counts else None
    if winner is None or counts[winner] * 2 <= votes:
        tally = ", ".join(f"{count} for {key}" for key, count in sorted(counts.items()))
        raise ThinkingAnswerError(
            f"{model.verb or 'model'} answers did not agree: of {votes} asked, "
            f"{tally or 'none were accepted'}"
            + (f", {len(failed)} rejected" if failed and counts else "")
        )
    result, response = next(
        (result, response) for key, result, response in ballots if key == winner
    )
    return result, {
        **response,
        "votes": {
            "asked": votes,
            "agreed": counts[winner],
            "tally": dict(sorted(counts.items())),
            "rejected": failed,
            "models": asked_models,
        },
    }


def _question_of(arguments: Mapping[str, Any]) -> str:
    """What a model step is asked, as words: the text it is given, without
    field names, and without lists such as the choices of a `classify`,
    which are the same every time."""

    found: list[str] = []

    def collect(value: Any) -> None:
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, dict):
            for key in sorted(value):
                collect(value[key])

    for name in sorted(arguments):
        collect(arguments[name])
    return "\n".join(found)


def _plain_field(model: ModelDecl, schema: dict[str, Any]) -> str | None:
    """The one Text field a plain answer fills, for a model `as text`."""

    if not model.plain:
        return None
    return next(iter(schema.get("properties", {})), None)


def _context_of(arguments: Mapping[str, Any], question: str) -> str:
    """The inputs a question was asked about, apart from the question itself.

    A near step may reuse an answer for a question written differently, but
    never for other inputs, so what the question was read from is dropped
    and the amounts, flags, lists and choices are kept: two runs that differ
    in any of those get different contexts, and the lesson does not cross.
    """

    def without(value: Any) -> Any:
        if isinstance(value, str):
            return None if question and question in value else value
        if isinstance(value, Mapping):
            return {
                key: kept
                for key, kept in ((k, without(v)) for k, v in value.items())
                if kept is not None
            }
        if isinstance(value, list):
            return [without(item) for item in value]
        return value

    kept = {name: without(value) for name, value in arguments.items()}
    return json.dumps(
        {name: value for name, value in kept.items() if value is not None},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _lesson_name(workflow: str, step: str, model: ModelDecl) -> str:
    """The lessons of one step, kept apart from those of any other step
    and of an earlier version of its model: a model declared differently
    starts learning again. Both engines make the same name, from the
    declaration written out in one fixed form (`lessonName` in
    native/lessons.go), so each finds the lessons the other kept."""

    def number(value: float | int | None) -> float | int | None:
        if value is None:
            return None
        value = float(value)
        return int(value) if value.is_integer() and abs(value) < 1e15 else value

    parameters = model.parameters
    declared = {
        "name": model.name,
        "input": model.input,
        "output": model.output,
        "deployment": model.deployment,
        "provider": model.provider,
        "verb": model.verb,
        "evidence": model.evidence,
        "plain": model.plain,
        "temperature": number(parameters.temperature),
        "max_output_tokens": parameters.max_output_tokens,
        "top_p": number(parameters.top_p),
        "frequency_penalty": number(parameters.frequency_penalty),
        "presence_penalty": number(parameters.presence_penalty),
        "stop": list(parameters.stop),
    }
    digest = hashlib.sha256(
        json.dumps(
            declared, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()[:10]
    return f"{workflow}.{step}.{model.name}.{digest}"


def _earlier_lesson_name(workflow: str, step: str, model: ModelDecl) -> str:
    """The name lessons were kept under before both engines shared one,
    made from this engine's own record of the model. Lessons found under
    it are moved to the shared name."""

    declared = hashlib.sha256(
        json.dumps(asdict(model), sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:10]
    return f"{workflow}.{step}.{model.name}.{declared}"


def run(
    program: Program,
    workflow_name: str,
    trace_path: str | Path | None,
    *,
    mcp_commands: dict[str, Sequence[str]] | None = None,
    manifest: MCPManifest | Mapping[str, MCPManifest] | None = None,
    inputs: dict[str, Any] | None = None,
    model_bindings: Mapping[str, ModelProvider] | None = None,
    tool_bindings: Mapping[str, ToolExecutor] | None = None,
    database_tables: Mapping[str, Mapping[str, str]] | None = None,
    session: ExecutionSession | None = None,
    limits: ExecutionLimits | None = None,
    cancel: threading.Event | None = None,
    intelligence: IntelligenceRecorder | None = None,
    function_cache: FunctionResultCache | None = None,
    on_event: Callable[[dict[str, Any], int], None] | None = None,
    skills: SkillCatalog | None = None,
    lessons: Lessons | None = None,
    mind: "MindHooks | None" = None,
    _events_out: list[dict[str, Any]] | None = None,
    _scope: tuple[str, ...] = (),
    _control: ExecutionControl | None = None,
) -> dict[str, Any]:
    if _control is None:
        # The workflow being run may declare a budget, which tightens the
        # caller's limits for the whole run, including workflows it calls.
        declared = next(
            (item.budget for item in program.workflows if item.name == workflow_name),
            (),
        )
        _control = ExecutionControl(
            within_budget(limits or ExecutionLimits(), declared), cancel
        )
        # What the program's learning steps have learned, for the whole
        # run, including the workflows it calls.
        _control.lessons = lessons
        # What the Mind layer resonates and reflects, for the whole run,
        # folded into every model call the workflow makes.
        _control.mind = mind
        # The clock and chance need no grant; see kosika.ambient. A caller
        # may still supply its own, as a test does with scripted answers.
        ambient = bind_ambient_tools(program)
        if ambient:
            tool_bindings = {**ambient, **(tool_bindings or {})}
        if program.boards:
            # A board lives for exactly this run. A caller that runs several
            # workflows as one, such as a swarm, passes its own instead.
            tool_bindings = {
                **bind_board_tools(program, BoardStore()),
                **(tool_bindings or {}),
            }
    control = _control
    control.scope = (*_scope, workflow_name)
    events: list[dict[str, Any]] = []
    if on_event is not None:
        events = LiveEvents(on_event)
    elif isinstance(_events_out, LiveEvents):
        # A called workflow reports as it goes too, one level deeper.
        events = _events_out.same_depth()
    try:
        control.checkpoint()
        result = _run_workflow(
            program,
            workflow_name,
            None,
            mcp_commands=mcp_commands,
            manifest=manifest,
            inputs=inputs,
            model_bindings=model_bindings,
            tool_bindings=tool_bindings,
            database_tables=database_tables,
            session=session,
            _events_out=events,
            _scope=_scope,
            _control=control,
            intelligence=intelligence,
            function_cache=function_cache,
            skills=skills,
        )
    except (Exception, KeyboardInterrupt) as exc:
        interrupted = isinstance(exc, KeyboardInterrupt)
        code = (
            "cancelled"
            if interrupted
            else (
                "approval_required"
                if isinstance(exc, ApprovalRequiredError)
                else exc.code
                if isinstance(exc, ExecutionError)
                and exc.code
                in {
                    "cancelled",
                    "deadline",
                    "budget",
                    "approval_required",
                    "usage_unknown",
                    "transient",
                }
                else "runtime_error"
            )
        )
        if not events:
            events.append(_event("run_start", workflow=workflow_name, trace_version=5))
        terminal = "run_cancelled" if code == "cancelled" else "run_failed"
        if code == "approval_required":
            terminal = "run_paused"
        events.append(
            _event(
                terminal,
                workflow=workflow_name,
                scope=list(control.scope),
                error={"code": code, "type": type(exc).__name__},
                execution=control.snapshot(),
            )
        )
        if _events_out is not None:
            _events_out.extend(events)
        if trace_path is not None:
            try:
                _write_trace(trace_path, events)
            except (OSError, ValueError, TypeError):
                add_note = getattr(exc, "add_note", None)
                if callable(add_note):
                    add_note("Could not persist the execution failure trace")
        if interrupted:
            control.cancel.set()
            raise ExecutionError("cancelled", "Execution was cancelled") from exc
        raise
    if events and events[-1].get("event") == "run_complete":
        events[-1]["execution"] = control.snapshot()
    if _events_out is not None:
        _events_out.extend(events)
    if trace_path is not None:
        _write_trace(trace_path, events)
    return result


def _entry_point_error(program: Program, workflow_name: str) -> str:
    """Explain a missing entry point, including when a swarm is the real reason.

    A program whose only entry point is a declared swarm has nothing to run.
    Reporting ``Unknown workflow 'main'`` there is worse than unhelpful: it reads
    as a forgotten ``main`` and sends the reader looking for the wrong bug. The
    swarm is the honest answer, so the error says so and names what can be run.
    """

    if program.swarms:
        names = ", ".join(sorted(swarm.name for swarm in program.swarms))
        available = sorted(workflow.name for workflow in program.workflows)
        entry = (
            f"This program declares swarm(s) {names}, and a declared swarm is "
            "not an executable entry point for `run`, so there is nothing to run "
            f"for {workflow_name!r}. A swarm runs only under approval through "
            "`kosika swarm`."
        )
        if available:
            entry += f" Runnable workflow(s): {', '.join(available)}."
        else:
            entry += " This program declares no workflow to run."
        return entry
    return f"Unknown workflow {workflow_name!r}"


def _otherwise_takes(exc: BaseException) -> bool:
    """Whether a step's `otherwise` takes this stop — and so whether an agent's
    model is asked in the work's stead: a failure of the work itself. A budget,
    a deadline, a cancellation or a missing approval is a limit of the run, and
    is never taken; a provider failure or a journal mismatch is the work's."""

    if isinstance(exc, ApprovalRequiredError):
        return False
    if isinstance(exc, ExecutionError):
        return exc.code in {"checkpoint_mismatch", "provider"}
    return True


def _run_workflow(
    program: Program,
    workflow_name: str,
    trace_path: str | Path | None,
    *,
    mcp_commands: dict[str, Sequence[str]] | None = None,
    manifest: MCPManifest | Mapping[str, MCPManifest] | None = None,
    inputs: dict[str, Any] | None = None,
    model_bindings: Mapping[str, ModelProvider] | None = None,
    tool_bindings: Mapping[str, ToolExecutor] | None = None,
    database_tables: Mapping[str, Mapping[str, str]] | None = None,
    _events_out: list[dict[str, Any]] | None = None,
    session: ExecutionSession | None = None,
    _scope: tuple[str, ...] = (),
    _control: ExecutionControl,
    intelligence: IntelligenceRecorder | None = None,
    function_cache: FunctionResultCache | None = None,
    skills: SkillCatalog | None = None,
) -> dict[str, Any]:
    if len(_scope) > 64:
        raise ValueError("Workflow call depth exceeds 32")
    if (
        session is not None
        and session.active
        and session.owner != threading.get_ident()
    ):
        raise RuntimeError("Execution session is already active in another thread")
    if session is not None and not session.active:
        with session.lock():
            return _run_workflow(
                program,
                workflow_name,
                trace_path,
                mcp_commands=mcp_commands,
                manifest=manifest,
                inputs=inputs,
                model_bindings=model_bindings,
                tool_bindings=tool_bindings,
                database_tables=database_tables,
                session=session,
                _events_out=_events_out,
                _scope=_scope,
                _control=_control,
                intelligence=intelligence,
                function_cache=function_cache,
                skills=skills,
            )
    check(program)
    workflow = next(
        (item for item in program.workflows if item.name == workflow_name), None
    )
    if workflow is None:
        raise ValueError(_entry_point_error(program, workflow_name))
    tools = {tool.name: tool for tool in program.tools}
    agents = {agent.name: agent for agent in program.agents}
    models = {model.name: model for model in program.models}
    workflows = {item.name: item for item in program.workflows}
    functions = _FunctionRegistry(
        program.functions, _control, cache=function_cache, intel=intelligence
    )
    providers = {
        name: _control.provider(provider)
        for name, provider in (model_bindings or {}).items()
    }
    host_tools = dict(tool_bindings or {})
    if set(host_tools) - set(tools):
        raise ValueError("Host supplied bindings for undeclared tools")
    if set(providers) - set(models):
        raise ValueError("Host supplied bindings for undeclared models")
    environment: dict[str, Any] = dict(inputs or {})
    expected_inputs = {parameter.name for parameter in workflow.parameters}
    if set(environment) != expected_inputs:
        raise ValueError(
            f"Workflow requires input parameters {sorted(expected_inputs)!r}"
        )
    for parameter in workflow.parameters:
        validate(
            environment[parameter.name], schema_for_record(program, parameter.type_name)
        )
        # A set in an input is only checked as an array, so it is made the
        # set its type promises here, as it enters.
        environment[parameter.name] = conform(
            program, environment[parameter.name], parameter.type_name
        )
    json.dumps(environment, allow_nan=False)
    if session is not None and not _scope:
        session.bind(
            {
                "program": program_payload(program),
                "workflow": workflow_name,
                "inputs": environment,
                "manifest": (
                    {source: asdict(item) for source, item in manifest.items()}
                    if isinstance(manifest, Mapping)
                    else asdict(manifest)
                    if manifest
                    else None
                ),
                "mcp_commands": mcp_commands,
            }
        )
    # Preflight every capability before invoking any tool in the workflow.
    # A step is `chosen` when it is reached only through a `match` branch,
    # so this run may never make it. Its models and memories must still be
    # granted up front, but a missing approval session is not an error until
    # the step is actually taken; the call itself refuses then.
    pending: list[tuple[Step, bool]] = [(item, False) for item in workflow.steps]
    visited_workflows: set[tuple[str, bool]] = {(workflow.name, False)}
    while pending:
        step, chosen = pending.pop(0)
        if step.branches:
            # Any branch may run, so every one must be authorized up front.
            pending.extend(
                (dataclass_replace(step, call=branch, branches=(), subject=None), True)
                for _, branch in step.branches
            )
            continue
        if step.fallback is not None:
            # Both calls may run, so both must be authorized up front.
            pending.append(
                (
                    dataclass_replace(
                        step,
                        call=step.fallback,
                        fallback=None,
                        retries=0,
                        votes=0,
                        verify=None,
                        escalate=None,
                    ),
                    chosen,
                )
            )
        if isinstance(step.call, WorkflowCall):
            name = step.call.workflow_name
            if (name, chosen) not in visited_workflows and (
                name,
                False,
            ) not in visited_workflows:
                visited_workflows.add((name, chosen))
                pending.extend((item, chosen) for item in workflows[name].steps)
            continue
        if isinstance(step.call, FunctionCall):
            continue
        if isinstance(step.call, AgentCall):
            asked_agent = agents[step.call.agent_name]
            if asked_agent.work is not None:
                # Its work is a workflow, and that run authorizes its own
                # steps. A model it names answers only if the work fails, so
                # no binding is required before the work has been tried.
                continue
            if asked_agent.model not in providers:
                raise PermissionError(
                    f"Agent {asked_agent.name!r} has no authorized model binding"
                )
            for name in asked_agent.can:
                permitted = tools[name]
                if permitted.access == "execute" and session is None and not chosen:
                    raise PermissionError(
                        f"Agent tool {name!r} requires a verified approval record"
                    )
                if (
                    name not in host_tools
                    and permitted.source not in (mcp_commands or {})
                    and permitted.source != "local_mock"
                ):
                    raise PermissionError(
                        f"Agent tool {name!r} has no authorized host binding"
                    )
            continue
        if isinstance(step.call, ModelCall):
            # A thinking step's generated model uses the binding of the
            # declared model it names; it has none of its own.
            asked_model = models[step.call.model_name]
            bound_name = asked_model.provider or asked_model.name
            # A step that learns may run without its model: it answers what
            # it has learned, and for anything else its `otherwise` runs.
            if bound_name not in providers and not step.learns:
                raise PermissionError(
                    f"Model {bound_name!r} has no authorized host binding"
                )
            for voter in step.voters:
                voter_name = models[voter].provider or voter
                if voter_name not in providers:
                    raise PermissionError(
                        f"Model {voter_name!r} has no authorized host binding"
                    )
            if step.escalate is not None and step.escalate not in providers:
                raise PermissionError(
                    f"Model {step.escalate!r} has no authorized host binding"
                )
            continue
        tool = tools[step.call.tool_name]
        if tool.source.startswith("memory:") and tool.name not in host_tools:
            raise PermissionError(
                f"Memory {tool.source.removeprefix('memory:')!r} was not granted; "
                "run with --memory FOLDER to say where it is kept"
            )
        if tool.access == "execute" and session is None and not chosen:
            raise PermissionError(
                f"Workflow tool {tool.name!r} requires a verified approval record"
            )
    events = _events_out if _events_out is not None else []
    start_event = _event(
        "run_start",
        workflow=workflow.name,
        trace_version=5,
        program_hash=program_identity(program),
        inputs=environment.copy(),
        output_schema=schema_for_record(program, workflow.output_type),
    )
    if database_tables is not None:
        # The tables the granted file had when the run began, so that a replay
        # can put a recorded statement back to SQLite with no database present
        # (see kosika.database.sent_problem).
        start_event["database"] = {
            name: dict(columns) for name, columns in database_tables.items()
        }
    events.append(start_event)
    result: Any = {}
    queue = list(workflow.steps)
    recovered: dict[str, dict[str, str]] = {}
    # The ask each step was given, kept while its `otherwise` runs: the
    # journal names the step, not the call that answered for it.
    fallback_arguments: dict[tuple[str, ...], dict[str, Any]] = {}
    ahead: dict[str, _Ahead] = {}
    begun: set[int] = set()

    def run_check(
        call: WorkflowCall, arguments: dict[str, Any], scope_path: tuple[str, ...]
    ) -> Any:
        """Run a step's check workflow, as the check a model's answer must pass.

        A check written as a workflow can reach the program's tools, so an
        answer is held to what the engine says about it before it is ever
        kept as a lesson. It runs without the step's session: a check is not
        work of the program, it claims no step and may change nothing, so a
        tool that would change the world is refused there. What it judges is
        part of its place in the run, so the same step asked twice with two
        different answers keeps two checks.
        """

        judged = hashlib.sha256(
            json.dumps(
                arguments, sort_keys=True, default=str, ensure_ascii=False
            ).encode("utf-8")
        ).hexdigest()[:12]
        return run(
            program,
            call.workflow_name,
            None,
            inputs=arguments,
            model_bindings=providers,
            tool_bindings=host_tools,
            database_tables=database_tables,
            mcp_commands=mcp_commands,
            manifest=manifest,
            session=None,
            _scope=(*scope_path, "check", judged),
            _control=_control,
            intelligence=intelligence,
            function_cache=function_cache,
            skills=skills,
        )

    def model_answer(
        member: Step, member_arguments: dict[str, Any], scope_path: tuple[str, ...]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Ask a model step's model, with its checks, retries and escalation."""

        assert isinstance(member.call, ModelCall)
        asked_model = models[member.call.model_name]
        schema = schema_for_type(program, asked_model.output)
        if asked_model.evidence is not None:
            schema = answer_schema(
                asked_model.evidence, schema, list(schema.get("properties", {}))
            )
        judge = (
            _verifier(member, environment, program, functions, run_check, scope_path)
            if member.verify is not None
            else None
        )
        try:
            answer, note = _ask_with_votes(
                [
                    (providers[voter.provider or voter.name], voter)
                    for voter in (
                        [models[name] for name in member.voters] or [asked_model]
                    )
                ],
                member_arguments,
                schema,
                retries=member.retries,
                votes=member.votes,
                verify_answer=judge,
                mind=_control.mind,
                step=member.name,
            )
        except (RejectedAnswer, ThinkingAnswerError) as refused:
            if member.escalate is None:
                raise
            # `escalate`: every answer of the step's own model was rejected,
            # so the same question, with the same checks, goes to the model
            # bound to the named one.
            answer, reply = _ask_with_votes(
                [(providers[member.escalate], asked_model)],
                member_arguments,
                schema,
                retries=member.retries,
                votes=0,
                verify_answer=judge,
                mind=_control.mind,
                step=member.name,
            )
            note = {
                **reply,
                "escalated": {"to": member.escalate, "because": str(refused)[:500]},
            }
        # A set the model answered as an array is made the set its field's
        # type promises, so the step's own methods tell the truth.
        return conform(program, answer, asked_model.output), note

    def begin_together(first: Step) -> None:
        """Start the slow calls of one `parallel` block at the same time.

        Only the call itself is made early: asking a model, or using a tool
        that only looks. Everything that keeps a run honest (the events, the
        budget of steps, the session, `otherwise`) still happens in the
        written order, when the loop below reaches each step and takes the
        answer that is already there or on its way. The trace is therefore
        exactly what running the steps one after another would have written.
        """

        assert workflow is not None
        for member in [first, *(item for item in queue if item.group == first.group)]:
            call = member.call
            if session is not None and session.finished(
                (*_scope, workflow.name, member.name)
            ):
                continue
            try:
                member_arguments = {
                    name: _evaluate_expression(
                        expression, environment, program, functions, [], depth=-1
                    )
                    for name, expression in call.arguments
                }
            except (RuntimeError, ValueError):
                # Its arguments fail: let the step say so when its turn comes.
                continue
            if isinstance(call, ModelCall):
                if member.learns:
                    # What it has learned may answer it, with no model.
                    continue
                asked = [
                    providers.get(models[name].provider or name)
                    for name in (member.voters or (call.model_name,))
                ]
                if any(_in_order(provider) for provider in asked):
                    continue
                ahead[member.name] = _Ahead(
                    partial(model_answer, member, member_arguments, _scope)
                )
            elif isinstance(call, ToolCall):
                declared = tools[call.tool_name]
                executor = host_tools.get(declared.name)
                if (
                    executor is None
                    or declared.access != "observe"
                    or declared.source.startswith(("memory:", "board:", "world:"))
                    or _in_order(executor)
                ):
                    continue
                ahead[member.name] = _Ahead(
                    partial(executor, declared, member_arguments)
                )

    while queue:
        step = queue.pop(0)
        events_before = len(events)
        try:
            _control.scope = (*_scope, workflow.name, step.name)
            _control.consume("steps")
            if step.group and step.group not in begun:
                begun.add(step.group)
                begin_together(step)
            if step.branches and step.subject is not None:
                # A `match` step: the subject's value picks the one call made.
                chosen_by = _evaluate_expression(
                    step.subject, environment, program, functions, [], depth=-1
                )
                step = dataclass_replace(
                    step,
                    call=next(
                        branch
                        for pattern, branch in step.branches
                        if pattern is None
                        or (
                            isinstance(pattern, bool) == isinstance(chosen_by, bool)
                            and pattern == chosen_by
                        )
                    ),
                    branches=(),
                    subject=None,
                )
            expression_events: list[dict[str, Any]] = []
            scope = (*_scope, workflow.name, step.name)
            arguments = {
                name: _evaluate_expression(
                    expression,
                    environment,
                    program,
                    functions,
                    expression_events,
                    # Arguments run before entering the step's function frame.
                    depth=-1,
                )
                for name, expression in step.call.arguments
            }
            # The journal names what the step itself was asked, not what its
            # `otherwise` was. A record kept under the fallback's arguments
            # cannot be replayed, so a resumed run asked the model again --
            # and a step after it was then approved for arguments the person
            # never saw.
            asked = fallback_arguments.pop(scope, arguments)
            action = None
            claimed: Claimed | None = None
            if isinstance(step.call, WorkflowCall):
                step_output = workflows[step.call.workflow_name].output_type
            elif isinstance(step.call, FunctionCall):
                function, captures = _resolve_function(
                    step.call.function_name, environment, functions
                )
                if set(arguments) & set(captures):
                    raise RuntimeError("Cannot override lexical captures")
                arguments = {**arguments, **captures}
                step_output = function.output_type
            elif isinstance(step.call, ModelCall):
                step_output = models[step.call.model_name].output
            elif isinstance(step.call, AgentCall):
                # Its own name: `asked` below is what the step itself was
                # asked, kept for the journal.
                asked_decl = agents[step.call.agent_name]
                step_output = (
                    workflows[asked_decl.work].output_type
                    if asked_decl.work is not None
                    else models[asked_decl.model or ""].output
                )
            else:
                step_output = tools[step.call.tool_name].output
            if session is not None and not isinstance(step.call, WorkflowCall):
                cached = session.cached(
                    scope, arguments, events[0], schema_for_type(program, step_output)
                )
                if cached is not None:
                    result = cached[-1]["result"]
                    environment[step.binding_name] = result
                    events.extend(cached)
                    continue
            if isinstance(step.call, ToolCall):
                _control.consume("tool_calls")
            _control.checkpoint()
            if session is not None and not isinstance(step.call, WorkflowCall):
                mutation = (
                    tools[step.call.tool_name].name
                    if isinstance(step.call, ToolCall)
                    and tools[step.call.tool_name].access == "execute"
                    else None
                )
                # Check arguments before claiming approval or recording a started step.
                if isinstance(step.call, ToolCall):
                    validate(
                        arguments,
                        schema_for_tool_input(
                            program, tools[step.call.tool_name].input
                        ),
                    )
                claimed = session.start(scope, mutation, arguments)
                action = claimed.action if claimed is not None else None
            step_offset = len(events)
            events.append(
                _event(
                    "step_start",
                    step=step.name,
                    **(
                        {"recovered_from": recovered[step.name]}
                        if step.name in recovered
                        else {}
                    ),
                )
            )
            if isinstance(step.call, FunctionCall):
                result, function_trace = _execute_function(
                    program,
                    function,
                    arguments,
                    functions,
                    argument_events=expression_events,
                    depth=0,
                )
                events.extend(function_trace)
            elif isinstance(step.call, WorkflowCall):
                child = workflows[step.call.workflow_name]
                events.append(
                    _event(
                        "workflow_call",
                        workflow=child.name,
                        arguments=arguments,
                        expression_events=expression_events,
                    )
                )
                child_events: list[dict[str, Any]] = (
                    events.child() if isinstance(events, LiveEvents) else []
                )
                try:
                    result = run(
                        program,
                        child.name,
                        None,
                        inputs=arguments,
                        model_bindings=providers,
                        tool_bindings=host_tools,
                        database_tables=database_tables,
                        mcp_commands=mcp_commands,
                        manifest=manifest,
                        _events_out=child_events,
                        session=session,
                        _scope=scope,
                        _control=_control,
                        intelligence=intelligence,
                        function_cache=function_cache,
                        skills=skills,
                    )
                except (Exception, KeyboardInterrupt):
                    if intelligence is not None:
                        intelligence.record_events(child_events)
                    events.append(
                        _event(
                            "workflow_failed", workflow=child.name, events=child_events
                        )
                    )
                    raise
                if intelligence is not None:
                    intelligence.record_events(child_events)
                events.append(
                    _event(
                        "workflow_return",
                        workflow=child.name,
                        result=result,
                        events=child_events,
                    )
                )
            elif (
                isinstance(step.call, AgentCall)
                and agents[step.call.agent_name].work is not None
            ):
                asked_agent = agents[step.call.agent_name]
                assert asked_agent.work is not None
                work = workflows[asked_agent.work]
                parameter = work.parameters[0]
                input_schema = schema_for_record(program, parameter.type_name)
                output_schema = schema_for_type(program, work.output_type)
                validate(arguments, input_schema)
                events.append(
                    _event(
                        "agent_call",
                        agent=asked_agent.name,
                        workflow=work.name,
                        arguments=arguments,
                        expression_events=expression_events,
                        input_schema=input_schema,
                        output_schema=output_schema,
                    )
                )
                escalated: dict[str, Any] | None = None
                try:
                    result = run(
                        program,
                        work.name,
                        None,
                        inputs={parameter.name: dict(arguments)},
                        model_bindings=providers,
                        tool_bindings=host_tools,
                        database_tables=database_tables,
                        mcp_commands=mcp_commands,
                        manifest=manifest,
                        _events_out=[],
                        session=session,
                        _scope=scope,
                        _control=_control,
                        intelligence=intelligence,
                        function_cache=function_cache,
                        skills=skills,
                    )
                except (RuntimeError, ValueError) as exc:
                    # Only a failure of the work itself escalates. A spent
                    # budget, a deadline, a cancellation or a missing
                    # approval is a limit of the run, not of the work.
                    model = models[asked_agent.model] if asked_agent.model else None
                    bound = (model.provider or model.name) if model else ""
                    if model is None or bound not in providers:
                        raise
                    # The rule a step's `otherwise` uses, not a copy of it.
                    if not _otherwise_takes(exc):
                        raise
                    reason = str(exc)
                    result, _reply = _ask_with_votes(
                        [(providers[bound], model)],
                        arguments,
                        output_schema,
                        retries=0,
                        votes=0,
                        # The model is told what went wrong, not just asked
                        # the same question again.
                        note=(
                            f"The program's own work failed: {reason}. "
                            "Answer the question the work was asked."
                        ),
                        step=step.name,
                    )
                    escalated = {"model": model.name, "reason": reason}
                events.append(
                    _event(
                        "agent_return",
                        agent=asked_agent.name,
                        workflow=work.name,
                        result=result,
                        **({"escalated": escalated} if escalated else {}),
                    )
                )
            elif isinstance(step.call, AgentCall):
                def _ask_once(round_arguments: dict[str, Any]) -> Any:
                    # One round. It is given the first round's arguments,
                    # or what `then` made of the answer before it.
                    arguments = round_arguments
                    asked_agent = agents[step.call.agent_name]
                    assert asked_agent.model is not None
                    model = models[asked_agent.model]
                    input_schema = schema_for_record(program, model.input)
                    output_schema = schema_for_type(program, model.output)
                    validate(arguments, input_schema)
                    # Skills are chosen before the agent begins, from the words
                    # it was given. They are advice: they add no tool.
                    picked = None
                    if skills is not None and len(skills) > 0:
                        asked_for = " ".join(
                            value for value in arguments.values() if isinstance(value, str)
                        )
                        skills_scope = (*scope, "$skills")
                        # A step that begins again, after a person answered,
                        # keeps the skills it had the first time.
                        picked = (
                            selection_of(skills, session.remembered(skills_scope))
                            if session is not None
                            else None
                        )
                        if picked is None and asked_for.strip():
                            picked = pick_skills(skills, asked_for)
                            # The agent's own model also chooses. Words find a
                            # skill only when the request uses them; the model
                            # finds it when the request means it. If the model
                            # cannot be asked, the words alone decide.
                            system_words, question = choose_question(skills, asked_for)
                            try:
                                choice = providers[model.name].complete(
                                    ModelRequest(
                                        messages=(
                                            ChatMessage(
                                                role="system", content=system_words
                                            ),
                                            ChatMessage(role="user", content=question),
                                        ),
                                        model=model.deployment,
                                        temperature=0,
                                        max_output_tokens=60,
                                        json_object=True,
                                    )
                                )
                                picked = with_chosen(
                                    skills, picked, read_choice(skills, choice.content)
                                )
                            except ModelProviderError:
                                pass
                            if session is not None:
                                session.remember(
                                    skills_scope,
                                    [
                                        {"id": skill_id, "why": why}
                                        for skill_id, why in picked.reasons
                                    ],
                                )
                    chosen_skills = (
                        {
                            "skills": [
                                {"id": skill_id, "why": why}
                                for skill_id, why in picked.reasons
                            ]
                        }
                        if picked is not None and picked.selected
                        else {}
                    )
                    call_event = _event(
                        "agent_call",
                        agent=asked_agent.name,
                        model=model.name,
                        arguments=arguments,
                        **chosen_skills,
                        expression_events=expression_events,
                        input_schema=input_schema,
                        output_schema=output_schema,
                        max_steps=asked_agent.max_steps,
                        changes=sorted(
                            name
                            for name in asked_agent.can
                            if tools[name].access == "execute"
                        ),
                        tools={
                            name: {
                                "input_schema": schema_for_tool_input(
                                    program, tools[name].input
                                ),
                                "output_schema": schema_for_type(
                                    program, tools[name].output
                                ),
                            }
                            for name in asked_agent.can
                        },
                    )
                    events.append(call_event)

                    agent_changed: list[str] = []
                    plans = asked_agent.plans_first(program.tools)
                    # A planning agent's changes: what was approved, in order,
                    # how far it has got, and what each one gave back.
                    plan_scope = (*scope, PLAN_TOOL)
                    planned: list[tuple[str, dict[str, Any]]] = []
                    plan_results: list[dict[str, Any]] = []
                    plan_action: list[str | None] = []

                    def file_before(path: str) -> str | None:
                        """A file as it is before the plan, read with the
                        agent's own reading tool, or None when it is not there
                        or the agent has no such tool. What is read is kept, so
                        a step that begins again after a person answered checks
                        its plan against the same text, not against the file
                        the plan has since written."""

                        key = (*scope, PLAN_TOOL + ":before", path)
                        if session is not None:
                            kept = session.remembered(key)
                            if isinstance(kept, dict):
                                found = kept.get("text")
                                return found if isinstance(found, str) else None
                        text: str | None = None
                        for name in asked_agent.can:
                            reader = tools[name]
                            if (
                                reader.source == "system:files"
                                and reader.operation == "read"
                                and name in host_tools
                            ):
                                try:
                                    got = host_tools[name](reader, {"path": path})
                                except Exception:  # noqa: BLE001 - a file that cannot be read is no file
                                    got = None
                                if isinstance(got, dict) and isinstance(
                                    got.get("text"), str
                                ):
                                    text = got["text"]
                                break
                        if session is not None:
                            session.remember(key, {"text": text})
                        return text

                    def review_agent_plan(
                        actions: list[tuple[ToolDecl, dict[str, Any]]],
                    ) -> list[str]:
                        request = " ".join(
                            value for value in arguments.values() if isinstance(value, str)
                        )
                        problems = plan_problems(
                            picked,
                            request,
                            [(declaration.name, values) for declaration, values in actions],
                            file_before,
                        )
                        if asked_agent.check is None:
                            return problems
                        # The program's own check, written in Kosika: it is
                        # given every file the plan would write, with the file
                        # as it is now, and says what is wrong.
                        files = []
                        for _declaration, values in actions:
                            path, text = values.get("path"), values.get("text")
                            if isinstance(path, str) and isinstance(text, str):
                                was = file_before(path)
                                files.append(
                                    {
                                        "path": path,
                                        "text": text,
                                        "before": was or "",
                                        "exists": was is not None,
                                    }
                                )
                        checker_function = functions[asked_agent.check]
                        first, second = checker_function.parameters
                        said_wrong, _trace = _execute_function(
                            program,
                            checker_function,
                            {first.name: request, second.name: files},
                            functions,
                            argument_events=[],
                            depth=0,
                        )
                        own = [
                            line
                            for line in said_wrong or []
                            if isinstance(line, str) and line.strip()
                        ]
                        return problems + [line for line in own if line not in problems]

                    def approve_agent_plan(
                        actions: list[tuple[ToolDecl, dict[str, Any]]],
                    ) -> None:
                        if session is None:
                            raise PermissionError(
                                f"Agent {asked_agent.name!r} plans changes, which "
                                "requires a verified approval record"
                            )
                        wanted: dict[str, Any] = {
                            "agent": asked_agent.name,
                            "actions": [
                                {"tool": declaration.name, "arguments": values}
                                for declaration, values in actions
                            ],
                        }
                        # A plan that was sent back and still has something
                        # wrong is shown all the same, with what is wrong.
                        still_wrong = review_agent_plan(actions)
                        if still_wrong:
                            wanted["warnings"] = still_wrong
                        if isinstance(events, LiveEvents):
                            try:
                                events.watcher(
                                    {
                                        "event": "agent_plan",
                                        "agent": asked_agent.name,
                                        "actions": len(actions),
                                    },
                                    events.depth,
                                )
                            except Exception:  # noqa: BLE001 - told only
                                pass
                        # What the model said is kept first, so the step can
                        # begin again with the same plan once a person answers.
                        session.remember((*scope, PLAN_TOOL + ":said"), said.said)
                        try:
                            claimed_plan = session.start(plan_scope, PLAN_TOOL, wanted)
                            plan_action.append(
                                claimed_plan.action if claimed_plan is not None else None
                            )
                        except ApprovalPending:
                            session.recover(scope)
                            raise
                        planned.extend(
                            (declaration.name, values) for declaration, values in actions
                        )

                    def execute_agent_tool(
                        declaration: ToolDecl, values: dict[str, Any]
                    ) -> Any:
                        # A watcher sees each tool the agent picks as it picks
                        # it. This is told, not recorded: the trace keeps the
                        # whole exchange in the agent's return, as before.
                        if isinstance(events, LiveEvents):
                            try:
                                events.watcher(
                                    {
                                        "event": "agent_tool",
                                        "agent": asked_agent.name,
                                        "tool": declaration.name,
                                        "source": declaration.source,
                                        "operation": declaration.operation,
                                        "access": declaration.access,
                                    },
                                    events.depth,
                                )
                            except Exception:  # noqa: BLE001 - told only
                                pass
                        _control.consume("tool_calls")
                        if declaration.access == "execute":
                            # An ask that reaches an approval-gated tool is gated the
                            # same way a direct call is: claim the action against the
                            # verified approval record, or pause for a human. This is
                            # deliberately not a widening of access, and deliberately
                            # no host-binding exemption - a direct execute tool has
                            # none either, and ask must not become the weaker path.
                            if session is None:
                                raise PermissionError(
                                    f"Workflow ask tool {declaration.name!r} requires a "
                                    "verified approval record"
                                )
                            if plans:
                                # Only what is in the approved plan happens, and
                                # in the order it was shown.
                                at = len(plan_results)
                                if at >= len(planned) or planned[at] != (
                                    declaration.name,
                                    values,
                                ):
                                    raise PermissionError(
                                        f"Agent {asked_agent.name!r} asked for a "
                                        "change that is not the next one in its "
                                        "approved plan"
                                    )
                                outcome = _agent_tool_outcome(declaration, values)
                                validate(
                                    outcome,
                                    schema_for_type(program, declaration.output),
                                )
                                plan_results.append(
                                    {"tool": declaration.name, "result": outcome}
                                )
                                if len(plan_results) == len(planned):
                                    session.complete(
                                        plan_scope,
                                        [
                                            _event(
                                                "tool_return",
                                                agent=asked_agent.name,
                                                tool=PLAN_TOOL,
                                                transport="host",
                                                result={"results": plan_results},
                                            )
                                        ],
                                        plan_action[0],
                                    )
                                return outcome
                            inner = (*scope, f"ask:{declaration.name}")
                            if agent_changed:
                                # One approved change can be paused for and
                                # resumed safely. A second in the same step could
                                # not be: resuming asks the model again, and the
                                # first change must not happen twice.
                                raise PermissionError(
                                    f"Agent {asked_agent.name!r} already made one "
                                    "approved change in this step; a second change "
                                    "needs a step of its own"
                                )
                            try:
                                made = session.start(inner, declaration.name, values)
                            except ApprovalPending:
                                # Nothing has changed yet, so this step can be
                                # begun again once a person has answered.
                                session.recover(scope)
                                raise
                            agent_changed.append(declaration.name)
                            outcome = _agent_tool_outcome(declaration, values)
                            validate(outcome, schema_for_type(program, declaration.output))
                            session.complete(
                                inner,
                                [
                                    _event(
                                        "tool_return",
                                        agent=asked_agent.name,
                                        tool=declaration.name,
                                        transport="host",
                                        result=outcome,
                                    )
                                ],
                                made.action if made is not None else None,
                                values,
                            )
                            return outcome
                        return _agent_tool_outcome(declaration, values)

                    def _agent_tool_outcome(
                        declaration: ToolDecl, values: dict[str, Any]
                    ) -> Any:
                        if declaration.name in host_tools:
                            outcome = host_tools[declaration.name](declaration, values)
                        else:
                            outcome, _ = _call_declared_tool(
                                declaration,
                                values,
                                schema_for_tool_input(program, declaration.input),
                                schema_for_type(program, declaration.output),
                                mcp_commands,
                                manifest,
                            )
                        # A tool's answer reaches the agent here, so a set in it is
                        # made a set before the agent reads it.
                        return conform(program, outcome, declaration.output)

                    # A host that knows more about a tool than its declaration
                    # says, as with an MCP server's own description, may say so.
                    described: dict[str, str] = {}
                    for granted in asked_agent.can:
                        describe = getattr(host_tools.get(granted), "describe", None)
                        if callable(describe):
                            try:
                                described[granted] = str(describe())
                            except Exception:  # noqa: BLE001 - the general words do
                                pass
                    said = SaidBefore(
                        providers[model.name],
                        (
                            session.remembered((*scope, PLAN_TOOL + ":said"))
                            if session is not None and plans
                            else None
                        )
                        or [],
                    )
                    result, agent_response = call_agent(
                        program,
                        asked_agent,
                        said if plans else providers[model.name],
                        execute_agent_tool,
                        arguments,
                        output_schema,
                        described,
                        approve_agent_plan if plans else None,
                        skills_text(picked) if picked is not None else "",
                        review_agent_plan if plans else None,
                    )
                    # An agent's answer enters here, so a set in it is made a set.
                    result = conform(program, result, step_output)
                    if takes_did(output_schema):
                        # What the agent changed is written by the runtime, from
                        # what ran, never by the model: a model will say it wrote
                        # a file it did not.
                        result = {
                            **result,
                            DID_FIELD: did_from(
                                agent_response["messages"], call_event["changes"]
                            ),
                        }
                    return_event = _event(
                        "agent_return",
                        agent=asked_agent.name,
                        result=result,
                        **agent_response,
                    )
                    validate_agent_transcript(call_event, return_event)
                    events.append(return_event)
                    return result
                result = _ask_once(arguments)
                if step.call.until_done and isinstance(result, dict):
                    rounds = 1
                    while (
                        rounds < (step.call.max_rounds or 1)
                        and result.get("done") is not True
                    ):
                        again = _evaluate_expression(
                            step.call.next_arguments,
                            {**environment, "round": result},
                            program,
                            functions,
                            expression_events,
                            depth=-1,
                        )
                        # `then` fills the one field the agent takes.
                        field = next(iter(arguments))
                        result = _ask_once({field: again})
                        rounds += 1
            elif isinstance(step.call, ModelCall):
                model = models[step.call.model_name]
                input_schema = schema_for_record(program, model.input)
                output_schema = schema_for_type(program, model.output)
                validate(arguments, input_schema)
                # A step `with evidence` asks the model for the record plus
                # its quotes. The quotes are checked and kept in the trace;
                # the step's value is the record alone.
                call_evidence: dict[str, Any] = (
                    {} if model.evidence is None else {"evidence": model.evidence}
                )
                events.append(
                    _event(
                        "model_call",
                        model=model.name,
                        arguments=arguments,
                        expression_events=expression_events,
                        input_schema=input_schema,
                        output_schema=output_schema,
                        **call_evidence,
                    )
                )
                early = ahead.pop(step.name, None)
                book = (
                    getattr(_control, "lessons", None)
                    if step.learns and not step.votes and _control.mind is None
                    else None
                )
                known = None
                if step.learns:
                    question = (
                        str(
                            _evaluate_expression(
                                step.learn_by,
                                environment,
                                program,
                                functions,
                                [],
                                depth=-1,
                            )
                        )
                        if step.learn_by is not None
                        else _question_of(arguments)
                    )
                    request = json.dumps(
                        {"question": question, "arguments": arguments},
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                    )
                    context = _context_of(arguments, question)
                    lesson = _lesson_name(workflow.name, step.name, model)
                    if book is not None:
                        book.adopt(
                            _earlier_lesson_name(workflow.name, step.name, model),
                            lesson,
                        )
                        known = book.recall_exact(lesson, request)
                        if known is None and step.learn_near:
                            # `learn near`: only what was kept for these
                            # inputs, and only a question carrying the same
                            # figures and the same capitals.
                            known = book.recall(
                                lesson,
                                question,
                                voting=False,
                                context=context,
                                same_figures=True,
                            )
                    if known is not None:
                        try:
                            validate(known["answer"], output_schema)
                            # A kept answer was written before sets were made
                            # on entry, so it is made one here too.
                            known["answer"] = conform(
                                program, known["answer"], step_output
                            )
                        except ValueError:
                            known = None
                if known is not None and step.verify is not None:
                    # A kept answer is only as good as the check the program
                    # would put a fresh one through: it is checked here, and a
                    # refusal sends the question to the model.
                    complaint, _ = _verifier(
                        step, environment, program, functions, run_check, scope
                    )(known["answer"])
                    if complaint.strip():
                        known = None
                if known is not None:
                    result = known["answer"]
                    # Recorded as the model's answer would be, so the run
                    # replays the same; `learned` says where it came from.
                    response = {
                        "content": json.dumps(result, ensure_ascii=False),
                        "finish_reason": "stop",
                        "learned": {
                            key: known[key] for key in ("how", "likeness", "lessons")
                        },
                    }
                else:
                    if step.learns and (model.provider or model.name) not in providers:
                        raise ModelProviderError(
                            f"Model {model.name!r} is not connected, and nothing "
                            "like this has been learned yet"
                        )
                    result, response = (
                        early.result()
                        if early is not None
                        else model_answer(step, arguments, scope)
                    )
                    if book is not None:
                        book.keep(
                            lesson, question, result, request=request, context=context
                        )
                events.append(
                    _event("model_return", model=model.name, result=result, **response)
                )
            else:
                tool = tools[step.call.tool_name]
                if tool.access == "execute" and session is None:
                    # The last line of defence: whatever path led here, a
                    # tool that changes the world never runs unapproved.
                    raise PermissionError(
                        f"Workflow tool {tool.name!r} requires a verified "
                        "approval record"
                    )
                agent = agents[step.call.agent_name]
                input_schema = schema_for_tool_input(program, tool.input)
                output_schema = schema_for_type(program, tool.output)
                validate(arguments, input_schema)
                events.append(
                    _event(
                        "tool_call",
                        agent=agent.name,
                        tool=tool.name,
                        source=tool.source,
                        operation=tool.operation,
                        access=tool.access,
                        arguments=arguments,
                        expression_events=expression_events,
                        input_schema=input_schema,
                        output_schema=output_schema,
                        # The approval this call was made under, when it
                        # needed one: who said yes, and the hash over the
                        # plan, this step, this tool and these arguments. A
                        # replay recomputes it, so an edited statement is not
                        # one the approval covers.
                        **(
                            {
                                "approval": {
                                    "plan_hash": claimed.plan_hash,
                                    "action_hash": claimed.action,
                                    "approved_by": claimed.approved_by,
                                    # The whole step path the hash is over,
                                    # so a nested trace replayed on its own
                                    # can still be checked.
                                    "step": list(scope),
                                }
                            }
                            if claimed is not None
                            else {}
                        ),
                    )
                )
                early = ahead.pop(step.name, None)
                if early is not None:
                    outcome, transport = early.result(), "host"
                elif tool.name in host_tools:
                    outcome, transport = host_tools[tool.name](tool, arguments), "host"
                else:
                    outcome, transport = _call_declared_tool(
                        tool,
                        arguments,
                        input_schema,
                        output_schema,
                        mcp_commands,
                        manifest,
                    )
                validate(outcome, output_schema)
                # A set in a tool's answer is only checked as an array, so it
                # is made the set its type promises as it enters.
                outcome = conform(program, outcome, step_output)
                result = cast(dict[str, Any], outcome)
                events.append(
                    _event(
                        "tool_return",
                        tool=tool.name,
                        transport=transport,
                        result=result,
                    )
                )
            _control.scope = (*_scope, workflow.name, step.name)
            environment[step.binding_name] = result
            events.append(
                _event(
                    "step_complete",
                    step=step.name,
                    binding=step.binding_name,
                    result=result,
                )
            )
            if session is not None and not isinstance(step.call, WorkflowCall):
                # Everything this step wrote, and the reason its model could
                # not answer: a resumed run says why it fell back, too.
                written = events[step_offset:]
                before = events[step_offset - 1] if step_offset else {}
                if before.get("event") == "step_fell_back":
                    written = [before, *written]
                session.complete(scope, written, action, asked)
            _control.checkpoint()
        except (RuntimeError, ValueError) as exc:
            # `otherwise`: a recoverable failure hands the step to its
            # fallback call. Stops that are not failures of the work itself
            # (budgets, deadlines, cancellation, missing approval) never do.
            if step.fallback is None or not _otherwise_takes(exc):
                raise
            fallback_step = dataclass_replace(
                step,
                call=step.fallback,
                fallback=None,
                retries=0,
                votes=0,
                verify=None,
                escalate=None,
                learns=False,
                learn_by=None,
                learn_near=False,
            )
            if isinstance(exc, ExecutionError):
                # On resume, a step its fallback completed earlier is stored
                # under the fallback's arguments, so look it up that way.
                # A provider failure is the model's, not the program's, so the
                # step may still answer with its `otherwise`; what the
                # provider said is kept below.
                del events[events_before:]
                # The step's own events go so that a resume replays it, but
                # what the provider said is the only explanation there is:
                # kept, or a refusal looks exactly like a model that answered
                # nothing, and the run reports work it never did.
                events.append(
                    _event(
                        "step_fell_back",
                        step=step.name,
                        code=exc.code,
                        error=type(exc).__name__,
                        message=str(exc)[:500],
                    )
                )
                # The step is not done, it is recoverable: without this the
                # journal holds it as started and its own fallback is refused
                # as an uncertain outcome.
                if session is not None:
                    session.recover((*_scope, workflow.name, step.name))
                fallback_arguments[scope] = asked
                queue.insert(0, fallback_step)
                continue
            del events[events_before:]
            if session is not None:
                session.recover((*_scope, workflow.name, step.name))
            fallback_arguments[scope] = asked
            recovered[step.name] = {
                "error": type(exc).__name__,
                "message": str(exc)[:500],
            }
            queue.insert(0, fallback_step)
    _control.checkpoint()
    validate(result, schema_for_record(program, workflow.output_type))
    events.append(_event("run_complete", workflow=workflow.name, result=result))

    if intelligence is not None:
        intelligence.record_events(events)

    if trace_path is None:
        return cast(dict[str, Any], result)
    path = Path(trace_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(item, sort_keys=True, allow_nan=False) for item in events)
        + "\n",
        encoding="utf-8",
    )
    return cast(dict[str, Any], result)


def replay(trace_path: str | Path) -> dict:
    return replay_trace(trace_path)
