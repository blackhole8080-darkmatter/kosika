"""Bounded local module loading. Importing declarations grants no host bindings."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import Any
from pathlib import Path

from .ambient import lower_ambient
from .ambient import supplied_names as ambient_names
from .ast import (
    AgentCall,
    FunctionCall,
    FunctionCallExpr,
    FunctionDecl,
    FunctionRefExpr,
    ModelCall,
    Program,
    ThinkCall,
    ToolCall,
    WorkflowCall,
    WorkflowDecl,
    expression_function_calls,
    static_function_references,
)
from .board import BoardError, lower_board
from .borrowing import lower_borrows
from .board import supplied_names as board_names
from .builtin_methods import did_you_mean
from .checker import CheckError, check
from .direct import lower_direct
from .direct import supplied_names as direct_names
from .function_types import base_type, referenced_types
from .memory import MemoryError_, lower_memory, recalled_record, supplied_names
from .parser import ParseError, parse
from .lexical import UNTOLD
from .sugar import VALUE_CALL, lower_sugar
from .thinking import BUILT_IN_RECORDS, ThinkingError, lower_thinking

#: The standard library: Kosika modules shipped with the engine, imported
#: as `import "std/NAME.kos"` from any program. They are read only.
STD_ROOT = Path(__file__).resolve().parent / "std"
STD_PREFIX = "std/"

CATEGORIES = (
    "records",
    "choices",
    "enums",
    "shapes",
    "stores",
    "tools",
    "agents",
    "swarms",
    "models",
    "functions",
    "workflows",
)


@dataclass
class ModuleLoadContext:
    """Source ownership collected by the authoritative module loader.

    Diagnostics pass one context into :func:`load_program` and use it only when
    loading fails. Runtime callers do not pay for a second module traversal.
    """

    boundary: Path | None = None
    sources: dict[Path, str] = field(default_factory=dict)
    declarations: dict[str, set[Path]] = field(default_factory=dict)
    steps: dict[str, set[Path]] = field(default_factory=dict)
    error_path: Path | None = None

    def owner_path(self, name: str, kind: str | None) -> Path | None:
        candidates = (
            self.steps.get(name, set())
            if kind == "step"
            else self.declarations.get(name, set())
        )
        return next(iter(candidates)) if len(candidates) == 1 else None


_FOREIGN_NAMES = (
    ("len", " Kosika has no len. Use `xs.length()`."),
    ("str", " Kosika has no str. Use `x.to_text()` or f\"{x}\"."),
    ("abs", " Kosika has no abs function. Use `x.abs()`."),
    ("round", " Kosika has no round function. Use `x.round()`."),
    ("sum", " Kosika has no sum. Add up in a loop: `var s = 0`, then `for v in xs { s = s + v }`."),
)


def _references(program: Program) -> set[str]:
    names: set[str] = set()
    for record in program.records:
        names.update(base_type(field.type_name) for field in record.fields)
        names.update(borrow.owner for borrow in record.borrows)
    for tool in program.tools:
        names.add(tool.output)
        if tool.input:
            names.add(tool.input)
    for model in program.models:
        names.update((model.input, model.output))
    for agent in program.agents:
        names.update(agent.can)
        if agent.model:
            names.add(agent.model)
    for swarm in program.swarms:
        names.update(swarm.agents)
        names.add(swarm.workflow)
    for function in program.functions:
        names.update(referenced_types(function.output_type))
        names.update(
            type_name
            for parameter in function.parameters
            for type_name in referenced_types(parameter.type_name)
        )
        names.update(
            call.function_name for call in static_function_references(function)
        )
        for binding in function.bindings:
            # An inferred binding has no annotation in the source, so it
            # contributes no type reference here.
            if binding.type_name:
                names.update(referenced_types(binding.type_name))
    for choice in program.choices:
        for alternative in choice.alternatives:
            names.update(
                type_name
                for field in alternative.fields
                for type_name in referenced_types(field.type_name)
            )
    for workflow in program.workflows:
        names.add(workflow.output_type)
        names.update(field.type_name for field in workflow.parameters)
        bound = {p.name for p in workflow.parameters}
        for step in workflow.steps:
            if step.binding_type:
                names.update(referenced_types(step.binding_type))
            for call in (
                step.call,
                step.fallback,
                step.verify,
                *(branch for _, branch in step.branches),
            ):
                if call is None:
                    continue
                if isinstance(call, ThinkCall):
                    # Not yet lowered: its expressions are its subject and extra.
                    call_arguments: tuple = tuple(
                        ("", item)
                        for item in (call.subject, call.extra)
                        if item is not None
                    )
                else:
                    call_arguments = call.arguments
                for _, argument in call_arguments:
                    names.update(
                        nested.function_name
                        for nested in expression_function_calls(argument)
                        if isinstance(nested, FunctionRefExpr)
                        or (
                            isinstance(nested, FunctionCallExpr)
                            and nested.function_name not in bound
                        )
                    )
                if isinstance(call, WorkflowCall):
                    names.add(call.workflow_name)
                elif isinstance(call, FunctionCall):
                    if call.function_name not in bound:
                        names.add(call.function_name)
                elif isinstance(call, ModelCall):
                    names.add(call.model_name)
                elif isinstance(call, ThinkCall):
                    if call.model is not None:
                        names.add(call.model)
                    if call.record is not None:
                        names.add(call.record)
                elif isinstance(call, (AgentCall, ToolCall)):
                    names.add(call.agent_name)
                    if isinstance(call, ToolCall):
                        names.add(call.tool_name)
                bound.add(step.binding_name)
    return names - {"Text", "Number", "Bool", "Null"}


def _module_scoped_names(
    order: list[tuple[Path, Program, str, list[Path]]],
    owners: dict[str, list[Path]],
    entry: Path,
    mark_error: Any,
) -> dict[Path, dict[str, str]]:
    """Functions and workflows belong to the file that declares them
    (proposal 2).

    In each file a name means the file's own declaration, or else the one a
    direct import exports. So two files may each have a private `clip`, and
    a program may declare its own `solve` though it imports `std/math.kos`,
    which exports one. Where one name is declared in several files, every
    copy outside the program's own file is kept under `MODULE.NAME`, as
    `std/math.solve`, which no name written in Kosika can be, and each
    file's uses are pointed at the copy they mean. Records, models, tools
    and the other declarations stay shared by the whole program."""

    modules = {resolved: (module, key, imports) for resolved, module, key, imports in order}
    renames: dict[Path, dict[str, str]] = {}
    for name, places in owners.items():
        if len(places) < 2:
            continue
        kinds = {_kind_of(modules[place][0], name) for place in places}
        if not kinds <= {"function", "workflow"}:
            mark_error(places[-1])
            shown = " and ".join(
                modules[place][1].removesuffix(".kos") for place in places
            )
            raise CheckError(
                f"Conflicting module declaration {name!r} in {shown}; rename "
                f"one: a {'/'.join(sorted(kinds))} name is shared by the whole "
                "program, since records, models, tools and the like are what a "
                "run is given and reports by name"
            )
        final = {
            place: name if place == entry else f"{modules[place][1].removesuffix('.kos')}.{name}"
            for place in places
        }
        for resolved, (module, key, imports) in modules.items():
            if resolved in final:
                meant = final[resolved]
            else:
                exporters = [
                    found
                    for found in imports
                    if found in final and name in modules[found][0].exports
                ]
                if not exporters:
                    continue
                if len(exporters) > 1:
                    mark_error(resolved)
                    shown = " and ".join(
                        modules[found][1].removesuffix(".kos") for found in exporters
                    )
                    raise CheckError(
                        f"Conflicting module declaration {name!r} in {shown}; "
                        f"{key.removesuffix('.kos')} imports it from both, so "
                        "declare its own or import only one"
                    )
                meant = final[exporters[0]]
            if meant != name:
                renames.setdefault(resolved, {})[name] = meant
    return renames


def _kind_of(module: Program, name: str) -> str:
    for category in CATEGORIES:
        if any(item.name == name for item in getattr(module, category)):
            return category.removesuffix("s")
    return "name"


#: Where a function or workflow is named, by the field that names it.
_NAMING_FIELDS = frozenset({"function_name", "workflow_name"})


def _renamed(value: Any, names: Mapping[str, str]) -> Any:
    """`value` with the functions and workflows in `names` called by their
    new names: their declarations, calls, references and test runs."""

    if isinstance(value, (FunctionDecl, WorkflowDecl)) and value.name in names:
        value = replace(value, name=names[value.name])
    if isinstance(value, tuple):
        return tuple(_renamed(item, names) for item in value)
    if isinstance(value, list):
        return [_renamed(item, names) for item in value]
    if not is_dataclass(value) or isinstance(value, type):
        return value
    changes: dict[str, Any] = {}
    for item in fields(value):
        current = getattr(value, item.name)
        if item.name in _NAMING_FIELDS and isinstance(current, str):
            new = names.get(current, current)
        elif item.name == "workflow" and isinstance(current, str):
            new = names.get(current, current)  # a swarm's workflow
        else:
            new = _renamed(current, names)
        if new is not current:
            changes[item.name] = new
    return replace(value, **changes) if changes else value


def load_program(
    path: str | Path,
    *,
    root: str | Path | None = None,
    source_overrides: Mapping[Path, str] | None = None,
    _diagnostic_context: ModuleLoadContext | None = None,
) -> Program:
    entry = Path(path).absolute()
    boundary = (
        Path(root).resolve(strict=True) if root else entry.parent.resolve(strict=True)
    )
    overrides = {
        Path(candidate).resolve(strict=True): source
        for candidate, source in (source_overrides or {}).items()
    }
    if any(not isinstance(source, str) for source in overrides.values()):
        raise TypeError("Module source overrides must be text")
    loaded: dict[Path, Program] = {}
    active: set[Path] = set()
    merged = Program()
    owners: dict[str, list[Path]] = {}
    # Each module once, in the order it finished loading: imports first.
    order: list[tuple[Path, Program, str, list[Path]]] = []
    if _diagnostic_context is not None:
        _diagnostic_context.boundary = boundary
        _diagnostic_context.sources.clear()
        _diagnostic_context.declarations.clear()
        _diagnostic_context.steps.clear()
        _diagnostic_context.error_path = None

    def mark_error(candidate: Path) -> None:
        if _diagnostic_context is not None and _diagnostic_context.error_path is None:
            _diagnostic_context.error_path = candidate

    def load(candidate: Path) -> Program:
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            if (
                _diagnostic_context is not None
                and _diagnostic_context.error_path is None
            ):
                _diagnostic_context.error_path = candidate.absolute()
            raise
        if (
            candidate.is_symlink()
            or not (
                resolved.is_relative_to(boundary) or resolved.is_relative_to(STD_ROOT)
            )
            or resolved.suffix != ".kos"
        ):
            mark_error(resolved)
            raise CheckError(
                f"Import outside the granted .kos module root: {candidate}"
            )
        if resolved in active:
            mark_error(resolved)
            raise CheckError(f"Import cycle at {resolved}")
        if resolved in loaded:
            return loaded[resolved]
        if len(loaded) + len(active) >= 64 or len(active) >= 16:
            mark_error(resolved)
            raise CheckError("Module graph exceeds file/depth limit")
        if resolved in overrides:
            source = overrides[resolved]
            data = source.encode("utf-8")
        else:
            with resolved.open("rb") as stream:
                data = stream.read(262145)
            if len(data) > 262144:
                mark_error(resolved)
                raise CheckError(f"Module exceeds 256 KiB: {resolved}")
            try:
                source = data.decode("utf-8")
            except UnicodeDecodeError:
                if (
                    _diagnostic_context is not None
                    and _diagnostic_context.error_path is None
                ):
                    _diagnostic_context.error_path = resolved
                raise
        if len(data) > 262144:
            mark_error(resolved)
            raise CheckError(f"Module exceeds 256 KiB: {resolved}")
        if _diagnostic_context is not None:
            _diagnostic_context.sources[resolved] = source
        try:
            module = parse(source, lower_thinking_steps=False)
        except ValueError as exc:
            if (
                _diagnostic_context is not None
                and _diagnostic_context.error_path is None
            ):
                _diagnostic_context.error_path = resolved
            error_type = ParseError if isinstance(exc, ParseError) else ValueError
            raise error_type(f"{resolved}: {exc}") from None
        active.add(resolved)
        visible = set()
        direct_imports: list[str] = []
        imported: list[Path] = []
        for name in module.imports:
            relative = Path(name)
            if relative.is_absolute() or relative.drive:
                mark_error(resolved)
                raise CheckError("Import paths must be relative")
            dependency_path = (
                # `std/NAME.kos` is the standard library, wherever it is
                # written; a program's own folder named std is not reached
                # this way.
                STD_ROOT / name[len(STD_PREFIX) :]
                if name.startswith(STD_PREFIX)
                else resolved.parent / relative
            )
            dependency = load(dependency_path)
            visible.update(dependency.exports)
            for choice in dependency.choices:
                if choice.name in dependency.exports:
                    # A choice is used through its constructors, so exporting
                    # the choice exports them too.
                    visible.update(
                        alternative.name for alternative in choice.alternatives
                    )
            found = dependency_path.resolve(strict=True)
            imported.append(found)
            direct_imports.append(
                STD_PREFIX + found.relative_to(STD_ROOT).as_posix()
                if found.is_relative_to(STD_ROOT)
                else found.relative_to(boundary).as_posix()
            )
        declared = {
            item.name for category in CATEGORIES for item in getattr(module, category)
        }
        # Constructors are written unqualified, so a module's own alternatives
        # are names it may use even though they are not declarations.
        local = declared | {
            alternative.name
            for choice in module.choices
            for alternative in choice.alternatives
        }
        if (
            len(module.exports) != len(set(module.exports))
            or set(module.exports) - declared
        ):
            mark_error(resolved)
            raise CheckError(f"{resolved}: exports must name unique local declarations")
        # Built-in records are added when thinking steps are lowered.
        hidden = (
            _references(module)
            - local
            - visible
            - set(BUILT_IN_RECORDS)
            - supplied_names(module.memories)
            - board_names(module.boards)
            - ambient_names(module)
            - direct_names(module)
            # A value written as a step call; `lower_sugar` gives it a name.
            - {VALUE_CALL}
            # A captured name whose type is not told yet: `kosika.lexical`.
            - {UNTOLD}
        )
        if hidden:
            mark_error(resolved)
            hint = did_you_mean(
                sorted(hidden)[0],
                local
                | visible
                | {"Text", "Number", "Bool"}
                | set(supplied_names(module.memories)),
            )
            # A name that is used as a type and never declared is a record the
            # file still needs; saying so is the whole repair.
            unwritten = [
                name
                for name in sorted(hidden)
                if name[:1].isupper() and not name.endswith("Recalled")
            ]
            if unwritten:
                hint += (
                    f" {unwritten[0]} is not declared here: declare it first, "
                    f"as `record {unwritten[0]} {{ ... }}` for a record."
                )
            if any(name in ("max", "min") for name in hidden):
                hint += " Kosika has no max or min function. Put an if in a value: `let m = if a > b { a } else { b }` gives the larger, and with `<` the smaller. Or use the method form: `a.max(b)`, `a.min(b)`, `x.clamp(lo, hi)`. Then `return {n: m}`."
            for foreign, said in _FOREIGN_NAMES:
                if foreign in hidden:
                    hint += said
            recalled = [name for name in sorted(hidden) if name.endswith("Recalled")]
            if recalled and module.memories:
                # The type of what `recall` gives is named after the memory,
                # not after the record it keeps.
                hint += (
                    " "
                    + "; ".join(
                        f"recall {memory.name} gives {recalled_record(memory.name)}"
                        for memory in module.memories
                    )
                    + "."
                )
            raise CheckError(
                f"{resolved}: unknown names, not declared here and not exported "
                f"by an import (unavailable or private symbols {sorted(hidden)!r})."
                f"{hint}"
            )
        for name in local:
            owners.setdefault(name, []).append(resolved)
            if _diagnostic_context is not None:
                _diagnostic_context.declarations.setdefault(name, set()).add(resolved)
        if _diagnostic_context is not None:
            for workflow in module.workflows:
                for step in workflow.steps:
                    _diagnostic_context.steps.setdefault(step.name, set()).add(resolved)
        module_key = (
            STD_PREFIX + resolved.relative_to(STD_ROOT).as_posix()
            if resolved.is_relative_to(STD_ROOT)
            else resolved.relative_to(boundary).as_posix()
        )
        merged.module_declarations[module_key] = tuple(sorted(declared))
        merged.module_imports[module_key] = tuple(sorted(direct_imports))
        order.append((resolved, module, module_key, imported))
        merged.module_hashes[module_key] = hashlib.sha256(data).hexdigest()
        active.remove(resolved)
        loaded[resolved] = module
        return module

    load(entry)
    renames = _module_scoped_names(order, owners, entry.resolve(), mark_error)
    for resolved, module, _, _ in order:
        if resolved in renames:
            module = _renamed(module, renames[resolved])
        for category in CATEGORIES:
            getattr(merged, category).extend(getattr(module, category))
        merged.tests.extend(module.tests)
        merged.memories.extend(module.memories)
        merged.boards.extend(module.boards)
    # Thinking steps are lowered once over the merged program, so a general
    # model declared in one module serves steps written in another and the
    # built-in records are added a single time.
    from .model_evidence import lower_model_evidence

    try:
        merged = lower_sugar(
            lower_thinking(
                lower_model_evidence(
                    lower_board(lower_memory(lower_direct(lower_ambient(lower_borrows(merged)))))
                )
            )
        )
    except (ThinkingError, MemoryError_, BoardError) as exc:
        raise CheckError(str(exc)) from exc
    check(merged)
    if merged.tests:
        # Imported here: the test checker builds on the checker and runtime.
        from .testing import check_tests

        check_tests(merged)
    return merged
