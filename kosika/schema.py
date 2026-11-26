from __future__ import annotations

from collections.abc import Mapping
from math import isfinite
from typing import Any

from .ast import Program
from .function_types import signature

#: The deepest value a recursive schema accepts: `KOSIKA.md` bounds type
#: nesting at 32, so a record that holds itself cannot exhaust a stack.
MAX_DEPTH = 32


class SchemaValidationError(ValueError):
    pass


def _json_equal(left: Any, right: Any) -> bool:
    """Compare JSON values without Python's bool/int equivalence."""
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return left.keys() == right.keys() and all(
            _json_equal(value, right[key]) for key, value in left.items()
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _json_equal(a, b) for a, b in zip(left, right)
        )
    # JSON numeric values 1 and 1.0 remain equivalent.
    return bool(left == right)


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and (not isinstance(value, float) or isfinite(value))
        )
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def validate(
    value: Any,
    schema: Mapping[str, Any],
    *,
    path: str = "$",
    resource: Mapping[str, Any] | None = None,
    depth: int = 0,
) -> None:
    """Validate the JSON Schema subset needed by Kosika v0.1.

    Supported keywords: type, properties, required, additionalProperties (false
    or a schema), items, anyOf, enum, const, and $ref to local #/$defs/...
    definitions. A recursive record's schema names the record once in `$defs`
    and refers to it from inside; a `$ref` resolves against the nearest `$defs`
    above it, so the schema still works when it is embedded in a larger one.
    A value of such a schema is bounded at 32 levels of nesting.
    """
    if isinstance(schema.get("$defs"), Mapping):
        resource = schema
    if resource is not None and depth > MAX_DEPTH:
        # Only recursion is bounded: such a value is a tree, and the bound
        # keeps an open shape from exhausting a stack. A schema without
        # recursion has no bound, so both engines check a shared program alike.
        raise SchemaValidationError(f"{path}: nesting deeper than {MAX_DEPTH} levels")
    alternatives = schema.get("anyOf")
    if isinstance(alternatives, list):
        failures: list[str] = []
        for alternative in alternatives:
            try:
                validate(
                    value,
                    alternative,
                    path=path,
                    resource=resource,
                    depth=depth,
                )
                break
            except SchemaValidationError as exc:
                failures.append(str(exc))
        else:
            raise SchemaValidationError(
                f"{path}: matches no allowed form ({'; '.join(failures)})"
            )
    if "$ref" in schema:
        ref = schema["$ref"]
        if not isinstance(ref, str) or not ref.startswith("#/$defs/"):
            raise SchemaValidationError(f"{path}: unsupported schema reference {ref!r}")
        definitions = (resource if resource is not None else {}).get("$defs", {})
        name = ref.removeprefix("#/$defs/")
        if name not in definitions:
            raise SchemaValidationError(f"{path}: unknown schema reference {ref!r}")
        validate(
            value,
            definitions[name],
            path=path,
            resource=resource,
            depth=depth,
        )
        return

    if "const" in schema and not _json_equal(value, schema["const"]):
        raise SchemaValidationError(
            f"{path}: expected constant {schema['const']!r}, got {value!r}"
        )
    if "enum" in schema and not any(
        _json_equal(value, item) for item in schema["enum"]
    ):
        raise SchemaValidationError(f"{path}: value {value!r} is not in enum")

    expected_type = schema.get("type")
    if isinstance(expected_type, list):
        if not any(_type_matches(value, item) for item in expected_type):
            raise SchemaValidationError(
                f"{path}: expected one of {expected_type}, got {type(value).__name__}"
            )
    elif isinstance(expected_type, str) and not _type_matches(value, expected_type):
        raise SchemaValidationError(
            f"{path}: expected {expected_type}, got {type(value).__name__}"
        )

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                raise SchemaValidationError(
                    f"{path}: missing required property {key!r}"
                )
        properties = schema.get("properties", {})
        if isinstance(properties, Mapping):
            for key, child_schema in properties.items():
                if key in value:
                    validate(
                        value[key],
                        child_schema,
                        path=f"{path}.{key}",
                        resource=resource,
                        depth=depth + 1,
                    )
        additional = schema.get("additionalProperties")
        if additional is False:
            unknown = set(value) - set(properties)
            if unknown:
                raise SchemaValidationError(
                    f"{path}: unknown properties {sorted(unknown)!r}"
                )
        elif isinstance(additional, Mapping):
            for key, item in value.items():
                if key not in properties:
                    validate(
                        item,
                        additional,
                        path=f"{path}.{key}",
                        resource=resource,
                        depth=depth + 1,
                    )

    if isinstance(value, list) and isinstance(schema.get("items"), Mapping):
        for index, item in enumerate(value):
            validate(
                item,
                schema["items"],
                path=f"{path}[{index}]",
                resource=resource,
                depth=depth + 1,
            )


def schemas_equal(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    return _json_equal(left, right)


def schema_for_tool_input(program: Program, input_record: str | None) -> dict[str, Any]:
    if input_record is None:
        return {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        }
    return schema_for_record(program, input_record)


def _schema_for_type(
    program: Program,
    type_name: str,
    stack: tuple[str, ...],
    defs: dict[str, Any],
    pending: list[str],
) -> dict[str, Any]:
    if signature(type_name):
        return {
            "type": "object",
            "properties": {
                "$function": {"type": "string"},
                "$type": {"const": type_name},
                "$captures": {"type": "object"},
            },
            "required": ["$function", "$type", "$captures"],
            "additionalProperties": False,
        }
    primitive_types = {
        "Text": "string",
        "Number": "number",
        "Bool": "boolean",
        "Null": "null",
    }
    if type_name in primitive_types:
        return {"type": primitive_types[type_name]}
    for enum in program.enums:
        if enum.name == type_name:
            return {"type": "string", "enum": list(enum.values)}
    if type_name in stack:
        # A type that holds itself is named once and referred to where it
        # recurs: the definition goes in `$defs`, and this is a `$ref` to it.
        if type_name not in defs and type_name not in pending:
            pending.append(type_name)
        return {"$ref": f"#/$defs/{type_name}"}
    for shape in program.shapes:
        if shape.name == type_name:
            # A shape's value is one of the records that are it.
            return {
                "anyOf": [
                    _schema_for_type(
                        program, record.name, (*stack, shape.name), defs, pending
                    )
                    for record in program.records
                    if implements(program, record.name, shape.name)
                ]
            }
    for choice in program.choices:
        if choice.name == type_name:
            # A choice is one of its alternatives. `$case` names which, and
            # the alternative's fields sit beside it.
            return {
                "anyOf": [
                    {
                        "type": "object",
                        "properties": {
                            "$case": {"const": alternative.name},
                            **{
                                field.name: _schema_for_type(
                                    program,
                                    field.type_name,
                                    (*stack, type_name),
                                    defs,
                                    pending,
                                )
                                for field in alternative.fields
                            },
                        },
                        "required": [
                            "$case",
                            *(field.name for field in alternative.fields),
                        ],
                        "additionalProperties": False,
                    }
                    for alternative in choice.alternatives
                ]
            }
    if type_name.endswith("?"):
        return {
            "anyOf": [
                _schema_for_type(program, type_name[:-1], stack, defs, pending),
                {"type": "null"},
            ]
        }
    if type_name.endswith("{}"):
        return {
            "type": "object",
            "additionalProperties": _schema_for_type(
                program, type_name[:-2], stack, defs, pending
            ),
        }
    if type_name.endswith("[]"):
        return {
            "type": "array",
            "items": _schema_for_type(program, type_name[:-2], stack, defs, pending),
        }
    if type_name.endswith("#"):
        return {
            "type": "array",
            "items": _schema_for_type(program, type_name[:-1], stack, defs, pending),
        }
    records = {record.name: record for record in program.records}
    record = records.get(type_name)
    if record is None:
        raise ValueError(f"Unsupported record field type {type_name!r}")
    properties = {
        field.name: _schema_for_type(
            program, field.type_name, (*stack, type_name), defs, pending
        )
        for field in record.fields
    }
    return {
        "type": "object",
        "properties": properties,
        "required": [field.name for field in record.fields],
        "additionalProperties": False,
    }


def _schema_root(program: Program, type_name: str) -> dict[str, Any]:
    """A type's schema, with a definition for every type it holds itself."""

    defs: dict[str, Any] = {}
    pending: list[str] = []
    schema = _schema_for_type(program, type_name, (), defs, pending)
    index = 0
    while index < len(pending):
        name = pending[index]
        index += 1
        if name not in defs:
            defs[name] = _schema_for_type(program, name, (), defs, pending)
    if defs:
        # `$defs` sits at the root of the schema, where a `$ref` finds it.
        schema = {**schema, "$defs": defs}
    return schema


def schema_for_record(program: Program, record_name: str) -> dict[str, Any]:
    if record_name not in {record.name for record in program.records}:
        raise ValueError(f"Unknown record {record_name!r}")
    return _schema_root(program, record_name)


def schema_for_type(program: Program, type_name: str) -> dict[str, Any]:
    """Return the bounded JSON schema for any checked Kosika value type."""
    return _schema_root(program, type_name)


def implements(program: Program, record_name: str, shape_name: str) -> bool:
    """Whether a record is a shape: it has each of the shape's functions,
    taking the same parameters and giving the same type."""

    shape = next((item for item in program.shapes if item.name == shape_name), None)
    record = next((item for item in program.records if item.name == record_name), None)
    if shape is None or record is None:
        return False
    functions = {function.name: function for function in program.functions}
    for method in shape.methods:
        function = functions.get(f"{record.name}${method.name}")
        if method.name not in record.methods or function is None:
            return False
        if [(p.name, p.type_name) for p in function.parameters[1:]] != [
            (p.name, p.type_name) for p in method.parameters
        ] or function.output_type != method.output_type:
            return False
    return True
