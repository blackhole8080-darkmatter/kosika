"""A set that arrives from outside is made the set the language keeps.

A set written in a program is sorted and unique by construction, so `items()`
and `length()` say what its type promised. One that arrives in a model's answer
or a workflow's input has only been checked as an array, so it is made one
here, as it enters.
"""

from __future__ import annotations

from typing import Any

from .ast import Program
from .builtin_methods import set_of
from .schema import implements


def _field_types(
    program: Program, type_name: str, value: dict[str, Any]
) -> dict[str, str]:
    """The types a value's fields are declared with: a record's own, the
    choice alternative the value names, or the record that is the shape."""

    for record in program.records:
        if record.name == type_name or (
            set(value) == {field.name for field in record.fields}
            and implements(program, record.name, type_name)
        ):
            return {field.name: field.type_name for field in record.fields}
    choice = next((item for item in program.choices if item.name == type_name), None)
    if choice is not None:
        alternative = next(
            (item for item in choice.alternatives if item.name == value.get("$case")),
            None,
        )
        if alternative is not None:
            return {field.name: field.type_name for field in alternative.fields}
    return {}


def conform(program: Program, value: Any, type_name: str) -> Any:
    """`value` as `type_name` keeps it: every set sorted, its items once each."""

    if type_name.endswith("#"):
        return set_of(value) if isinstance(value, list) else value
    if type_name.endswith("?"):
        return None if value is None else conform(program, value, type_name[:-1])
    if type_name.endswith("[]"):
        element = type_name[:-2]
        if isinstance(value, list):
            return [conform(program, item, element) for item in value]
        return value
    if type_name.endswith("{}"):
        element = type_name[:-2]
        if isinstance(value, dict):
            return {key: conform(program, item, element) for key, item in value.items()}
        return value
    if not isinstance(value, dict):
        return value
    fields = _field_types(program, type_name, value)
    if not fields:
        return value
    return {
        **value,
        **{
            name: conform(program, value[name], kind)
            for name, kind in fields.items()
            if name in value
        },
    }
