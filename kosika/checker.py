from __future__ import annotations

import math
import re
import weakref
from dataclasses import fields, is_dataclass, replace
from typing import Any

from .ast import (
    PLAN_FILE_FIELDS,
    AgentCall,
    AgentDecl,
    ArrayExpr,
    Assignment,
    BinaryExpr,
    Block,
    BreakExpr,
    ConditionalExpr,
    ContinueExpr,
    EnumValueExpr,
    FailExpr,
    Field,
    FieldExpr,
    ForExpr,
    FunctionCall,
    FunctionCallExpr,
    FunctionExpr,
    FunctionDecl,
    FunctionRefExpr,
    IndexExpr,
    LiteralExpr,
    LocalBinding,
    MatchExpr,
    MethodCallExpr,
    ModelCall,
    ModelVarExpr,
    Program,
    RecordExpr,
    RepeatExpr,
    ReturnExpr,
    Step,
    ThinkCall,
    ToolCall,
    ToolVarExpr,
    TryExpr,
    UnaryExpr,
    VariableExpr,
    WorkflowCall,
    WorkflowDecl,
    function_body,
    method_function,
    static_function_references,
)
from .borrowing import borrow_problem, borrowed_note, first_owner
from .builtin_methods import MethodError, did_you_mean
from .builtin_methods import parameter_types as method_parameter_types
from .builtin_methods import resolve as resolve_method
from .builtin_methods import return_type as method_return_type
from .function_types import (
    NEVER,
    SHAPES,
    assignable,
    function_type,
    is_map,
    is_optional,
    public_type,
    signature,
    unify,
)
from .schema import implements
from .sugar import VALUE_CALL, resolve_for_value, resolve_unnamed
from .sugar import call_output as _call_output
from .system_tools import declaration_problem


class CheckError(ValueError):
    pass


OPTIONAL_HINT = " A Number? may be empty. Use `x.or(default: 0)` for a Number with a fallback, or `x.value()` when it must be there. `if`, `or` and `??` do not narrow it, and `list.first()` gives a Number?."


def optional_hint(wanted: str, *given: str) -> str:
    """What to do when a Number? is used where a Number is needed."""

    if wanted.endswith("?"):
        return ""
    if any(one == wanted + "?" for one in given):
        return OPTIONAL_HINT
    return ""


_ALLOWED_ACCESS = {"observe", "analyze", "prepare", "execute"}
_PRIMITIVE_TYPES = {"Text", "Number", "Bool", "Null"}

#: Names to declarations, per program, by identity. A program is never
#: changed once made, so the table built for one stays right for as long as
#: it lives. Walking every function to look one up, on every expression, is
#: what made a large file take seconds to check.
_INDEX: dict[int, tuple[weakref.ref[Program], dict[str, dict]]] = {}


def _index(program: Program) -> dict[str, dict]:
    """This program's declarations, by the name each is written under."""

    known = _INDEX.get(id(program))
    if known is not None and known[0]() is program:
        return known[1]
    alternatives: dict[str, tuple[object, object]] = {}
    for choice in program.choices:
        for alternative in choice.alternatives:
            alternatives[alternative.name] = (choice, alternative)
    built: dict[str, dict] = {
        "functions": {item.name: item for item in program.functions},
        "records": {item.name: item for item in program.records},
        "fields": {
            record.name: {field.name: field.type_name for field in record.fields}
            for record in program.records
        },
        "models": {item.name: item for item in program.models},
        "tools": {item.name: item for item in program.tools},
        "workflows": {item.name: item for item in program.workflows},
        "shapes": {item.name: item for item in program.shapes},
        "choices": {item.name: item for item in program.choices},
        "enums": {item.name: item for item in program.enums},
        "alternatives": alternatives,
    }
    key = id(program)
    _INDEX[key] = (
        weakref.ref(program, lambda _ref: _INDEX.pop(key, None)),
        built,
    )
    return built


#: The key a function's bindings carry while it is a record's own function:
#: the record whose fields it may see, private ones included.
_SELF_RECORD = "$record"


def _record_of(bindings: object) -> str:
    """The record whose function is being checked, "" outside one."""

    if isinstance(bindings, dict):
        return str(bindings.get(_SELF_RECORD, ""))
    return ""


def _private_field(program: Program, record_name: str, field_name: str) -> bool:
    """Whether the record keeps this field to its own functions."""

    for record in program.records:
        if record.name == record_name:
            return any(
                field.name == field_name and field.private for field in record.fields
            )
    return False


def _record_fields(program: Program, record_name: str) -> dict[str, str]:
    fields = _index(program)["fields"].get(record_name)
    if fields is None:
        raise CheckError(f"Unknown record type {record_name!r}")
    return dict(fields)


def _record_of_shape(
    program: Program, shape: str, names: list[str], *, step_name: str
) -> str:
    """The record a literal is, where a value of a shape is expected: the one
    record of that shape with exactly the literal's fields."""

    members = SHAPES.get().get(shape, frozenset())
    records = [record for record in program.records if record.name in members]
    fits = [
        record.name
        for record in records
        if {field.name for field in record.fields} == set(names)
    ]
    if len(fits) == 1:
        return fits[0]
    if not records:
        raise CheckError(
            f"Step {step_name!r} gives a record literal for the shape {shape!r}, "
            "but no record has the functions of that shape"
        )
    count = "more than one record" if fits else "no record"
    raise CheckError(
        f"Step {step_name!r} gives a record literal for the shape {shape!r}, but "
        f"{count} of that shape has exactly those fields; name the one you mean, "
        f"as `{(fits or [records[0].name])[0]}(...)`"
    )


def _defaults_hint(program: Program, record_name: str, missing: set[str]) -> str:
    """Said when every field a literal leaves out has a default: written like
    a call, the record fills them in."""

    given = {
        field.name
        for record in program.records
        if record.name == record_name
        for field in record.fields
        if field.default_value is not None
    }
    if not missing <= given:
        return ""
    return f"; write `{record_name}(...)` to have their defaults filled in"


def _one_name_off(program: Program, written: set[str]) -> tuple[str, str] | None:
    """The one record a literal is a single name away from, and that name.

    A literal the checker cannot type was still written on purpose: when one
    record holds every field but one, and the name written in that field's
    place is a close misspelling of it, naming the record and the name is
    the fix. Two such records name nothing, since either could be meant.
    """

    found: list[tuple[str, str]] = []
    for record in program.records:
        fields = _record_fields(program, record.name)
        stray = written - set(fields)
        absent = set(fields) - written
        if len(stray) != 1 or len(absent) > 1:
            continue
        name = sorted(stray)[0]
        if did_you_mean(name, fields):
            found.append((record.name, name))
    return found[0] if len(found) == 1 else None


def _check_stores(program: Program) -> None:
    """A store declares the tables a program means, so its words are checked.

    What is checked here needs no file: a column holds one of the three
    `Text`, `Number` and `Bool`, nothing is declared twice, and the file a
    store names is a path beside the program rather than an absolute one.
    Whether the file agrees is a preflight, before the first step of a run
    (see `kosika.database.check_stores`), since only the host knows the file.
    """

    from .database import ROW_FIELD_TYPES

    seen: set[str] = set()
    files: dict[str, str] = {}
    for store in program.stores:
        if store.name in seen:
            raise CheckError(f"Store {store.name!r} is declared more than once")
        seen.add(store.name)
        if not store.tables:
            raise CheckError(
                f"Store {store.name!r} declares no table; a store says which "
                "tables a program means"
            )
        if not store.file.strip():
            raise CheckError(
                f"Store {store.name!r} names an empty file; say which database "
                'it means, as `at "./notes.db"`'
            )
        named = store.file.replace("\\", "/")
        if named.startswith("/") or (
            len(named) > 1 and named[0].isalpha() and named[1] == ":"
        ):
            raise CheckError(
                f"Store {store.name!r} names the file {store.file!r}; a store's "
                'file is a path beside the program, as `at "./notes.db"`'
            )
        if store.file in files:
            raise CheckError(
                f"Stores {files[store.file]!r} and {store.name!r} both name "
                f"{store.file!r}; one store says what a file holds"
            )
        files[store.file] = store.name
        tables = [table.name for table in store.tables]
        if len(set(tables)) != len(tables):
            raise CheckError(
                f"Store {store.name!r} declares the table "
                f"{_repeated_name(tables)!r} twice"
            )
        for table in store.tables:
            if not table.columns:
                raise CheckError(
                    f"Table {store.name}.{table.name} declares no column; a "
                    "table says which columns a program means"
                )
            columns = [column.name for column in table.columns]
            if len(set(columns)) != len(columns):
                raise CheckError(
                    f"Table {store.name}.{table.name} declares the column "
                    f"{_repeated_name(columns)!r} twice"
                )
            for column in table.columns:
                if column.type_name not in ROW_FIELD_TYPES:
                    raise CheckError(
                        f"Store {store.name!r} declares "
                        f"{table.name}.{column.name} as {column.type_name!r}; a "
                        "column of a store is one of: "
                        f"{', '.join(ROW_FIELD_TYPES)}"
                    )


def _repeated_name(names: list[str]) -> str:
    """The first name declared more than once."""

    counted: dict[str, int] = {}
    for name in names:
        counted[name] = counted.get(name, 0) + 1
    return min(name for name, count in counted.items() if count > 1)


def _check_stores(program: Program) -> None:
    """A store declares the tables a program means, so its words are checked.

    What is checked here needs no file: a column holds one of the three
    `Text`, `Number` and `Bool`, nothing is declared twice, and the file a
    store names is a path beside the program rather than an absolute one.
    Whether the file agrees is a preflight, before the first step of a run
    (see `kosika.database.check_stores`), since only the host knows the file.
    """

    from .database import ROW_FIELD_TYPES

    seen: set[str] = set()
    files: dict[str, str] = {}
    for store in program.stores:
        if store.name in seen:
            raise CheckError(f"Store {store.name!r} is declared more than once")
        seen.add(store.name)
        if not store.tables:
            raise CheckError(
                f"Store {store.name!r} declares no table; a store says which "
                "tables a program means"
            )
        if not store.file.strip():
            raise CheckError(
                f"Store {store.name!r} names an empty file; say which database "
                "it means, as `at \"./notes.db\"`"
            )
        named = store.file.replace("\\", "/")
        if named.startswith("/") or (
            len(named) > 1 and named[0].isalpha() and named[1] == ":"
        ):
            raise CheckError(
                f"Store {store.name!r} names the file {store.file!r}; a store's "
                "file is a path beside the program, as `at \"./notes.db\"`"
            )
        if store.file in files:
            raise CheckError(
                f"Stores {files[store.file]!r} and {store.name!r} both name "
                f"{store.file!r}; one store says what a file holds"
            )
        files[store.file] = store.name
        tables = [table.name for table in store.tables]
        if len(set(tables)) != len(tables):
            raise CheckError(
                f"Store {store.name!r} declares the table "
                f"{_repeated_name(tables)!r} twice"
            )
        for table in store.tables:
            if not table.columns:
                raise CheckError(
                    f"Table {store.name}.{table.name} declares no column; a "
                    "table says which columns a program means"
                )
            columns = [column.name for column in table.columns]
            if len(set(columns)) != len(columns):
                raise CheckError(
                    f"Table {store.name}.{table.name} declares the column "
                    f"{_repeated_name(columns)!r} twice"
                )
            for column in table.columns:
                if column.type_name not in ROW_FIELD_TYPES:
                    raise CheckError(
                        f"Store {store.name!r} declares "
                        f"{table.name}.{column.name} as {column.type_name!r}; a "
                        "column of a store is one of: "
                        f"{', '.join(ROW_FIELD_TYPES)}"
                    )


def _repeated_name(names: list[str]) -> str:
    """The first name declared more than once."""

    counted: dict[str, int] = {}
    for name in names:
        counted[name] = counted.get(name, 0) + 1
    return min(name for name, count in counted.items() if count > 1)


def _validate_type_name(program: Program, type_name: str) -> None:
    function_signature = signature(type_name)
    if function_signature:
        parameters, output = function_signature
        if len({p.name for p in parameters}) != len(parameters):
            raise CheckError("Duplicate parameter in function type")
        for parameter in parameters:
            _validate_type_name(program, parameter.type_name)
        _validate_type_name(program, output)
        return
    if type_name in _PRIMITIVE_TYPES:
        return
    if type_name.endswith(("[]", "{}")):
        _validate_type_name(program, type_name[:-2])
        return
    if type_name.endswith("?"):
        if type_name.endswith("??") or type_name == "Null?":
            raise CheckError(f"Unknown field type {type_name!r}")
        _validate_type_name(program, type_name[:-1])
        return
    if type_name not in {record.name for record in program.records} | {
        enum.name for enum in program.enums
    } | {shape.name for shape in program.shapes} | {
        choice.name for choice in program.choices
    }:
        if type_name == "Choice":
            # Choice is the built-in a thinking step gives; it is a type in a
            # program that has one, and no record may hold it otherwise.
            raise CheckError(
                f"Unknown field type {type_name!r}: Choice is what a thinking "
                "step (classify, extract, summarize, decide) gives, and it is "
                "a type only in a program that has one; keep the record's "
                "fields Text, or add the step that produces it"
            )
        raise CheckError(f"Unknown field type {type_name!r}")


def _choice_named(program: Program, type_name: str):
    """The `choice` a type name names, or None."""

    return _index(program)["choices"].get(type_name)


def _choice_alternative(program: Program, name: str):
    """The choice and alternative a constructor name names, or (None, None)."""

    found = _index(program)["alternatives"].get(name)
    if found is None:
        return None, None
    return found


def _enum_values(program: Program, type_name: str) -> tuple[str, ...] | None:
    enum = _index(program)["enums"].get(type_name)
    return None if enum is None else enum.values


def inferred_locals(program: Program, function: FunctionDecl) -> dict[str, str]:
    """The types of a function's `let`s, as far down as they can be told."""

    _note_shapes(program)
    bindings = _Env()
    bindings.returns = function.output_type
    if "$" in function.name:
        bindings[_SELF_RECORD] = function.name.split("$", 1)[0]
    for parameter in function.parameters:
        bindings[parameter.name] = parameter.type_name
    found: dict[str, str] = {}
    try:
        for line in function_body(function):
            if isinstance(line, LocalBinding):
                found[line.name] = bindings[line.name] = (
                    line.type_name
                    or _expression_type(
                        line.value,
                        bindings,
                        program,
                        step_name=f"function {function.name}",
                    )
                )
                if line.mutable:
                    bindings.mutable.add(line.name)
            else:
                bindings.prove_present(_present_after(line, bindings))
    except CheckError:
        pass  # `check` comes to this function too, and says what is wrong.
    return found


def _check_shapes(program: Program) -> None:
    taken = (
        {record.name for record in program.records}
        | {enum.name for enum in program.enums}
        | {choice.name for choice in program.choices}
    )
    seen: set[str] = set()
    for shape in program.shapes:
        if shape.name in seen:
            raise CheckError(f"Shape {shape.name!r} is declared more than once")
        if shape.name in taken or shape.name in _PRIMITIVE_TYPES:
            raise CheckError(
                f"Shape {shape.name!r} has the name of a record, an enum or a type"
            )
        seen.add(shape.name)
        if not shape.methods:
            raise CheckError(f"Shape {shape.name!r} needs at least one function")
        names = [method.name for method in shape.methods]
        if len(set(names)) != len(names):
            raise CheckError(f"Shape {shape.name!r} names a function twice")
        for method in shape.methods:
            for parameter in method.parameters:
                _validate_type_name(program, parameter.type_name)
            _validate_type_name(program, method.output_type)
    _note_shapes(program)


def _note_shapes(program: Program) -> None:
    SHAPES.set(
        {
            shape.name: frozenset(
                record.name
                for record in program.records
                if implements(program, record.name, shape.name)
            )
            for shape in program.shapes
        }
    )


def _check_enums(program: Program) -> None:
    taken = {record.name for record in program.records} | {
        choice.name for choice in program.choices
    }
    seen: set[str] = set()
    for enum in program.enums:
        if enum.name in seen:
            raise CheckError(f"Enum {enum.name!r} is declared more than once")
        if enum.name in taken or enum.name in _PRIMITIVE_TYPES:
            raise CheckError(f"Enum {enum.name!r} has the name of a record or a type")
        seen.add(enum.name)
        if not enum.values:
            raise CheckError(f"Enum {enum.name!r} needs at least one value")
        if len(set(enum.values)) != len(enum.values):
            raise CheckError(f"Enum {enum.name!r} names a value twice")


def _check_choices(program: Program) -> None:
    taken = (
        {record.name for record in program.records}
        | {enum.name for enum in program.enums}
        | {shape.name for shape in program.shapes}
    )
    seen: set[str] = set()
    choice_names = {choice.name for choice in program.choices}
    constructors: dict[str, str] = {}
    function_names = {function.name for function in program.functions}
    for choice in program.choices:
        if choice.name in seen:
            raise CheckError(f"Choice {choice.name!r} is declared more than once")
        if choice.name in taken or choice.name in _PRIMITIVE_TYPES:
            raise CheckError(
                f"Choice {choice.name!r} has the name of a record, enum, shape or type"
            )
        seen.add(choice.name)
        if not choice.alternatives:
            raise CheckError(f"Choice {choice.name!r} needs at least one alternative")
        names = [alternative.name for alternative in choice.alternatives]
        if len(set(names)) != len(names):
            raise CheckError(f"Choice {choice.name!r} names an alternative twice")
        for alternative in choice.alternatives:
            if alternative.name in {"true", "false", "null", "_"}:
                raise CheckError(
                    f"Choice {choice.name!r} cannot name an alternative "
                    f"{alternative.name!r}"
                )
            if alternative.name in constructors:
                raise CheckError(
                    f"Choice alternatives {constructors[alternative.name]!r} and "
                    f"{choice.name!r} both name {alternative.name!r}; "
                    "constructors are written unqualified, so their names must "
                    "be unique"
                )
            if (
                alternative.name in taken
                or alternative.name in function_names
                or alternative.name in choice_names
            ):
                raise CheckError(
                    f"Choice alternative {alternative.name!r} has the name of a "
                    "record, enum, shape, function or type"
                )
            constructors[alternative.name] = choice.name
            fields = [field.name for field in alternative.fields]
            if len(set(fields)) != len(fields):
                raise CheckError(
                    f"Choice alternative {alternative.name!r} names a field twice"
                )
            for field in alternative.fields:
                _validate_type_name(program, field.type_name)


def _literal_type(value: object) -> str:
    if value is None:
        return "Null"
    if isinstance(value, bool):
        return "Bool"
    if isinstance(value, str):
        return "Text"
    if isinstance(value, (int, float)):
        return "Number"
    raise CheckError(f"Unsupported literal value {value!r}")


def _check_field_argument(
    program: Program,
    argument: object,
    element_type: str,
    allowed: list[str],
    *,
    step_name: str,
    method: str,
) -> None:
    """A `field:` argument names a field of the array's record element.

    It is a text literal, not a computed value, so the checker can prove the
    field exists and has a type the method can order, add, or group by.
    """

    if element_type not in {record.name for record in program.records}:
        array_type = element_type + "[]"
        raise CheckError(
            f"Step {step_name!r} unknown method: {method!r} needs an array of "
            f"records, got {array_type!r}"
        )
    if not isinstance(argument, LiteralExpr) or not isinstance(argument.value, str):
        raise CheckError(
            f"Step {step_name!r} method {method!r} takes (field: Text), got "
            "a computed value; write the field name in quotes"
        )
    fields = _record_fields(program, element_type)
    field_type = fields.get(argument.value)
    if field_type is None:
        raise CheckError(
            f"Step {step_name!r} references unknown field "
            f"{argument.value!r} on {element_type!r}."
            f"{did_you_mean(argument.value, fields)}"
        )
    if field_type not in allowed:
        wanted = " or ".join(allowed)
        raise CheckError(
            f"Step {step_name!r} method {method!r} argument 'field' expects "
            f"{wanted!r}, got {field_type!r}"
        )


def _absent_hint(type_name: str) -> str:
    if is_map(type_name):
        return "a map is read with .get(key: ...), .has(key: ...), or .keys()"
    return (
        "the value may be absent; use .or(default: ...) to supply a fallback, "
        ".exists() to test it, or .value() to require it"
    )


class _Env(dict):
    """Name -> type map that also records which names may be assigned.

    Subclasses ``dict`` so every existing ``name in bindings``,
    ``bindings.get(name)`` and indexing call keeps working unchanged. Only scope
    creation needs to know this class exists, and those go through ``child()``.
    """

    def __init__(self, source=None, *, mutable: set[str] | None = None):
        super().__init__(source or {})
        self.mutable: set[str] = set() if mutable is None else mutable
        # The result type of the function being checked, for early returns.
        # None outside a function body, where `return` is not allowed.
        self.returns: str | None = None
        # Optional names proved present by a test such as `if x.exists()`.
        # Their type here is the plain `T`; `exists`, `value`, and `or` still
        # work on them so code written before narrowing keeps checking.
        self.present: set[str] = set()
        # The scope around a function written as a value, which it cannot
        # see; kept only to say so when its body names one of them.
        self.outside: _Env | None = None

    def child(self) -> _Env:
        # A nested scope still sees the enclosing mutable names, so a `var`
        # declared outside a loop stays assignable inside it.
        scope = _Env(self, mutable=set(self.mutable))
        scope.returns = self.returns
        scope.present = set(self.present)
        scope.outside = self.outside
        return scope

    def narrowed(self, names: frozenset[str]) -> _Env:
        """A child scope in which each of `names` is known to hold a value."""
        scope = self.child()
        scope.prove_present(names)
        return scope

    def prove_present(self, names: frozenset[str]) -> None:
        for name in names:
            self[name] = self[name][:-1]
            self.present.add(name)


_NOTHING: frozenset[str] = frozenset()


def _proved_present(
    condition: object, bindings: _Env
) -> tuple[frozenset[str], frozenset[str]]:
    """Names a condition proves present: (when it is true, when it is false).

    Only a plain immutable name counts. A `var` could be set back to null
    after the test, and a field or index is not a name the scope tracks.
    """

    if (
        isinstance(condition, MethodCallExpr)
        and condition.method == "exists"
        and not condition.arguments
        and isinstance(condition.target, VariableExpr)
    ):
        name = condition.target.name
        if (
            name not in bindings.mutable
            and name not in bindings.present
            and is_optional(bindings.get(name) or "")
        ):
            return frozenset({name}), _NOTHING
        return _NOTHING, _NOTHING
    if isinstance(condition, UnaryExpr) and condition.operator == "not":
        when_true, when_false = _proved_present(condition.operand, bindings)
        return when_false, when_true
    if isinstance(condition, BinaryExpr) and condition.operator in ("and", "or"):
        left = _proved_present(condition.left, bindings)
        right = _proved_present(condition.right, bindings)
        if condition.operator == "and":
            return left[0] | right[0], _NOTHING
        return _NOTHING, left[1] | right[1]
    return _NOTHING, _NOTHING


def _always_leaves(expression: object) -> bool:
    """True when evaluating `expression` never continues to the next line."""

    if isinstance(expression, (ReturnExpr, BreakExpr, ContinueExpr, FailExpr)):
        return True
    if isinstance(expression, Block):
        if expression.result is not None:
            return _always_leaves(expression.result)
        return bool(expression.statements) and _always_leaves(expression.statements[-1])
    if isinstance(expression, ConditionalExpr):
        return _always_leaves(expression.when_true) and _always_leaves(
            expression.when_false
        )
    return False


def _present_after(statement: object, bindings: _Env) -> frozenset[str]:
    """Names proved present for the lines after a guard statement.

    `if not x.exists() { return ... }` leaves when `x` is absent, so every
    line after it may use `x` directly.
    """

    if not isinstance(statement, ConditionalExpr):
        return _NOTHING
    when_true, when_false = _proved_present(statement.condition, bindings)
    names = _NOTHING
    if _always_leaves(statement.when_true):
        names |= when_false
    if _always_leaves(statement.when_false):
        names |= when_true
    return names


def _expression_type(
    expression: object,
    bindings: _Env,
    program: Program,
    *,
    step_name: str,
    expected_type: str | None = None,
) -> str:
    # A literal written where `T?` is wanted is typed as the plain `T`; the
    # caller's assignability check then accepts it.
    if expected_type is not None and is_optional(expected_type):
        expected_type = expected_type[:-1]
    if isinstance(expression, Assignment):
        target_type = bindings.get(expression.target)
        if target_type is None:
            raise CheckError(
                f"Step {step_name!r} assigns to unknown variable {expression.target!r}."
                " Declare it first with `var total = 0`, then assign with `total = total + v`. Use `var`, not `let`, for a value that changes."
            )
        if expression.target not in bindings.mutable:
            raise CheckError(
                f"Step {step_name!r} cannot assign to {expression.target!r}: "
                f"declare it with 'var' to make it assignable"
            )
        assigned_type = _expression_type(
            expression.value,
            bindings,
            program,
            step_name=step_name,
            expected_type=target_type,
        )
        if not assignable(assigned_type, target_type):
            raise CheckError(
                f"Step {step_name!r} assigns {assigned_type!r} to "
                f"{expression.target!r} of type {target_type!r}"
            )
        return target_type
    if isinstance(expression, Block):
        inner = bindings.child()
        for statement in expression.statements:
            if isinstance(statement, LocalBinding):
                if statement.name in bindings:
                    raise CheckError(
                        f"Step {step_name!r} local {statement.name!r} shadows an "
                        f"enclosing binding"
                    )
                if statement.type_name is not None:
                    _validate_type_name(program, statement.type_name)
                declared = _expression_type(
                    statement.value,
                    inner,
                    program,
                    step_name=step_name,
                    expected_type=statement.type_name,
                )
                if statement.type_name is not None and declared != statement.type_name:
                    raise CheckError(
                        f"Step {step_name!r} local {statement.name!r} expects "
                        f"{statement.type_name!r}, got {declared!r}"
                    )
                inner[statement.name] = declared
                if statement.mutable:
                    inner.mutable.add(statement.name)
            else:
                _expression_type(statement, inner, program, step_name=step_name)
                inner.prove_present(_present_after(statement, inner))
        if expression.result is None:
            return "Null"
        return _expression_type(
            expression.result,
            inner,
            program,
            step_name=step_name,
            expected_type=expected_type,
        )
    if isinstance(expression, MatchExpr):
        subject_type = _expression_type(
            expression.subject, bindings, program, step_name=step_name
        )
        # `T?` is matched too. `null` is one more value of the subject, and
        # the arms must say what happens to it, as a Bool's arms must say
        # both `true` and `false`.
        optional = is_optional(subject_type)
        element_type = subject_type[:-1] if optional else subject_type
        values = _enum_values(program, element_type)
        choice = _choice_named(program, element_type)
        if element_type not in _PRIMITIVE_TYPES and values is None and choice is None:
            raise CheckError("Match subjects must be scalar values or a choice")
        seen: list[object] = []
        seen_alternatives: set[str] = set()
        exhaustive = False
        result_type = expected_type

        def covered_parts() -> bool:
            """Whether every non-null value of the subject has an arm."""

            if choice is not None:
                return len(seen_alternatives) == len(choice.alternatives)
            if element_type == "Null":
                return bool(seen)
            if values is not None:
                return set(values) <= {item for item in seen if item is not None}
            if element_type == "Bool":
                return {True, False} <= set(seen)
            return False

        def null_seen() -> bool:
            return any(item is None for item in seen)

        def complete() -> bool:
            return covered_parts() and (not optional or null_seen())

        for arm in expression.arms:
            if exhaustive:
                raise CheckError("Unreachable match arm")
            arm_bindings = bindings
            if arm.alternative is not None:
                if choice is None:
                    raise CheckError(
                        f"Match alternative {arm.alternative!r} needs a choice subject"
                    )
                alternative = next(
                    (
                        item
                        for item in choice.alternatives
                        if item.name == arm.alternative
                    ),
                    None,
                )
                if alternative is None:
                    raise CheckError(
                        f"Choice {choice.name!r} has no alternative "
                        f"{arm.alternative!r}; it has: "
                        f"{', '.join(item.name for item in choice.alternatives)}"
                    )
                if arm.alternative in seen_alternatives:
                    raise CheckError("Duplicate match alternative")
                if len(arm.bindings) != len(alternative.fields):
                    raise CheckError(
                        f"Alternative {arm.alternative!r} carries "
                        f"{len(alternative.fields)} values, so its case binds "
                        f"that many names, got {len(arm.bindings)}"
                    )
                if len(set(arm.bindings)) != len(arm.bindings):
                    raise CheckError("Match alternative binds a name twice")
                seen_alternatives.add(arm.alternative)
                arm_bindings = bindings.child()
                for field, binding in zip(alternative.fields, arm.bindings):
                    arm_bindings[binding] = field.type_name
                exhaustive = complete()
            else:
                if choice is not None and not (
                    optional and arm.pattern is not None and arm.pattern.value is None
                ):
                    raise CheckError(
                        f"Match on choice {choice.name!r} must name its "
                        "alternatives, not a literal"
                    )
                if arm.pattern is None:
                    exhaustive = True
                else:
                    pattern = arm.pattern.value
                    if optional and pattern is None:
                        # `case null`: the absent value of a `T?`.
                        pass
                    elif values is not None:
                        # An enum is matched by the text of its values.
                        if not isinstance(pattern, str) or pattern not in values:
                            raise CheckError(
                                f"Enum {element_type!r} has no value {pattern!r}; "
                                f"it has: {', '.join(values)}"
                            )
                    elif _literal_type(pattern) != element_type:
                        raise CheckError("Match pattern type differs from subject")
                    if pattern in seen:
                        raise CheckError("Duplicate match pattern")
                    seen.append(pattern)
                    exhaustive = complete()
            arm_type = _expression_type(
                arm.value,
                arm_bindings,
                program,
                step_name=step_name,
                expected_type=result_type,
            )
            merged = arm_type if result_type is None else unify(result_type, arm_type)
            if merged is None:
                raise CheckError("Match branches must have the same result type")
            result_type = merged
        if not exhaustive:
            if choice is not None:
                missing = [
                    alternative.name
                    for alternative in choice.alternatives
                    if alternative.name not in seen_alternatives
                ]
                if optional and not null_seen():
                    missing.append("null")
                choices = ", ".join(f"case {name}" for name in missing)
                raise CheckError(f"Non-exhaustive match: add {choices}")
            if optional and covered_parts():
                raise CheckError("Non-exhaustive match: add case null")
            raise CheckError("Non-exhaustive match: add a final case _")
        if result_type is None:
            raise CheckError("Non-exhaustive match: add a final case _")
        return result_type
    if isinstance(expression, EnumValueExpr):
        values = _enum_values(program, expression.enum_name) or ()
        if expression.value not in values:
            raise CheckError(
                f"Enum {expression.enum_name!r} has no value {expression.value!r}; "
                f"it has: {', '.join(values)}"
            )
        return expression.enum_name
    if isinstance(expression, LiteralExpr):
        return _literal_type(expression.value)
    if isinstance(expression, VariableExpr):
        value_type = bindings.get(expression.name)
        if value_type is None:
            choice, alternative = _choice_alternative(program, expression.name)
            if alternative is not None and not alternative.fields:
                return choice.name
            if alternative is not None:
                raise CheckError(
                    f"Choice alternative {expression.name!r} carries "
                    f"{len(alternative.fields)} values; write "
                    f"{expression.name}(...)"
                )
            outside = getattr(bindings, "outside", None)
            if outside is not None and expression.name in outside:
                raise CheckError(
                    f"Step {step_name!r}: a function written as a value sees only "
                    f"its parameters, not {expression.name!r} from around it. Pass "
                    f"it in as a parameter, or write a named fn here, which may "
                    f"use {expression.name!r}"
                )
            test_hint = ""
            if str(step_name).startswith("test "):
                test_hint = (
                    " In a test, run the workflow first and bind its result:"
                    " `r = my_workflow({...})`, then `expect r.text == ...`."
                    " A name binds once, so write one test for each input"
                )
            raise CheckError(
                f"Step {step_name!r} references unknown variable {expression.name!r}."
                f"{did_you_mean(expression.name, bindings)}{test_hint}"
            )
        return value_type
    if isinstance(expression, ModelVarExpr):
        return "ModelMetadata"
    if isinstance(expression, ToolVarExpr):
        return "ToolMetadata"
    # `break` and `continue` never produce a value, so they agree with
    # whatever the other branch of a choice yields.
    if isinstance(expression, (BreakExpr, ContinueExpr)):
        return NEVER
    if isinstance(expression, ReturnExpr):
        if bindings.returns is None:
            raise CheckError(f"Step {step_name!r} uses return outside a function body")
        returned_type = _expression_type(
            expression.value,
            bindings,
            program,
            step_name=step_name,
            expected_type=bindings.returns,
        )
        if not assignable(returned_type, bindings.returns):
            raise CheckError(
                f"Step {step_name!r} early return expects {bindings.returns!r}, "
                f"got {returned_type!r}"
            )
        return NEVER
    if isinstance(expression, RepeatExpr):
        count_type = _expression_type(
            expression.count, bindings, program, step_name=step_name
        )
        if count_type != "Number":
            raise CheckError(
                f"Step {step_name!r} repeat count expects 'Number', got {count_type!r}"
            )
        repeated = _expression_type(
            expression.body, bindings, program, step_name=step_name
        )
        return "Null" if repeated == NEVER else repeated
    if isinstance(expression, ForExpr):
        sequence_type = _expression_type(
            expression.sequence, bindings, program, step_name=step_name
        )
        if not sequence_type.endswith("[]") or signature(sequence_type):
            raise CheckError(
                f"Step {step_name!r} for loop requires an array, got {sequence_type!r}"
            )
        # The body sees the element in a child scope, so its binding cannot
        # widen or shadow the enclosing one.
        item_bindings = bindings.child()
        item_bindings[expression.item_name] = sequence_type[:-2]
        if expression.index_name is not None:
            item_bindings[expression.index_name] = "Number"
        if expression.condition is not None:
            condition_type = _expression_type(
                expression.condition, item_bindings, program, step_name=step_name
            )
            if condition_type != "Bool":
                raise CheckError(
                    f"Step {step_name!r} for loop where condition expects 'Bool', "
                    f"got {condition_type!r}"
                )
            item_bindings.prove_present(
                _proved_present(expression.condition, item_bindings)[0]
            )
        body_type = _expression_type(
            expression.body,
            item_bindings,
            program,
            step_name=step_name,
            expected_type=expected_type[:-2]
            if expected_type is not None and expected_type.endswith("[]")
            else None,
        )
        return "Null[]" if body_type == NEVER else f"{body_type}[]"
    if isinstance(expression, FailExpr):
        reason_type = _expression_type(
            expression.message, bindings, program, step_name=step_name
        )
        if reason_type != "Text":
            raise CheckError(
                f"Step {step_name!r} fail expects a Text reason, got {reason_type!r}"
            )
        # Like `return`, it never gives a value, so it agrees with whatever
        # the other branch of a choice yields.
        return NEVER
    if isinstance(expression, TryExpr):
        body_type = _expression_type(
            expression.body,
            bindings.child(),
            program,
            step_name=step_name,
            expected_type=expected_type,
        )
        if expression.fallback is None:
            return body_type
        rescue = bindings.child()
        if expression.error_name is not None:
            rescue[expression.error_name] = "Text"
        fallback_type = _expression_type(
            expression.fallback,
            rescue,
            program,
            step_name=step_name,
            expected_type=expected_type if body_type == NEVER else body_type,
        )
        if body_type == NEVER:
            return fallback_type
        if fallback_type not in (NEVER, body_type):
            raise CheckError(
                f"Step {step_name!r} try gives {body_type!r} but its otherwise "
                f"gives {fallback_type!r}; both must give the same type"
            )
        return body_type
    if isinstance(expression, FunctionExpr):
        function_bindings = _Env()
        function_bindings.outside = (
            bindings if isinstance(bindings, _Env) else _Env(bindings)
        )
        for parameter in expression.parameters:
            if parameter.name in function_bindings:
                raise CheckError(
                    f"Step {step_name!r} function has duplicate parameter "
                    f"{parameter.name!r}"
                )
            _validate_type_name(program, parameter.type_name)
            function_bindings[parameter.name] = parameter.type_name
        body_type = _expression_type(
            expression.body,
            function_bindings,
            program,
            step_name=step_name,
            expected_type=expression.output_type,
        )
        output_type = expression.output_type or body_type
        if output_type != body_type:
            raise CheckError(
                f"Step {step_name!r} function body returns {body_type!r}, "
                f"but declared output is {output_type!r}"
            )
        return function_type(
            tuple(Field(p.name, p.type_name) for p in expression.parameters),
            output_type,
        )
    if isinstance(expression, MethodCallExpr):
        # Methods are a closed built-in set, resolved from the receiver's type.
        receiver_type = _expression_type(
            expression.target, bindings, program, step_name=step_name
        )
        # Unless the receiver is a record that has a function of that name:
        # then the call is that function, with the record as `self`.
        owner = next(
            (
                record
                for record in program.records
                if record.name == receiver_type and expression.method in record.methods
            ),
            None,
        )
        if owner is not None:
            belonging = next(
                function
                for function in program.functions
                if function.name == method_function(owner.name, expression.method)
            )
            rest = resolve_unnamed(
                expression.arguments,
                [parameter.name for parameter in belonging.parameters[1:]],
            )
            return _expression_type(
                FunctionCallExpr(belonging.name, (("self", expression.target), *rest)),
                bindings,
                program,
                step_name=step_name,
            )
        shape = next(
            (item for item in program.shapes if item.name == receiver_type), None
        )
        if shape is not None:
            # A shape's function: the one of whichever record the value is.
            shape_method = next(
                (item for item in shape.methods if item.name == expression.method),
                None,
            )
            if shape_method is None:
                raise CheckError(
                    f"Step {step_name!r} shape {shape.name!r} has no function "
                    f"{expression.method!r}; it has: "
                    f"{', '.join(item.name for item in shape.methods)}"
                )
            rest = resolve_unnamed(
                expression.arguments,
                [parameter.name for parameter in shape_method.parameters],
            )
            _check_arguments(
                program,
                None,
                (("self", expression.target), *rest),
                bindings,
                step_name=step_name,
                expected_fields={
                    "self": shape.name,
                    **{p.name: p.type_name for p in shape_method.parameters},
                },
            )
            return shape_method.output_type
        if (
            isinstance(expression.target, VariableExpr)
            and expression.target.name in bindings.present
            and expression.method in ("exists", "value", "or")
        ):
            receiver_type += "?"
        field_type = next(
            (
                fields[expression.method]
                for fields in (
                    {field.name: field.type_name for field in record.fields}
                    for record in program.records
                    if record.name == receiver_type
                )
                if expression.method in fields
            ),
            None,
        )
        if field_type is not None:
            # `text` is a field, not a method, so the call is on the record: a
            # record's methods are its own `fn NAME(self)`. Naming the field and
            # the line that reads it saves the guess of which `.value` is missing.
            shown = (
                f"{expression.target.name}.{expression.method}"
                if isinstance(expression.target, VariableExpr)
                else "the field"
            )
            if field_type.endswith("?"):
                raise CheckError(
                    f"Step {step_name!r} unknown method: {expression.method!r} "
                    f"is a field of {receiver_type!r}, not a method; "
                    f"{expression.method!r} holds {field_type!r}, so write "
                    f"{shown}.value() to require it, "
                    f"{shown}.or(default: ...) for a fallback, or "
                    f"{shown}.exists() to test it"
                )
            raise CheckError(
                f"Step {step_name!r} unknown method: {expression.method!r} "
                f"is a field of {receiver_type!r}, not a method; read it as "
                f"{shown}"
            )
        try:
            method = resolve_method(receiver_type, expression.method)
        except MethodError as exc:
            raise CheckError(f"Step {step_name!r} unknown method: {exc}") from exc
        expected = dict(method_parameter_types(method, receiver_type))
        method_arguments = resolve_unnamed(expression.arguments, list(expected))
        supplied = [name for name, _ in method_arguments]
        if sorted(supplied) != sorted(expected):
            wanted = ", ".join(
                f"{name}: {'Text' if kind.startswith('$field') else kind}"
                for name, kind in expected.items()
            )
            hint = did_you_mean(supplied[0], expected) if supplied else ""
            raise CheckError(
                f"Step {step_name!r} method {expression.method!r} takes "
                f"({wanted}), got ({', '.join(supplied)}).{hint}"
            )
        for name, argument in method_arguments:
            if expected[name].startswith("$field"):
                _check_field_argument(
                    program,
                    argument,
                    receiver_type[:-2],
                    expected[name].split(":", 1)[1].split("|"),
                    step_name=step_name,
                    method=expression.method,
                )
                continue
            argument_type = _expression_type(
                argument,
                bindings,
                program,
                step_name=step_name,
                expected_type=expected[name],
            )
            if not assignable(argument_type, expected[name]):
                raise CheckError(
                    f"Step {step_name!r} method {expression.method!r} argument "
                    f"{name!r} expects {expected[name]!r}, got {argument_type!r}"
                )
        return method_return_type(method, receiver_type)
    if isinstance(expression, FieldExpr):
        base_type = _expression_type(
            expression.base, bindings, program, step_name=step_name
        )
        if base_type.endswith("[]"):
            raise CheckError(
                f"Step {step_name!r} cannot access field {expression.field_name!r} "
                f"on array type {base_type!r}"
            )
        if is_optional(base_type) or is_map(base_type):
            raise CheckError(
                f"Step {step_name!r} cannot access field {expression.field_name!r} "
                f"on {base_type!r}: {_absent_hint(base_type)}"
            )
        if any(shape.name == base_type for shape in program.shapes):
            raise CheckError(
                f"Step {step_name!r} cannot read field {expression.field_name!r} "
                f"of shape {base_type!r}; a shape has only its functions"
            )
        fields = _record_fields(program, base_type)
        field_type = fields.get(expression.field_name)
        if field_type is None:
            raise CheckError(
                f"Step {step_name!r} references unknown field "
                f"{expression.field_name!r} on {base_type!r}."
                f"{did_you_mean(expression.field_name, fields)}"
            )
        if _private_field(program, base_type, expression.field_name) and (
            _record_of(bindings) != base_type
        ):
            raise CheckError(
                f"Field {expression.field_name!r} of {base_type!r} is private: "
                f"only the functions of {base_type!r} may read or write it, as "
                f"`self.{expression.field_name}` inside one of them; anywhere "
                "else, call one of the record's functions"
            )
        return field_type
    if isinstance(expression, IndexExpr):
        base_type = _expression_type(
            expression.base, bindings, program, step_name=step_name
        )
        if not base_type.endswith("[]") or signature(base_type) is not None:
            raise CheckError(
                f"Step {step_name!r} cannot index non-array type {base_type!r}"
            )
        index_type = _expression_type(
            expression.index, bindings, program, step_name=step_name
        )
        if index_type != "Number":
            raise CheckError(
                f"Step {step_name!r} array index expects 'Number', got {index_type!r}"
            )
        return base_type[:-2]
    if isinstance(expression, ArrayExpr):
        if expected_type is None:
            # No type from the context: `var items = [1, 2, 3]`. The items
            # decide it when they agree. An empty literal, or items of
            # different types, stay ambiguous, so ask rather than guess.
            inferred: str | None = None
            for item in expression.items:
                item_type = _expression_type(
                    item, bindings, program, step_name=step_name
                )
                inferred = item_type if inferred is None else unify(inferred, item_type)
                if inferred is None:
                    break
            if inferred is None or inferred in (NEVER, "Null"):
                raise CheckError(
                    f"Step {step_name!r} cannot infer the type of an array literal; "
                    f"annotate the binding with an array type"
                )
            return f"{inferred}[]"
        if not expected_type.endswith("[]") or signature(expected_type) is not None:
            raise CheckError(
                f"Step {step_name!r} array literal requires an array-typed field"
            )
        element_type = expected_type[:-2]
        for item in expression.items:
            actual_type = _expression_type(
                item,
                bindings,
                program,
                step_name=step_name,
                expected_type=element_type,
            )
            if not assignable(actual_type, element_type):
                raise CheckError(
                    f"Step {step_name!r} array item expects {element_type!r}, "
                    f"got {actual_type!r}"
                )
        return expected_type
    if isinstance(expression, RecordExpr) and expression.base is not None:
        # `{..task, done: true}`: the type is the base's own, so nothing has
        # to be inferred, and only the fields named are checked.
        base_type = _expression_type(
            expression.base, bindings, program, step_name=step_name
        )
        if base_type not in {record.name for record in program.records}:
            raise CheckError(
                f"Step {step_name!r} record update needs a record after '..', "
                f"got {base_type!r}"
            )
        known_fields = _record_fields(program, base_type)
        changed = [name for name, _ in expression.fields]
        if len(changed) != len(set(changed)):
            raise CheckError(
                f"Step {step_name!r} record update names a field more than once"
            )
        for name, value in expression.fields:
            if name not in known_fields:
                raise CheckError(
                    f"Step {step_name!r} record update names {name!r}, which is "
                    f"not a field of {base_type!r}."
                    f"{did_you_mean(name, known_fields)}"
                )
            given = _expression_type(
                value,
                bindings,
                program,
                step_name=step_name,
                expected_type=known_fields[name],
            )
            if not assignable(given, known_fields[name]):
                raise CheckError(
                    f"Step {step_name!r} record update field {name!r} expects "
                    f"{known_fields[name]!r}, got {given!r}"
                )
        return base_type
    if isinstance(expression, RecordExpr):
        if expected_type is None:
            # No type from the context: `draft = {text: "hi"}`. The field
            # names decide it when they name exactly one record's fields. No
            # record, or two records alike, stay ambiguous, so ask rather
            # than guess — and when one record is a single name away, say
            # which record and which name.
            written = {name for name, _ in expression.fields}
            matches = [
                record.name
                for record in program.records
                if {field.name for field in record.fields} == written
            ]
            if len(matches) != 1:
                near = _one_name_off(program, written)
                if near is not None:
                    named, stray = near
                    raise CheckError(
                        f"Step {step_name!r} cannot infer the type of a record "
                        f"literal; the closest record, {named!r}, has no field "
                        f"{stray!r}."
                        f"{did_you_mean(stray, _record_fields(program, named))}"
                    )
                raise CheckError(
                    f"Step {step_name!r} cannot infer the type of a record literal; "
                    f"annotate the binding with a record type"
                )
            expected_type = matches[0]
        if is_map(expected_type):
            keys = [name for name, _ in expression.fields]
            if len(keys) != len(set(keys)):
                raise CheckError(
                    f"Step {step_name!r} has duplicate record literal fields"
                )
            value_type = expected_type[:-2]
            for name, value in expression.fields:
                actual_type = _expression_type(
                    value,
                    bindings,
                    program,
                    step_name=step_name,
                    expected_type=value_type,
                )
                if not assignable(actual_type, value_type):
                    raise CheckError(
                        f"Step {step_name!r} record field {name!r} expects "
                        f"{value_type!r}, got {actual_type!r}"
                        f"{optional_hint(value_type, actual_type)}"
                    )
            return expected_type
        if expected_type.endswith(("[]", "{}")):
            raise CheckError(
                f"Step {step_name!r} record literal requires a record-typed field"
            )
        names = [name for name, _ in expression.fields]
        if any(shape.name == expected_type for shape in program.shapes):
            expected_type = _record_of_shape(
                program, expected_type, names, step_name=step_name
            )
        fields = _record_fields(program, expected_type)
        if len(names) != len(set(names)):
            raise CheckError(f"Step {step_name!r} has duplicate record literal fields")
        unknown = set(names) - set(fields)
        if unknown:
            raise CheckError(
                f"Step {step_name!r} has unknown record fields {sorted(unknown)!r}."
                f"{did_you_mean(sorted(unknown)[0], fields)}"
            )
        missing = set(fields) - set(names)  # type: ignore[assignment]
        if missing:
            raise CheckError(
                f"Step {step_name!r} is missing record fields {sorted(missing)!r}"
                f"{_defaults_hint(program, expected_type, missing)}"
            )
        for name, value in expression.fields:
            actual_type = _expression_type(
                value,
                bindings,
                program,
                step_name=step_name,
                expected_type=fields[name],
            )
            if not assignable(actual_type, fields[name]):
                raise CheckError(
                    f"Step {step_name!r} record field {name!r} expects "
                    f"{fields[name]!r}, got {actual_type!r}"
                    f"{optional_hint(fields[name], actual_type)}"
                )
        return expected_type
    if isinstance(expression, UnaryExpr):
        operand_type = _expression_type(
            expression.operand, bindings, program, step_name=step_name
        )
        required = "Bool" if expression.operator == "not" else "Number"
        if operand_type != required:
            raise CheckError(
                f"Step {step_name!r} operator {expression.operator!r} expects "
                f"{required!r}, got {operand_type!r}"
            )
        return required
    if isinstance(expression, BinaryExpr):
        left_type = _expression_type(
            expression.left, bindings, program, step_name=step_name
        )
        # The right side of `and` runs only when the left is true, and of `or`
        # only when it is false, so what the left proves holds on the right:
        # `n.exists() and n > 0`.
        right_bindings = bindings
        if expression.operator in ("and", "or"):
            when_true, when_false = _proved_present(expression.left, bindings)
            proved = when_true if expression.operator == "and" else when_false
            if proved:
                right_bindings = bindings.narrowed(proved)
        right_type = _expression_type(
            expression.right,
            right_bindings,
            program,
            step_name=step_name,
            expected_type=left_type,
        )
        operator = expression.operator
        if operator == "+":
            # An enum's value is text, and may be joined to text.
            if _enum_values(program, left_type) is not None and right_type == "Text":
                left_type = "Text"
            if _enum_values(program, right_type) is not None and left_type == "Text":
                right_type = "Text"
        if operator in {"+", "-", "*", "/", "%", "<", "<=", ">", ">="}:
            if left_type == "Number" and right_type == "Number":
                return "Bool" if operator in {"<", "<=", ">", ">="} else "Number"
            if left_type == "Text" and right_type == "Text" and operator == "+":
                return "Text"
            if left_type == "Text" and right_type == "Number" and operator == "+":
                return "Text"
            raise CheckError(
                f"Step {step_name!r} operator {operator!r} expects "
                f"Number operands, got {left_type!r} and {right_type!r}"
                f"{optional_hint('Number', left_type, right_type)}"
            )
        if operator in {"and", "or"}:
            if left_type != "Bool" or right_type != "Bool":
                raise CheckError(
                    f"Step {step_name!r} operator {operator!r} expects Bool "
                    f"operands, got {left_type!r} and {right_type!r}"
                )
            return "Bool"
        if operator in {"==", "!="}:
            if unify(left_type, right_type) is None:
                raise CheckError(
                    f"Step {step_name!r} operator {operator!r} requires matching "
                    f"types, got {left_type!r} and {right_type!r}"
                )
            return "Bool"
        raise CheckError(f"Step {step_name!r} has unknown operator {operator!r}")
    if isinstance(expression, ConditionalExpr):
        condition_type = _expression_type(
            expression.condition, bindings, program, step_name=step_name
        )
        if condition_type != "Bool":
            raise CheckError(
                f"Step {step_name!r} condition expects 'Bool', got {condition_type!r}"
            )
        present_if_true, present_if_false = _proved_present(
            expression.condition, bindings
        )
        true_type = _expression_type(
            expression.when_true,
            bindings.narrowed(present_if_true) if present_if_true else bindings,
            program,
            step_name=step_name,
            expected_type=expected_type,
        )
        false_type = _expression_type(
            expression.when_false,
            bindings.narrowed(present_if_false) if present_if_false else bindings,
            program,
            step_name=step_name,
            expected_type=expected_type or true_type,
        )
        branch_type = unify(true_type, false_type)
        if branch_type is None:
            raise CheckError(
                f"Step {step_name!r} conditional branches differ: "
                f"{true_type!r} and {false_type!r}"
            )
        return branch_type
    if isinstance(expression, FunctionRefExpr):
        function = _index(program)["functions"].get(expression.function_name)
        if function is None:
            raise CheckError(f"Unknown function reference {expression.function_name!r}")
        _check_arguments(
            program,
            None,
            expression.captures,
            bindings,
            step_name=step_name,
            expected_fields={
                p.name: p.type_name
                for p in function.parameters
                if p.name.startswith("$capture:")
            },
        )
        return public_type(function)
    if isinstance(expression, FunctionCallExpr):
        if expression.function_name in bindings:
            function_signature = signature(bindings[expression.function_name])
            if function_signature is None:
                raise CheckError(
                    f"{expression.function_name!r} is not a function value"
                )
            parameters, output = function_signature
            _check_arguments(
                program,
                None,
                resolve_for_value(expression.arguments, [p.name for p in parameters]),
                bindings,
                step_name=step_name,
                expected_fields={p.name: p.type_name for p in parameters},
            )
            return output
        choice, alternative = _choice_alternative(program, expression.function_name)
        if alternative is not None:
            arguments = resolve_unnamed(
                expression.arguments,
                [field.name for field in alternative.fields],
            )
            _check_arguments(
                program,
                None,
                arguments,
                bindings,
                step_name=step_name,
                expected_fields={
                    field.name: field.type_name for field in alternative.fields
                },
            )
            return choice.name
        function = _index(program)["functions"].get(expression.function_name)
        if function is None:
            raise CheckError(
                f"Step {step_name!r} uses unknown function {expression.function_name!r}"
            )
        _check_arguments(
            program,
            None,
            expression.arguments,
            bindings,
            step_name=step_name,
            expected_fields={
                field.name: field.type_name for field in function.parameters
            },
        )
        return function.output_type
    raise CheckError(f"Step {step_name!r} contains an unsupported expression")


def _check_arguments(
    program: Program,
    tool_input: str | None,
    arguments: tuple[tuple[str, object], ...],
    bindings: _Env,
    *,
    step_name: str,
    expected_fields: dict[str, str] | None = None,
) -> None:
    argument_names = [name for name, _ in arguments]
    if "" in argument_names:
        raise CheckError(f"Step {step_name!r} argument needs a name; write name: value")
    if len(argument_names) != len(set(argument_names)):
        raise CheckError(f"Step {step_name!r} has duplicate tool arguments")
    expected = (
        expected_fields
        if expected_fields is not None
        else ({} if tool_input is None else _record_fields(program, tool_input))
    )
    provided = set(argument_names)
    if "" in provided:
        raise CheckError(f"Step {step_name!r} argument needs a name; write name: value")
    unknown = provided - set(expected)
    if unknown:
        raise CheckError(
            f"Step {step_name!r} has unknown tool arguments {sorted(unknown)!r}."
            f"{did_you_mean(sorted(unknown)[0], expected)}"
        )
    missing = set(expected) - provided
    if missing:
        raise CheckError(
            f"Step {step_name!r} is missing tool arguments {sorted(missing)!r}"
        )
    for name, expression in arguments:
        actual_type = _expression_type(
            expression,
            bindings,
            program,
            step_name=step_name,
            expected_type=expected[name],
        )
        expected_type = expected[name]
        if not assignable(actual_type, expected_type):
            raise CheckError(
                f"Step {step_name!r} argument {name!r} expects {expected_type!r}, "
                f"got {actual_type!r}"
            )


def _check_learn(program: Program, step: Step, bindings: _Env) -> None:
    """`learn` keeps a model's answers; only a model step has them."""

    asked = (
        next((m for m in program.models if m.name == step.call.model_name), None)
        if isinstance(step.call, ModelCall) and not step.branches
        else None
    )
    if asked is None:
        raise CheckError(
            f"Step {step.name!r} cannot learn: only a model step "
            "(use_model or a thinking step) has answers to keep"
        )
    if asked.evidence is not None:
        raise CheckError(
            f"Step {step.name!r} cannot learn: an answer given again from what "
            "was learned has no quotes from the new text to check"
        )
    if step.learn_by is not None:
        known_by = _expression_type(
            step.learn_by, _Env(bindings), program, step_name=step.name
        )
        if known_by != "Text":
            raise CheckError(
                f"Step {step.name!r} learns by {known_by!r}; what a question is "
                "known by must be Text"
            )


def _check_fallbacks(program: Program) -> None:
    """Check what a step's `otherwise` may not be.

    Neither the step's own call nor its fallback may be a tool that changes
    the outside world: after such a call fails, whether it happened is not
    known, so quietly doing something else instead would hide that.

    The calls themselves are checked where every step's call is checked,
    with the names in scope at the step, so each of them costs one check.
    """

    tools = {tool.name: tool for tool in program.tools}
    for workflow in program.workflows:
        for step in workflow.steps:
            if step.fallback is None:
                continue
            for call in (step.call, step.fallback):
                tool = tools.get(call.tool_name) if isinstance(call, ToolCall) else None
                if tool is not None and tool.access == "execute":
                    raise CheckError(
                        f"Step {step.name!r} cannot use otherwise with execute "
                        f"tool {tool.name!r}: a failed action may still have happened"
                    )


def _plan_check_fits(program: Program, agent: AgentDecl) -> bool:
    """Whether an agent's `check` has the shape a plan check must have.

    The check is an ordinary function of the program. It is given the
    request and every file the plan would write, and gives back what is
    wrong, one sentence each: `fn NAME(request: Text, files: R[]) -> Text[]`
    where R is a record with exactly the fields of `PLAN_FILE_FIELDS`.
    """

    function = _index(program)["functions"].get(agent.check)
    if function is None:
        return False
    if len(function.parameters) != 2 or function.output_type != "Text[]":
        return False
    first, second = function.parameters
    if first.type_name != "Text" or not second.type_name.endswith("[]"):
        return False
    record = _index(program)["records"].get(second.type_name[:-2])
    return (
        record is not None
        and {field.name: field.type_name for field in record.fields} == PLAN_FILE_FIELDS
    )


def _check_verify(program: Program) -> None:
    """Check `verify` by checking the program in which the check is a step.

    A verified step is valid when the program is valid with the check
    written as an ordinary step straight after it, where the answer is in
    scope under the step's own name. The check must be a function that
    returns Text, and only a model's answer can be checked this way.
    """

    functions = {function.name: function for function in program.functions}
    workflows = []
    for workflow in program.workflows:
        steps: list[Step] = []
        for index, step in enumerate(workflow.steps):
            if step.verify is None:
                steps.append(step)
                continue
            if not isinstance(step.call, ModelCall):
                raise CheckError(
                    f"Step {step.name!r} cannot verify: only a model step "
                    "(use_model or a thinking step) gives an answer to check"
                )
            if step.branches:
                raise CheckError(
                    f"Step {step.name!r} cannot verify: a match step makes "
                    "one of several calls"
                )
            checker = (
                functions.get(step.verify.function_name)
                if isinstance(step.verify, FunctionCall)
                else None
            )
            if checker is None:
                raise CheckError(
                    f"Step {step.name!r} cannot verify: the check must be a "
                    "function declared in the program"
                )
            if checker.output_type != "Text":
                raise CheckError(
                    f"Step {step.name!r} cannot verify: function "
                    f"{checker.name!r} must return Text, the reason the answer "
                    f'is refused or "" when it is fine, but returns '
                    f"{checker.output_type!r}"
                )
            plain = replace(step, verify=None)
            steps.append(plain)
            check_name = f"{step.name}__verified"
            steps.append(Step(check_name, step.verify, check_name, None, check_name))
            if index == len(workflow.steps) - 1:
                # The workflow's value is its last step's. Put the answer
                # back in that place so the workflow's own type still holds.
                again = f"{step.name}__answer"
                steps.append(
                    replace(
                        plain,
                        name=again,
                        binding_name=again,
                        return_name=again,
                        fallback=None,
                        retries=0,
                        votes=0,
                    )
                )
        workflows.append(replace(workflow, steps=tuple(steps)))
    check(replace(program, workflows=workflows))


def _other_calls(step: Step) -> tuple[Any, ...]:
    """The calls a step can make besides its own: its other branches, and
    the call it falls back to when its own fails."""

    others = [call for _, call in step.branches if call != step.call]
    if step.fallback is not None:
        others.append(step.fallback)
    return tuple(others)


def _loop_bindings(
    program: Program, step: Step, outer: _Env, **declared: Any
) -> _Env:
    """The names a `for` step's call sees: everything before the step, the
    item, and the step's own name holding the results of earlier passes."""

    over_type = _expression_type(step.each_over, _Env(outer), program, step_name=step.name)
    if not over_type.endswith("[]"):
        raise CheckError(
            f"Step {step.name!r} loops over {over_type!r}; a `for` step goes "
            "through a list, so give it one, as `for s in plan.steps limit 4`"
        )
    if step.each_limit == 0:
        raise CheckError(
            f"Step {step.name!r} needs a bound: write `{step.name} = for "
            f"{step.each_item} in ... limit N {{ ... }}`, N from 1 through 1000, "
            "the most passes it may make"
        )
    if not 1 <= step.each_limit <= 1000:
        raise CheckError(
            f"Step {step.name!r} limit must be 1 through 1000, got "
            f"{step.each_limit}"
        )
    item = step.each_item or ""
    if item in outer or item == step.binding_name:
        raise CheckError(
            f"Step {step.name!r} names its item {item!r}, which is already a "
            "name here; choose another name for the item"
        )
    inner = _Env(outer)
    inner[item] = over_type[:-2]
    outputs = {
        _call_signature(step, call, bindings=inner, **declared)[1]
        for call in ([branch for _, branch in step.branches] or [step.call])
    }
    if len(outputs) == 1:
        # Inside, the step's name holds what the passes before gave.
        inner[step.binding_name] = f"{outputs.pop()}[]"
    return inner


def _call_it_hint(workflow: Any) -> str:
    """What to write when a step names a workflow or a `step` as if it were
    a function: those are made with `call`."""

    if workflow is None:
        return ""
    kind = "step" if workflow.remembered else "workflow"
    return f"; {workflow.name!r} is a {kind}, so make it with `call {workflow.name}(...)`"


def _call_signature(
    step: Step,
    call: Any,
    *,
    workflow: Any,
    bindings: _Env,
    workflows: dict[str, Any],
    functions: dict[str, Any],
    tools: dict[str, Any],
    agents: dict[str, Any],
    models: dict[str, Any],
) -> tuple[str | None, str, dict[str, str] | None]:
    """What a step call takes and gives: its input record, type, and fields.

    A match step makes one of several calls, so this is asked of each of
    them: the step's own call and every branch's.
    """

    expected_fields: dict[str, str] | None = None
    if isinstance(call, WorkflowCall):
        child = workflows[call.workflow_name]
        call_input, call_output = None, child.output_type
        expected_fields = {field.name: field.type_name for field in child.parameters}
        if child.approval_required and not workflow.approval_required:
            raise CheckError(
                f"Workflow {workflow.name!r} must require approval for {child.name!r}"
            )
    elif isinstance(call, FunctionCall):
        if call.function_name in bindings:
            function_signature = signature(bindings[call.function_name])
            if function_signature is None:
                raise CheckError(f"{call.function_name!r} is not a function value")
            parameters, call_output = function_signature
            call_input = None
            expected_fields = {p.name: p.type_name for p in parameters}
        else:
            called_function = functions.get(call.function_name)
            if called_function is None:
                hint = _call_it_hint(workflows.get(call.function_name))
                raise CheckError(
                    f"Step {step.name!r} uses unknown function "
                    f"{call.function_name!r}{hint}"
                )
            call_input, call_output = None, called_function.output_type
            expected_fields = {
                field.name: field.type_name for field in called_function.parameters
            }
    elif isinstance(call, AgentCall):
        asked_agent = agents.get(call.agent_name)
        if asked_agent is None or asked_agent.model is None:
            raise CheckError(f"Step {step.name!r} requires a known agent with a model")
        asked_model = models[asked_agent.model]
        call_input, call_output = asked_model.input, asked_model.output
    elif isinstance(call, ModelCall):
        resolved_model = models.get(call.model_name)
        if resolved_model is None:
            raise CheckError(
                f"Step {step.name!r} uses unknown model {call.model_name!r}"
            )
        call_input, call_output = resolved_model.input, resolved_model.output
    else:
        workflow_agent = agents.get(call.agent_name)
        if workflow_agent is None:
            raise CheckError(
                f"Step {step.name!r} uses unknown agent {call.agent_name!r}"
            )
        workflow_tool = tools.get(call.tool_name)
        if workflow_tool is None:
            raise CheckError(f"Step {step.name!r} uses unknown tool {call.tool_name!r}")
        if call.tool_name not in workflow_agent.can:
            raise CheckError(
                f"Capability violation: agent {workflow_agent.name!r} cannot use "
                f"tool {workflow_tool.name!r}"
            )
        if workflow_tool.access == "execute" and not workflow.approval_required:
            raise CheckError(
                f"Workflow {workflow.name!r} needs approval before execute tool "
                f"{workflow_tool.name!r}"
            )
        call_input, call_output = workflow_tool.input, workflow_tool.output
    return call_input, call_output, expected_fields


def _check_branches(program: Program) -> None:
    """Check what a `match` step's branches must agree on.

    Every branch must produce the same type, the last one must be `case _`
    so that some call is always made, and no value may be listed twice. A
    branch may not be a tool that changes the world: which call a step makes
    is decided as the workflow runs, after any approval of the plan.

    The calls themselves are checked where every step's call is checked,
    with the names in scope at the step, so each of them costs one check.
    """

    tools = {tool.name: tool for tool in program.tools}
    for workflow in program.workflows:
        for step in workflow.steps:
            if not step.branches:
                continue
            if step.finishes:
                _check_finishes(workflow, step)
            patterns = [pattern for pattern, _ in step.branches]
            # A match on an enum that names every value needs no `case _`;
            # that is checked with the subject's type.
            if None in patterns[:-1]:
                raise CheckError(
                    f"Step {step.name!r} match must end with exactly one `case _`"
                )
            seen = [
                (type(pattern), pattern) for pattern in patterns if pattern is not None
            ]
            if len(seen) != len(set(seen)):
                raise CheckError(f"Step {step.name!r} match lists a value twice")
            outputs = set()
            for index, (_, call) in enumerate(step.branches):
                tool = tools.get(call.tool_name) if isinstance(call, ToolCall) else None
                if tool is not None and tool.access == "execute":
                    raise CheckError(
                        f"Step {step.name!r} match cannot choose execute tool "
                        f"{tool.name!r}"
                    )
                if index in step.finishes:
                    finished = _call_output(program, call)
                    if finished is not None and finished != workflow.output_type:
                        raise CheckError(
                            f"Step {step.name!r} finishes workflow "
                            f"{workflow.name!r} with {finished!r}, but it returns "
                            f"{workflow.output_type!r}; `finish` gives what the "
                            "workflow returns, so make that call give a "
                            f"{workflow.output_type!r}"
                        )
                    continue
                outputs.add(_call_output(program, call))
            outputs.discard(None)
            if len(outputs) > 1:
                raise CheckError(
                    f"Step {step.name!r} match branches return different "
                    f"types: {', '.join(sorted(map(str, outputs)))}"
                )


def _check_finishes(workflow: WorkflowDecl, step: Step) -> None:
    """Where `finish` may be written: in a branch of an `if` or `match` step
    that also has a branch which does not finish, outside a `for` step. (A
    branching step is never in `parallel`; that is refused already.)"""

    if len(step.finishes) == len(step.branches):
        raise CheckError(
            f"Step {step.name!r} finishes workflow {workflow.name!r} whichever "
            "branch is taken; make it the last step and drop `finish`, or give "
            "it a branch that goes on"
        )
    if step.each_item is not None:
        raise CheckError(
            f"Step {step.name!r} cannot finish workflow {workflow.name!r} from "
            "inside a `for` step; let the `for` step make its passes, then "
            "decide in an `if` step after it"
        )


#: Names a record's own function may not take, because a map already
#: answers to them and a record and a map look alike when a program runs.
_MAP_METHODS = ("get", "has", "set", "remove", "keys", "values", "length")


def _default_kind(value: Any) -> str:
    """What a default written out is: Text, Number, Bool, Null, or a list."""

    if isinstance(value, ArrayExpr):
        return "[]"
    if isinstance(value, UnaryExpr):
        return "Number"
    held = value.value
    if held is None:
        return "Null"
    if isinstance(held, bool):
        return "Bool"
    return "Text" if isinstance(held, str) else "Number"


def _default_fits(kind: str, type_name: str) -> bool:
    plain = type_name[:-1] if type_name.endswith("?") else type_name
    if kind == "Null":
        return type_name.endswith("?")
    if kind == "[]":
        return plain.endswith("[]")
    return plain == kind


def _check_defaults(program: Program) -> None:
    """A default must be a value of the type it stands for."""

    owners = [
        (f"Record {record.name!r} field", record.fields) for record in program.records
    ] + [
        (f"Function {function.name!r} parameter", function.parameters)
        for function in program.functions
        if not any(function.name == record.name for record in program.records)
    ]
    for owner, items in owners:
        for item in items:
            if item.default_value is None:
                continue
            kind = _default_kind(item.default_value)
            if not _default_fits(kind, item.type_name):
                said = "an empty list" if kind == "[]" else repr(kind)
                raise CheckError(
                    f"{owner} {item.name!r} is {item.type_name!r}, so its "
                    f"default cannot be {said}"
                )


def _check_record_methods(program: Program) -> None:
    problem = borrow_problem(program)
    if problem is not None:
        name, method, owner, why = problem
        raise CheckError(f"Record {name!r} cannot borrow {method!r} from {owner!r}: {why}")
    functions = {function.name: function for function in program.functions}
    shapes: dict[tuple[str, frozenset[str]], str] = {}
    for record in program.records:
        fields = {field.name for field in record.fields}
        for method in record.methods:
            if record.methods.count(method) > 1:
                raise CheckError(
                    f"Record {record.name!r} method {method!r} is declared "
                    "more than once"
                )
            if method in fields:
                raise CheckError(
                    f"Record {record.name!r} method {method!r} has the same "
                    "name as one of its fields"
                )
            if method in _MAP_METHODS:
                raise CheckError(
                    f"Record {record.name!r} method {method!r} cannot use that "
                    f"name; these belong to maps: {', '.join(_MAP_METHODS)}"
                )
            # A record is told apart by its fields when a program runs, so
            # two records with the same fields cannot both answer to a name.
            key = (method, frozenset(fields))
            # A function both borrowed from one record is the same function.
            if key in shapes and first_owner(functions, shapes[key], method) != first_owner(functions, record.name, method):
                raise CheckError(
                    f"Record {record.name!r} method {method!r} is also on "
                    f"{shapes[key]!r}, which has exactly the same fields; "
                    "give one of the methods another name"
                )
            shapes[key] = record.name


def _names_used(value: Any) -> set[str]:
    """Every variable an expression mentions."""

    if isinstance(value, VariableExpr):
        return {value.name}
    if isinstance(value, (list, tuple)):
        return set().union(*(_names_used(item) for item in value)) if value else set()
    if is_dataclass(value) and not isinstance(value, type):
        found: set[str] = set()
        for item in fields(value):
            found |= _names_used(getattr(value, item.name))
        return found
    return set()


def _check_parallel(program: Program) -> None:
    """Steps written in one `parallel` block must be able to run apart."""

    tools = {tool.name: tool for tool in program.tools}
    for workflow in program.workflows:
        blocks: dict[int, list[Step]] = {}
        for step in workflow.steps:
            if step.group:
                blocks.setdefault(step.group, []).append(step)
        for members in blocks.values():
            names = {member.binding_name for member in members}
            for member in members:
                reason = ""
                call = member.call
                if member.each_item is not None:
                    reason = "a `for` step makes its passes one after another"
                elif member.branches:
                    reason = "a match step chooses its call as the workflow runs"
                elif isinstance(call, WorkflowCall):
                    reason = "it calls a workflow"
                elif isinstance(call, AgentCall):
                    reason = "it asks an agent, which chooses its own tools"
                elif isinstance(call, ToolCall):
                    tool = tools.get(call.tool_name)
                    if tool is not None and tool.access == "execute":
                        reason = "it changes something, and changes happen in order"
                    elif tool is not None and tool.source.startswith(
                        ("memory:", "board:")
                    ):
                        reason = "memory and boards are read and written in order"
                if reason:
                    raise CheckError(
                        f"Step {member.name!r} cannot run in parallel: {reason}"
                    )
                used = _names_used((call, member.verify, member.fallback)) & (
                    names - {member.binding_name}
                )
                if used:
                    raise CheckError(
                        f"Step {member.name!r} cannot run in parallel: it uses "
                        f"{sorted(used)[0]!r}, which is worked out in the same "
                        "parallel block"
                    )


_MADE_NAME_RE = re.compile(
    r"(?:Step |Function )?'(?:function )?([A-Za-z_]\w*)\$([A-Za-z_]\w*)\$(otherwise|case(\d+))'"
)


def plain_names(message: str) -> str:
    """A message with the names Kosika made up put back into the writer's words.

    A value written where a call belongs is kept as a function whose name
    joins the workflow, the step and where it stood. Nobody wrote that name,
    so an error about it is said in terms of the step.
    """

    def said(found: "re.Match[str]") -> str:
        where = (
            "after `otherwise`"
            if found.group(3) == "otherwise"
            else f"in case {found.group(4)}"
        )
        return (
            f"Step {found.group(2)!r} in workflow {found.group(1)!r}: the value {where}"
        )

    return _MADE_NAME_RE.sub(said, message)


#: Programs already found sound, by identity, with the shapes they set. A
#: program is never changed once made, so one that passed passes again;
#: checking it again on every run is what made a short request slow.
_CHECKED: dict[int, tuple[weakref.ref[Program], dict[str, frozenset[str]]]] = {}


def check(program: Program) -> None:
    """Check a program, saying any fault in the words its writer used."""

    known = _CHECKED.get(id(program))
    if known is not None and known[0]() is program:
        SHAPES.set(known[1])
        return
    try:
        _check(program)
    except CheckError as exc:
        plain = plain_names(str(exc))
        if plain == str(exc):
            raise
        raise CheckError(plain) from exc
    key = id(program)
    _CHECKED[key] = (
        weakref.ref(program, lambda _ref: _CHECKED.pop(key, None)),
        SHAPES.get(),
    )


def _check(program: Program) -> None:
    for workflow in program.workflows:
        # What a value step may name: the inputs and the earlier steps whose
        # type is known.
        seen = {field.name: field.type_name for field in workflow.parameters}
        for step in workflow.steps:
            if (
                isinstance(step.call, FunctionCall)
                and step.call.function_name == VALUE_CALL
                and not step.branches
            ):
                # Left as a value, its type could not be told. A fault in the
                # value itself, as `n + "x"`, is the one to report.
                try:
                    _expression_type(
                        step.call.arguments[0][1],
                        _Env(dict(seen)),
                        program,
                        step_name=step.name,
                    )
                except CheckError as fault:
                    if "cannot infer" in str(fault):
                        pass
                    elif "unknown variable" not in str(fault) or not any(
                        f"unknown variable {earlier.name!r}" in str(fault)
                        for earlier in workflow.steps
                    ):
                        raise
            else:
                found = step.binding_type or _call_output(program, step.call)
                if found is not None:
                    seen[step.name] = found
            calls = [step.call, step.fallback, *(c for _, c in step.branches)]
            # Only a value with no call beside it is reported here. Beside a
            # call that is itself wrong, that call's own fault is the one to
            # report, and it is found below.
            if all(
                call is None
                or (isinstance(call, FunctionCall) and call.function_name == VALUE_CALL)
                for call in calls
            ):
                raise CheckError(
                    f"Step {step.name!r} is a value whose type cannot be told; "
                    f"write it out, as `{step.name}: Type = ...`, or check the "
                    "names it uses are earlier steps or the workflow's inputs"
                )
    _check_enums(program)
    _check_choices(program)
    _check_shapes(program)
    _check_defaults(program)
    _check_record_methods(program)
    _check_parallel(program)
    if any(
        isinstance(step.call, ThinkCall)
        for workflow in program.workflows
        for step in workflow.steps
    ):
        raise CheckError("Unlowered thinking steps: use lower_thinking(program)")
    for workflow in program.workflows:
        kinds = [kind for kind, _ in workflow.budget]
        for kind, amount in workflow.budget:
            label = kind.replace("_", " ")
            if kinds.count(kind) > 1:
                raise CheckError(
                    f"Workflow {workflow.name!r} budget names {label} more than once"
                )
            whole = type(amount) is int and 1 <= amount <= 1_000_000
            if kind == "seconds":
                whole = type(amount) in (int, float) and 0 < amount <= 86_400
            if kind == "tokens":
                whole = type(amount) is int and 1 <= amount <= 100_000_000
            if not whole:
                raise CheckError(
                    f"Workflow {workflow.name!r} budget for {label} is out of "
                    f"range, got {amount}"
                )
        for step in workflow.steps:
            if step.votes:
                asked = (
                    _index(program)["models"].get(step.call.model_name)
                    if isinstance(step.call, ModelCall)
                    else None
                )
                if asked is None:
                    raise CheckError(
                        f"Step {step.name!r} cannot vote: only a model step "
                        "(use_model or a thinking step) can be asked several times"
                    )
                if asked.verb == "summarize":
                    raise CheckError(
                        f"Step {step.name!r} cannot vote: two summaries are "
                        "never word for word the same, so they cannot agree"
                    )
                if step.votes not in (3, 5, 7, 9):
                    raise CheckError(
                        f"Step {step.name!r} cannot vote: the count must be "
                        f"3, 5, 7, or 9, got {step.votes}"
                    )
            if step.escalate is not None:
                if not isinstance(step.call, ModelCall) or step.branches:
                    raise CheckError(
                        f"Step {step.name!r} cannot escalate: only a model step "
                        "(use_model or a thinking step) can be asked of "
                        "another model"
                    )
                if step.votes:
                    raise CheckError(
                        f"Step {step.name!r} cannot escalate: a voting step "
                        "already asks more than once; name its models with using"
                    )
                stronger = _index(program)["models"].get(step.escalate)
                if stronger is None or stronger.provider is not None:
                    raise CheckError(
                        f"Step {step.name!r} cannot escalate: {step.escalate!r} "
                        "is not a model declared in the program"
                    )
                if step.escalate == step.call.model_name:
                    raise CheckError(
                        f"Step {step.name!r} cannot escalate: {step.escalate!r} "
                        "is the model it already asks"
                    )
            if step.retries == 0:
                continue
            if not isinstance(step.call, ModelCall):
                raise CheckError(
                    f"Step {step.name!r} cannot retry: only a model step "
                    "(use_model or a thinking step) can be asked again"
                )
            if not 1 <= step.retries <= 5:
                raise CheckError(
                    f"Step {step.name!r} cannot retry: the count must be "
                    f"from 1 to 5, got {step.retries}"
                )
    if any(step.verify for workflow in program.workflows for step in workflow.steps):
        _check_verify(program)
        return
    if any(
        any(call != step.call for _, call in step.branches)
        for workflow in program.workflows
        for step in workflow.steps
    ):
        # What the branches must agree on is checked here; each branch's
        # own call is checked below, where every step's call is checked.
        _check_branches(program)
    if any(
        step.fallback is not None
        for workflow in program.workflows
        for step in workflow.steps
    ):
        # What the fallback must agree with is checked here; the call itself
        # is checked below, where every step's call is checked.
        _check_fallbacks(program)
    if any(function.nested for function in program.functions):
        raise CheckError(
            "Unlowered nested functions: use lower_nested_functions(program)"
        )
    if program.imports:
        raise CheckError("Unresolved imports: use load_program(path)")
    records = {record.name for record in program.records}
    choices = {choice.name for choice in program.choices}
    tools = {tool.name: tool for tool in program.tools}
    agents = {agent.name: agent for agent in program.agents}
    workflows = {workflow.name: workflow for workflow in program.workflows}
    functions = {function.name: function for function in program.functions}
    models = {model.name: model for model in program.models}

    if len(models) != len(program.models):
        raise CheckError("Duplicate model declaration")
    for model in program.models:
        if model.input not in records or (
            model.output not in records and model.output not in choices
        ):
            raise CheckError(
                f"Model {model.name!r} requires a known input record and an "
                "output record or choice"
            )
        if model.deployment is not None and not model.deployment:
            raise CheckError(f"Model {model.name!r} deployment must not be empty")
        if model.instructions:
            asked = _index(program)["records"][model.input]
            texts = {
                field.name for field in asked.fields if field.type_name == "Text"
            }
            for position, name in enumerate(model.instructions):
                if name not in texts:
                    raise CheckError(
                        f"Model {model.name!r} instructions name {name!r}, which is "
                        f"not a Text field of {model.input!r}"
                    )
                if name in model.instructions[:position]:
                    raise CheckError(
                        f"Model {model.name!r} instructions name {name!r} twice"
                    )
            if len(model.instructions) == len(asked.fields):
                raise CheckError(
                    f"Model {model.name!r} instructions take every field of "
                    f"{model.input!r}, so nothing is left to ask"
                )
        if model.plain:
            written = _index(program)["records"].get(model.output)
            if (
                written is None
                or len(written.fields) != 1
                or written.fields[0].type_name != "Text"
            ):
                raise CheckError(
                    f"Model {model.name!r} answers as text, so its output "
                    f"{model.output!r} must be a record with exactly one "
                    "field, of type Text"
                )
        if model.evidence is not None and model.output not in records:
            raise CheckError(
                f"Model {model.name!r} answers with a choice, so it cannot "
                "give evidence"
            )
        temperature = model.parameters.temperature
        if temperature is not None and (
            type(temperature) not in (int, float)
            or not math.isfinite(temperature)
            or not 0 <= temperature <= 2
        ):
            raise CheckError(
                f"Model {model.name!r} temperature must be between 0 and 2"
            )
        max_output_tokens = model.parameters.max_output_tokens
        if max_output_tokens is not None and (
            type(max_output_tokens) is not int
            or not 1 <= max_output_tokens <= 1_000_000
        ):
            raise CheckError(
                f"Model {model.name!r} max_output_tokens must be between 1 and 1000000"
            )
        for parameter_name, parameter_value, lower, upper in (
            ("top_p", model.parameters.top_p, 0, 1),
            ("frequency_penalty", model.parameters.frequency_penalty, -2, 2),
            ("presence_penalty", model.parameters.presence_penalty, -2, 2),
        ):
            if parameter_value is not None and (
                type(parameter_value) not in (int, float)
                or not math.isfinite(parameter_value)
                or not lower <= parameter_value <= upper
            ):
                raise CheckError(
                    f"Model {model.name!r} {parameter_name} must be between "
                    f"{lower} and {upper}"
                )
        stop = model.parameters.stop
        if (
            len(stop) > 4
            or len(set(stop)) != len(stop)
            or any(
                type(value) is not str or not 1 <= len(value) <= 256 for value in stop
            )
        ):
            raise CheckError(
                f"Model {model.name!r} stop must contain up to four unique "
                "non-empty strings of at most 256 characters"
            )

    for kind, named, declared in (
        ("record", records, program.records),
        ("tool", tools, program.tools),
        ("agent", agents, program.agents),
        ("swarm", {swarm.name: swarm for swarm in program.swarms}, program.swarms),
        ("workflow", workflows, program.workflows),
        ("function", functions, program.functions),
    ):
        if len(named) != len(declared):
            repeated = _repeated_name([item.name for item in declared])
            raise CheckError(
                f"Duplicate {kind} declaration: {repeated!r} is declared "
                f"twice; a file declares each {kind} once, so merge the two "
                "declarations or rename one"
            )

    def workflow_agents(name: str, seen: set[str]) -> set[str]:
        """Return agents used by a workflow, following nested workflow calls."""

        if name in seen or name not in workflows:
            return set()
        seen.add(name)
        found: set[str] = set()
        for item in workflows[name].steps:
            call = item.call
            if isinstance(call, (AgentCall, ToolCall)):
                found.add(call.agent_name)
            elif isinstance(call, WorkflowCall):
                found.update(workflow_agents(call.workflow_name, seen))
        return found

    for swarm in program.swarms:
        if not swarm.agents:
            raise CheckError(f"Swarm {swarm.name!r} requires at least one agent")
        if len(set(swarm.agents)) != len(swarm.agents):
            raise CheckError(f"Swarm {swarm.name!r} lists a duplicate agent")
        unknown = sorted(set(swarm.agents) - set(agents))
        if unknown:
            raise CheckError(
                f"Swarm {swarm.name!r} names unknown agent(s): {', '.join(unknown)}"
            )
        if swarm.workflow not in workflows:
            raise CheckError(
                f"Swarm {swarm.name!r} names unknown workflow {swarm.workflow!r}"
            )
        if not swarm.approval_required:
            raise CheckError(f"Swarm {swarm.name!r} must require human approval")
        if type(swarm.max_rounds) is not int or not 1 <= swarm.max_rounds <= 32:
            raise CheckError("Swarm max_rounds must be an integer from 1 to 32")
        used = workflow_agents(swarm.workflow, set())
        participants = sorted(set(swarm.agents) - used)
        if participants:
            raise CheckError(
                f"Swarm {swarm.name!r} lists agent(s) that {swarm.workflow!r} never "
                f"uses: {', '.join(participants)}"
            )

    visited: dict[str, int] = {}
    active: set[str] = set()

    def visit(name: str) -> int:
        if name in active:
            raise CheckError(f"Recursive workflow call involving {name!r}")
        if name in visited:
            return visited[name]
        if name not in workflows:
            raise CheckError(f"Unknown workflow {name!r}")
        if len(active) >= 32:
            raise CheckError("Workflow call depth exceeds 32")
        active.add(name)
        height = 1
        for item in workflows[name].steps:
            if isinstance(item.call, WorkflowCall):
                height = max(height, 1 + visit(item.call.workflow_name))
        active.remove(name)
        if height > 32:
            raise CheckError("Workflow call depth exceeds 32")
        visited[name] = height
        return height

    for name in workflows:
        visit(name)

    for record in program.records:
        field_names = [field.name for field in record.fields]
        if len(field_names) != len(set(field_names)):
            raise CheckError(f"Record {record.name!r} has duplicate fields")
        for field in record.fields:
            if field.type_name.startswith("fn("):
                raise CheckError(
                    "Function values are not allowed in external record schemas"
                )
            _validate_type_name(program, field.type_name)
    _check_buildable(program)

    visited_functions: dict[str, int] = {}
    active_functions: list[str] = []
    # A constructor is written like a call but is not a function, so it
    # names no function to recurse into or to reach.
    constructors = {
        alternative.name
        for choice in program.choices
        for alternative in choice.alternatives
    }

    def function_calls(function):
        return tuple(
            call
            for call in static_function_references(function)
            if not (
                isinstance(call, FunctionCallExpr)
                and call.function_name in constructors
            )
        )

    function_graph = {
        name: tuple(call.function_name for call in function_calls(function))
        for name, function in functions.items()
    }
    # Check every unannotated vertex, including cycles hidden by DFS memoization.
    for name, function in functions.items():
        if function.recursion_limit is not None:
            continue
        pending = list(function_graph[name])
        reached: set[str] = set()
        while pending:
            target = pending.pop()
            if target == name:
                raise CheckError(
                    f"Recursive function call involving {name!r} requires recurse limits"
                )
            if target not in reached:
                reached.add(target)
                pending.extend(function_graph.get(target, ()))

    def visit_function(name: str) -> int:
        if name in active_functions:
            cycle = active_functions[active_functions.index(name) :]
            if any(functions[item].recursion_limit is None for item in cycle):
                raise CheckError(
                    f"Recursive function call involving {name!r} requires recurse limits"
                )
            return 0
        if name in visited_functions:
            return visited_functions[name]
        if name not in functions:
            raise CheckError(f"Unknown function {name!r}")
        if len(active_functions) >= 32:
            raise CheckError("Function call depth exceeds 32")
        active_functions.append(name)
        height = 1
        for call in function_calls(functions[name]):
            height = max(height, 1 + visit_function(call.function_name))
        active_functions.pop()
        if height > 32:
            raise CheckError("Function call depth exceeds 32")
        visited_functions[name] = height
        return height

    for name in functions:
        visit_function(name)

    for function in program.functions:
        with borrowed_note(function):
            if function.recursion_limit is not None and (
                type(function.recursion_limit) is not int
                or not 1 <= function.recursion_limit <= 128
            ):
                raise CheckError("Recursion limit must be an integer from 1 to 128")
            _validate_type_name(program, function.output_type)
            function_bindings = _Env()
            function_bindings.returns = function.output_type
            if "$" in function.name:
                # A record's own function: it may read that record's private fields.
                function_bindings[_SELF_RECORD] = function.name.split("$", 1)[0]
            for parameter in function.parameters:
                if parameter.name in function_bindings:
                    raise CheckError(
                        f"Function {function.name!r} has duplicate parameter "
                        f"{parameter.name!r}"
                    )
                _validate_type_name(program, parameter.type_name)
                function_bindings[parameter.name] = parameter.type_name
            for binding in function_body(function):
                if not isinstance(binding, LocalBinding):
                    # A statement sees only the names declared above it.
                    _expression_type(
                        binding,
                        function_bindings,
                        program,
                        step_name=f"function {function.name} statement",
                    )
                    function_bindings.prove_present(
                        _present_after(binding, function_bindings)
                    )
                    continue
                if binding.name in function_bindings:
                    raise CheckError(
                        f"Function {function.name!r} cannot rebind {binding.name!r}"
                    )
                if binding.type_name is not None:
                    _validate_type_name(program, binding.type_name)
                binding_type = _expression_type(
                    binding.value,
                    function_bindings,
                    program,
                    step_name=f"function {function.name} local {binding.name}",
                    expected_type=binding.type_name,
                )
                if binding.type_name is not None and not assignable(
                    binding_type, binding.type_name
                ):
                    raise CheckError(
                        f"Step 'function {function.name} local {binding.name}' local "
                        f"{binding.name!r} expects {binding.type_name!r}, "
                        f"got {binding_type!r}"
                    )
                # An annotation is the binding's type (it may be wider than the
                # initialiser, as in `let x: Text? = "a"`); without one the
                # inferred type is used, so both behave alike downstream.
                function_bindings[binding.name] = binding.type_name or binding_type
                if binding.mutable:
                    function_bindings.mutable.add(binding.name)
            actual_type = _expression_type(
                function.return_value,
                function_bindings,
                program,
                step_name=f"function {function.name}",
                expected_type=function.output_type,
            )
            if not assignable(actual_type, function.output_type):
                raise CheckError(
                    f"Function {function.name!r} returns {function.output_type!r}, "
                    f"got {actual_type!r}"
                )
            if function.ensures is not None:
                # `result` names what the function gave back, so a parameter or
                # local of that name would be shadowed by it, silently.
                if "result" in function_bindings:
                    raise CheckError(
                        f"Function {function.name!r} cannot name a parameter or local "
                        "'result' when it has an ensures postcondition"
                    )
                function_bindings["result"] = function.output_type
                condition = _expression_type(
                    function.ensures,
                    function_bindings,
                    program,
                    step_name=f"function {function.name} ensures",
                )
                if condition != "Bool":
                    raise CheckError(
                        f"Ensures of function {function.name!r} must be a Bool, "
                        f"got {condition!r}"
                    )

    for tool in program.tools:
        if tool.access not in _ALLOWED_ACCESS:
            raise CheckError(
                f"Tool {tool.name!r} has invalid access level {tool.access!r}"
            )
        if tool.output not in records and tool.output not in choices:
            raise CheckError(
                f"Tool {tool.name!r} returns unknown record or choice {tool.output!r}"
            )
        if tool.input is not None and tool.input not in records:
            raise CheckError(
                f"Tool {tool.name!r} accepts unknown record {tool.input!r}"
            )
        system_problem = declaration_problem(program, tool)
        if system_problem is not None:
            raise CheckError(f"Invalid system tool: {system_problem}")

    _check_stores(program)

    for agent in program.agents:
        if agent.model is not None and agent.model not in models:
            raise CheckError(f"Agent {agent.name!r} uses unknown model {agent.model!r}")
        if agent.instructions is not None and not agent.instructions.strip():
            raise CheckError(f"Agent {agent.name!r} instructions must not be empty")
        if agent.deadline_seconds is not None and (
            type(agent.deadline_seconds) not in (int, float)
            or not math.isfinite(agent.deadline_seconds)
            or not 0 < agent.deadline_seconds <= 86_400
        ):
            raise CheckError(
                f"Agent {agent.name!r} deadline_seconds must be between 0 and 86400"
            )
        if type(agent.max_steps) is not int or not 1 <= agent.max_steps <= 64:
            raise CheckError(f"Agent {agent.name!r} max_steps must be between 1 and 64")
        if agent.plan == "first":
            if agent.model is None:
                raise CheckError(
                    f"Agent {agent.name!r} plans first, so it needs a model to "
                    "write the plan"
                )
            # A name that is not a tool is reported as that, further on.
            if all(name in tools for name in agent.can) and not any(
                tools[name].access == "execute" for name in agent.can
            ):
                raise CheckError(
                    f"Agent {agent.name!r} plans first but can change nothing: "
                    "give it a tool with `access: execute`, or remove `plan: first`"
                )
            if agent.max_steps < 2:
                raise CheckError(
                    f"Agent {agent.name!r} plans first, so max_steps must be at "
                    "least 2: one turn to plan and one to answer"
                )
        if agent.check is not None:
            if not any(f.name == agent.check for f in program.functions):
                raise CheckError(
                    f"Agent {agent.name!r} check {agent.check!r} is not a "
                    "function declared in the program"
                )
            if not _plan_check_fits(program, agent):
                raise CheckError(
                    f"Agent {agent.name!r} check {agent.check!r} must be a "
                    "function `fn NAME(request: Text, files: R[]) -> Text[]`, "
                    "where R is a record with exactly the fields {path: Text, "
                    "text: Text, before: Text, exists: Bool}"
                )
        if (
            type(agent.max_tool_calls) is not int
            or not 1 <= agent.max_tool_calls <= 1_000_000
        ):
            raise CheckError(
                f"Agent {agent.name!r} max_tool_calls must be between 1 and 1000000"
            )
        if (
            type(agent.max_model_calls) is not int
            or not 1 <= agent.max_model_calls <= 1_000_000
        ):
            raise CheckError(
                f"Agent {agent.name!r} max_model_calls must be between 1 and 1000000"
            )
        for tool_name in agent.can:
            if tool_name not in tools:
                raise CheckError(
                    f"Agent {agent.name!r} can use unknown tool {tool_name!r}"
                )
        overlap = set(agent.can) & set(agent.cannot)
        if overlap:
            raise CheckError(
                f"Agent {agent.name!r} both allows and denies {sorted(overlap)!r}"
            )

    for workflow in program.workflows:
        if workflow.output_type not in records:
            raise CheckError(
                f"Workflow {workflow.name!r} returns unknown record {workflow.output_type!r}"
            )
        if not workflow.steps:
            raise CheckError(f"Workflow {workflow.name!r} has no steps")
        step_names = [step.name for step in workflow.steps]
        if len(set(step_names)) != len(step_names):
            raise CheckError(f"Workflow {workflow.name!r} has duplicate step names")
        if workflow.steps[-1].each_item is not None:
            raise CheckError(
                f"Workflow {workflow.name!r} ends with the `for` step "
                f"{workflow.steps[-1].name!r}, which gives a list; add a step "
                f"after it that makes the {workflow.output_type!r} the workflow "
                "returns"
            )
        final_call = workflow.steps[-1].call
        final_output: str | None
        if isinstance(final_call, WorkflowCall):
            child = workflows.get(final_call.workflow_name)
            final_output = child.output_type if child else None
        elif isinstance(final_call, FunctionCall):
            final_function = functions.get(final_call.function_name)
            final_output = final_function.output_type if final_function else None
        elif isinstance(final_call, AgentCall):
            final_agent = agents.get(final_call.agent_name)
            final_model = models.get(final_agent.model or "") if final_agent else None
            final_output = final_model.output if final_model else None
        elif isinstance(final_call, ModelCall):
            final_model = models.get(final_call.model_name)
            final_output = final_model.output if final_model else None
        else:
            final_tool = tools.get(final_call.tool_name)
            final_output = final_tool.output if final_tool else None
        if final_output is not None and final_output != workflow.output_type:
            final_kind = "tool" if isinstance(final_call, ToolCall) else "call"
            raise CheckError(
                f"Workflow {workflow.name!r} returns {workflow.output_type!r}, "
                f"but final {final_kind} returns {final_output!r}"
            )

        bindings = _Env()
        for parameter in workflow.parameters:
            if parameter.name in bindings:
                raise CheckError(f"Duplicate workflow parameter {parameter.name!r}")
            if parameter.type_name not in records:
                raise CheckError(
                    f"Workflow parameter {parameter.name!r} requires a known record"
                )
            bindings[parameter.name] = parameter.type_name
        call_input: str | None
        for step in workflow.steps:
            outer = bindings
            if step.each_item is not None:
                bindings = _loop_bindings(
                    program,
                    step,
                    outer,
                    workflow=workflow,
                    workflows=workflows,
                    functions=functions,
                    tools=tools,
                    agents=agents,
                    models=models,
                )
            if step.learns:
                _check_learn(program, step, bindings)
            if step.subject is not None:
                subject_type = _expression_type(
                    step.subject, _Env(bindings), program, step_name=step.name
                )
                values = _enum_values(program, subject_type)
                if subject_type not in ("Text", "Number", "Bool") and values is None:
                    raise CheckError(
                        f"Step {step.name!r} match expects Text, Number, or "
                        f"Bool, got {subject_type!r}"
                    )
                patterns = [pattern for pattern, _ in step.branches]
                for pattern in patterns:
                    if (
                        values is not None
                        and pattern is not None
                        and (not isinstance(pattern, str) or pattern not in values)
                    ):
                        raise CheckError(
                            f"Enum {subject_type!r} has no value {pattern!r}; "
                            f"it has: {', '.join(values)}"
                        )
                if (
                    patterns
                    and patterns[-1] is not None
                    and (values is None or set(patterns) != set(values))
                ):
                    raise CheckError(
                        f"Step {step.name!r} match must end with exactly one `case _`"
                    )
            call_input, call_output, expected_fields = _call_signature(
                step,
                step.call,
                workflow=workflow,
                bindings=bindings,
                workflows=workflows,
                functions=functions,
                tools=tools,
                agents=agents,
                models=models,
            )
            _check_arguments(
                program,
                call_input,
                step.call.arguments,
                bindings,
                step_name=step.name,
                expected_fields=expected_fields,
            )
            # A step that chooses between calls, or falls back to another
            # when its own fails, makes each of them with the same names in
            # scope, so each is checked here, once, rather than by checking
            # the program again with that call in the step's place.
            for call in _other_calls(step):
                other_input, other_output, other_fields = _call_signature(
                    step,
                    call,
                    workflow=workflow,
                    bindings=bindings,
                    workflows=workflows,
                    functions=functions,
                    tools=tools,
                    agents=agents,
                    models=models,
                )
                # A fallback must give what the step gives, and that is
                # reported before what it is given: this is asked after the
                # declarations are checked, so a tool or function that is
                # itself wrong is reported as that, not as this.
                if call is step.fallback and other_output != call_output:
                    raise CheckError(
                        f"Step {step.name!r} otherwise branch returns "
                        f"{other_output!r}, but the step returns {call_output!r}"
                    )
                _check_arguments(
                    program,
                    other_input,
                    call.arguments,
                    bindings,
                    step_name=step.name,
                    expected_fields=other_fields,
                )
            if step.each_item is not None:
                # After the loop, its name holds every pass's result.
                bindings = outer
                call_output = f"{call_output}[]"
            if step.binding_type is not None:
                _validate_type_name(program, step.binding_type)
                if step.binding_type != call_output:
                    raise CheckError(
                        f"Step {step.name!r} binding {step.binding_name!r} is "
                        f"{step.binding_type!r}, but call returns {call_output!r}"
                    )
            if step.return_name != step.binding_name:
                raise CheckError(
                    f"Step {step.name!r} must return its binding "
                    f"{step.binding_name!r}, got {step.return_name!r}"
                    "; a step block is one call followed by `return <name>`"
                )
            if step.binding_name in {
                parameter.name for parameter in workflow.parameters
            }:
                raise CheckError(
                    f"Step {step.name!r} cannot shadow workflow input {step.binding_name!r}"
                )
            bindings[step.binding_name] = call_output


def _check_buildable(program: Program) -> None:
    """A record or choice may hold itself (a tree), but only where the
    holding can stop: behind `?`, `[]` or `{}`, or in another alternative.
    `record Loop { next: Loop }` has no value at all, so it is refused."""
    fields_of = {record.name: record.fields for record in program.records}
    alternatives_of = {choice.name: choice.alternatives for choice in program.choices}
    buildable: set[str] = set()

    def ends(type_name: str) -> bool:
        if type_name.endswith(("?", "[]", "{}")):
            return True
        if type_name in fields_of or type_name in alternatives_of:
            return type_name in buildable
        return True

    changed = True
    while changed:
        changed = False
        for name, fields in fields_of.items():
            if name not in buildable and all(ends(f.type_name) for f in fields):
                buildable.add(name)
                changed = True
        for name, alternatives in alternatives_of.items():
            if name not in buildable and any(
                all(ends(f.type_name) for f in alternative.fields)
                for alternative in alternatives
            ):
                buildable.add(name)
                changed = True
    for record in program.records:
        if record.name in buildable:
            continue
        field = next(f for f in record.fields if not ends(f.type_name))
        raise CheckError(
            f"Record {record.name!r} can never be built: its field "
            f"{field.name!r} always needs another {field.type_name}. Let the "
            f"chain stop: write `{field.name}: {field.type_name}?` or "
            f"`{field.name}: {field.type_name}[]`"
        )
    for choice in program.choices:
        if choice.name not in buildable:
            raise CheckError(
                f"Choice {choice.name!r} can never be built: every alternative "
                f"needs a value that never ends. Add an alternative that does "
                f"not hold another {choice.name}, such as `leaf(value: Number)`"
            )
