"""Lower lexical functions to private names and explicit, immutable captures.

Internal names contain '/' and '$', which cannot be spelled as source identifiers.
Captures use binding identities, not caller names, so shadowing is lexical.

A nested function may stand anywhere among its function's lines. It sees the
parameters and the names declared above it, and is used below it. A `let` with
no written type is captured as `UNTOLD`, and `fill_captured_types` tells the
type once the whole program is together. `native/nesting.go` holds the native
engine to the same rules, in the same words.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .ast import (
    ArrayExpr,
    Assignment,
    BinaryExpr,
    Block,
    ConditionalExpr,
    Expression,
    FailExpr,
    Field,
    FieldExpr,
    ForExpr,
    FunctionCallExpr,
    FunctionDecl,
    FunctionRefExpr,
    IndexExpr,
    LocalBinding,
    MatchExpr,
    MethodCallExpr,
    Program,
    RecordExpr,
    RepeatExpr,
    ReturnExpr,
    TryExpr,
    UnaryExpr,
    VariableExpr,
    function_body,
)
from .parser import ParseError

#: The type of a captured name whose `let` states none, until it is told.
UNTOLD = "$untold"

# Source variable -> (lexical binding identity, type).
Variables = dict[str, tuple[str, str]]


@dataclass(frozen=True)
class _Local:
    """A nested function as the code that calls it finds it."""

    name: str
    captures: tuple[str, ...]
    #: Whether the line that uses it is above the one that declares it.
    early: bool = False


Functions = dict[str, _Local]


def _expression(
    value: Expression,
    variables: Variables,
    environment: dict[str, str],
    functions: Functions,
    hidden: frozenset[str] = frozenset(),
) -> Expression:
    """`value` with captured names and nested functions called by their
    private names. `hidden` holds the names that a loop or an `otherwise`
    around it has given a second meaning."""

    def walk(item: Expression) -> Expression:
        return _expression(item, variables, environment, functions, hidden)

    def inside(item: Expression, *names: str | None) -> Expression:
        """`item` where `names` are its own: not captured, nor functions."""

        own = {name for name in names if name}
        return _expression(
            item,
            {key: held for key, held in variables.items() if key not in own},
            environment,
            {key: held for key, held in functions.items() if key not in own},
            hidden | own,
        )

    def captured(name: str, local: _Local) -> tuple[tuple[str, Expression], ...]:
        if local.early:
            raise ParseError(
                f"Function {name!r} is used above the line that declares it: "
                f"write `fn {name}` first"
            )
        for key in local.captures:
            if environment[key] in hidden:
                raise ParseError(
                    f"{environment[key]!r} is given a second meaning around the "
                    f"use of {name!r}, a function that sees the first one: give "
                    "one of them another name"
                )
        return tuple(
            (f"$capture:{key}", VariableExpr(environment[key]))
            for key in local.captures
        )

    if isinstance(value, VariableExpr):
        binding = variables.get(value.name)
        return VariableExpr(environment[binding[0]]) if binding else value
    if isinstance(value, FunctionCallExpr):
        arguments = tuple((key, walk(argument)) for key, argument in value.arguments)
        binding = variables.get(value.function_name)
        if binding:
            return FunctionCallExpr(environment[binding[0]], arguments)
        local = functions.get(value.function_name)
        if local is None:
            return FunctionCallExpr(value.function_name, arguments)
        return FunctionCallExpr(
            local.name, arguments + captured(value.function_name, local)
        )
    if isinstance(value, FunctionRefExpr):
        local = functions.get(value.function_name)
        if local is None:
            return FunctionRefExpr(value.function_name, ())
        return FunctionRefExpr(local.name, captured(value.function_name, local))
    if isinstance(value, ForExpr):
        return replace(
            value,
            sequence=walk(value.sequence),
            body=inside(value.body, value.item_name, value.index_name),
            condition=None
            if value.condition is None
            else inside(value.condition, value.item_name, value.index_name),
        )
    if isinstance(value, RepeatExpr):
        return replace(value, count=walk(value.count), body=walk(value.body))
    if isinstance(value, TryExpr):
        return replace(
            value,
            body=walk(value.body),
            fallback=None
            if value.fallback is None
            else inside(value.fallback, value.error_name),
        )
    if isinstance(value, Assignment):
        held = variables.get(value.target)
        if held and environment[held[0]].startswith("$capture:"):
            raise ParseError(
                f"A nested function cannot change {value.target!r}, which belongs "
                "to the function around it: return the new value, and assign it there"
            )
        return replace(value, value=walk(value.value))
    if isinstance(value, Block):
        # A name declared in the braces is the block's own from there on.
        own: list[str] = []
        lines: list[LocalBinding | Assignment | Expression] = []
        for line in value.statements:
            if isinstance(line, LocalBinding):
                lines.append(replace(line, value=inside(line.value, *own)))
                own.append(line.name)
            else:
                lines.append(inside(line, *own))
        return Block(
            tuple(lines),
            None if value.result is None else inside(value.result, *own),
        )
    if isinstance(value, FieldExpr):
        return replace(value, base=walk(value.base))
    if isinstance(value, IndexExpr):
        return replace(value, base=walk(value.base), index=walk(value.index))
    if isinstance(value, ArrayExpr):
        return replace(value, items=tuple(walk(item) for item in value.items))
    if isinstance(value, RecordExpr):
        return replace(
            value,
            fields=tuple((key, walk(item)) for key, item in value.fields),
            base=None if value.base is None else walk(value.base),
        )
    if isinstance(value, MethodCallExpr):
        return replace(
            value,
            target=walk(value.target),
            arguments=tuple((key, walk(item)) for key, item in value.arguments),
        )
    if isinstance(value, ReturnExpr):
        return replace(value, value=walk(value.value))
    if isinstance(value, FailExpr):
        return replace(value, message=walk(value.message))
    if isinstance(value, UnaryExpr):
        return replace(value, operand=walk(value.operand))
    if isinstance(value, BinaryExpr):
        return replace(value, left=walk(value.left), right=walk(value.right))
    if isinstance(value, ConditionalExpr):
        return replace(
            value,
            condition=walk(value.condition),
            when_true=walk(value.when_true),
            when_false=walk(value.when_false),
        )
    if isinstance(value, MatchExpr):
        return replace(
            value,
            subject=walk(value.subject),
            arms=tuple(
                replace(arm, value=inside(arm.value, *arm.bindings))
                for arm in value.arms
            ),
        )
    return value


def lower_nested_functions(program: Program) -> Program:
    if not any(function.nested for function in program.functions):
        return program
    lowered: list[FunctionDecl] = []

    def lower(
        function: FunctionDecl,
        name: str,
        inherited: Variables,
        capture_types: dict[str, str],
        functions: Functions,
    ) -> None:
        variables = dict(inherited)
        environment = {key: f"$capture:{key}" for key in capture_types}
        types = dict(capture_types)
        for parameter in function.parameters:
            identity = f"{name}/{parameter.name}"
            variables[parameter.name] = (identity, parameter.type_name)
            types[identity] = parameter.type_name
            environment[identity] = parameter.name
        seen: set[str] = set()
        for child in function.nested:
            if child.name in seen:
                raise ParseError(
                    f"Duplicate nested function {child.name!r} in {name!r}"
                )
            seen.add(child.name)
        body = function_body(function)
        # How many lines stand above each nested function.
        places = function.nested_after or (len(body),) * len(function.nested)
        own = {
            child.name: _Local(f"{name}/{child.name}", (), early=True)
            for child in function.nested
        }
        # What each nested function finds around it.
        around: list[tuple[FunctionDecl, Variables, dict[str, str]]] = []
        bindings: list[LocalBinding] = []
        statements: list[Assignment | Expression] = []
        for index in range(len(body) + 1):
            for child, place in zip(function.nested, places):
                if place == index:
                    own[child.name] = _Local(f"{name}/{child.name}", tuple(types))
                    around.append((child, dict(variables), dict(types)))
            if index == len(body):
                break
            line = body[index]
            here = {**functions, **own}
            if not isinstance(line, LocalBinding):
                statements.append(_expression(line, variables, environment, here))
                continue
            value = _expression(line.value, variables, environment, here)
            bindings.append(replace(line, value=value))
            identity = f"{name}/{line.name}"
            type_name = line.type_name or UNTOLD
            variables[line.name] = (identity, type_name)
            types[identity] = type_name
            environment[identity] = line.name
        result = _expression(
            function.return_value, variables, environment, {**functions, **own}
        )
        parameters = function.parameters + tuple(
            Field(f"$capture:{key}", type_name)
            for key, type_name in capture_types.items()
        )
        lowered.append(
            replace(
                function,
                name=name,
                parameters=parameters,
                bindings=tuple(bindings),
                statements=tuple(statements),
                return_value=result,
                ensures=None
                if function.ensures is None
                else _expression(
                    function.ensures,
                    {key: held for key, held in variables.items() if key != "result"},
                    environment,
                    {**functions, **own},
                ),
                nested=(),
                nested_after=(),
            )
        )
        for child, visible, held in around:
            # A function declared further down may see names this one cannot.
            known = {
                key: replace(local, early=not set(local.captures) <= set(held))
                for key, local in own.items()
            }
            lower(
                child,
                f"{name}/{child.name}",
                visible,
                held,
                {**functions, **known},
            )

    for function in program.functions:
        lower(function, function.name, {}, {}, {})
    return replace(program, functions=lowered)


def fill_captured_types(program: Program) -> Program:
    """Tell the type of each captured name whose `let` states none.

    A function comes before the ones nested in it, so by the time a nested
    function is reached everything it captures is told. A `let` that is itself
    wrong is left alone: the checker comes to it first and says what is wrong.
    """

    if not any(
        parameter.type_name == UNTOLD
        for function in program.functions
        for parameter in function.parameters
    ):
        return program
    from .checker import inferred_locals

    functions = list(program.functions)
    # A function two modules both declare is called `MODULE.NAME` by now; its
    # captures keep the name it was written with. A module's functions stand
    # together, so the nearest ones below are the ones meant.
    written = [function.name.rsplit(".", 1)[-1] for function in functions]
    for index, name in enumerate(written):
        inner = []
        for at in range(index + 1, len(functions)):
            if written[at] == name:
                break
            if written[at].startswith(f"{name}/"):
                inner.append(at)
        told: dict[str, str] = {}
        # A `let` may call a nested function that captures the one above it,
        # so telling one type can be what lets the next be told.
        while any(
            parameter.type_name == UNTOLD
            for at in inner
            for parameter in functions[at].parameters
        ):
            found = inferred_locals(
                replace(program, functions=functions), functions[index]
            )
            if found.keys() == told.keys():
                break
            told = found
            types = {f"$capture:{name}/{local}": kind for local, kind in told.items()}
            for at in inner:
                functions[at] = replace(
                    functions[at],
                    parameters=tuple(
                        replace(parameter, type_name=types[parameter.name])
                        if parameter.type_name == UNTOLD and parameter.name in types
                        else parameter
                        for parameter in functions[at].parameters
                    ),
                )
    return replace(program, functions=functions)
