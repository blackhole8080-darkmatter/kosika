"""`borrow gallop, rest from Horse`: one record using another's functions.

    record WarHorse {
      name: Text
      speed: Number
      armour: Number
      borrow gallop from Horse
    }

The record gets a function of its own, `WarHorse$gallop`, with the body Horse
wrote, and it is checked as if it had been written there. Only the functions
named are borrowed, so a file always shows where each one comes from. A
function that gives back a Horse gives back a WarHorse when WarHorse borrows
it; what it takes stays as it was written.

What cannot be borrowed is left out here, and `check` says why.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace

from .ast import FunctionDecl, Program, method_function
from .function_types import base_type


def lower_borrows(program: Program) -> Program:
    if not any(record.borrows for record in program.records):
        return program
    functions = {function.name: function for function in program.functions}
    nested = {name.split("/", 1)[0] for name in functions if "/" in name}
    records = list(program.records)
    added: list[FunctionDecl] = []
    # A borrowed function can be borrowed on, so go round until nothing new.
    changed = True
    while changed:
        changed = False
        for at, record in enumerate(records):
            for borrow in record.borrows:
                name = method_function(record.name, borrow.name)
                source = method_function(borrow.owner, borrow.name)
                if name in functions or source not in functions or source in nested:
                    continue
                lent = functions[source]
                output = lent.output_type
                if base_type(output) == borrow.owner:
                    output = record.name + output[len(borrow.owner) :]
                own = replace(
                    lent,
                    name=name,
                    parameters=(replace(lent.parameters[0], type_name=record.name), *lent.parameters[1:]),
                    output_type=output,
                    borrowed_from=borrow.owner,
                )
                functions[name] = own
                added.append(own)
                record = replace(record, methods=(*record.methods, borrow.name))
                records[at] = record
                changed = True
    return replace(program, records=records, functions=[*program.functions, *added])


def borrow_problem(program: Program) -> tuple[str, str, str, str] | None:
    """The first borrow that cannot work: record, function, owner, and why."""

    records = {record.name for record in program.records}
    functions = {function.name: function for function in program.functions}
    for record in program.records:
        for borrow in record.borrows:
            source = method_function(borrow.owner, borrow.name)
            if borrow.owner not in records:
                why = "there is no such record"
            elif borrow.owner == record.name:
                why = "that is the record itself"
            elif source not in functions:
                why = "it has no such function"
            elif any(name.startswith(f"{source}/") for name in functions):
                why = "a function with functions inside it cannot be borrowed yet"
            elif functions[method_function(record.name, borrow.name)].borrowed_from != borrow.owner:
                why = f"{record.name!r} has a {borrow.name!r} already"
            elif record.borrows.count(borrow) > 1:
                why = "it is borrowed twice"
            else:
                continue
            return record.name, borrow.name, borrow.owner, why
    return None


def first_owner(functions: dict[str, FunctionDecl], record: str, method: str) -> str:
    """The record that wrote a function, however often it was borrowed on."""

    function = functions.get(method_function(record, method))
    while function is not None and function.borrowed_from:
        record = function.borrowed_from
        function = functions.get(method_function(record, method))
    return record


@contextmanager
def borrowed_note(function: FunctionDecl) -> Iterator[None]:
    """End an error inside a borrowed function with where it came from.

    The fault is between two records, and neither shows it alone.
    """

    try:
        yield
    except ValueError as exc:
        if function.borrowed_from:
            record, method = function.name.split("$", 1)
            exc.args = (
                f"{exc} ({record!r} borrows {method!r} from {function.borrowed_from!r}, "
                f"so it must work for {record!r} too)",
            )
        raise
