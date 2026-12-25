"""Language experts: Kosika functions rewritten in Python or Go, and proved.

Kosika is the pseudocode. `std/expert.kos` writes the other language; this
file makes the tree it reads, and then does the part that decides whether the
translation counts: it runs the original and the translation on the same
inputs and compares every answer. The original is its own answer key, so
nobody has to write one.

What each built-in method is called in a language is a phrase in a book
(`app_assets/expert_book.json`). A model can teach a phrase that is missing.
It is run against Kosika in the same way, on examples the model saw and on
others it did not, and joins the book only when every answer is the same.
"""

from __future__ import annotations

import ast as python_ast
import dataclasses
import functools
import json
import keyword
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import ast as k
from . import checker
from .builtin_methods import METHODS, Method
from .builtin_methods import call as call_method
from .controls import ExecutionError
from .execution import ExecutionControl, ExecutionLimits
from .modules import load_program
from .parser import parse
from .runtime import _execute_function, _FunctionRegistry, _value_equal
from .sugar import resolve_unnamed

LANGUAGES = ("python", "go")
BOOK = Path(__file__).with_name("app_assets") / "expert_book.json"
STD = Path(__file__).with_name("std")

#: How many inputs a translation is run on, and how many of them must be ones
#: the original can answer at all.
CASES = 40
ENOUGH = 5
#: The longest the original is run for, over all inputs.
SECONDS = 4.0

#: Names the written code uses itself, so a program's own may not be these.
_TAKEN = {
    "at", "divide", "remainder", "same", "some", "number", "times", "json", "math",
    "slices", "sort", "strconv", "strings", "unicode", "utf8", "re", "main", "init",
    "bytes", "fmt", "reflect", "attempt", "within", "pack_case", "Map",
    "list_sort_by", "list_sum_by", "list_min_by", "list_max_by", "list_group_by",
    "map_of", "map_get", "map_has", "map_set", "map_remove", "map_keys",
    "map_values", "map_length",
}  # fmt: skip
_GO_WORDS = {
    "break", "case", "chan", "const", "continue", "default", "defer", "else",
    "fallthrough", "for", "func", "go", "goto", "if", "import", "interface", "map",
    "package", "range", "return", "select", "struct", "switch", "type", "var",
    "append", "any", "bool", "byte", "cap", "clear", "close", "copy", "delete",
    "error", "false", "float64", "int", "iota", "len", "make", "max", "min", "new",
    "nil", "panic", "print", "println", "recover", "rune", "string", "true",
}  # fmt: skip
_PYTHON_WORDS = {*keyword.kwlist, "range", "int", "ValueError", "len", "list", "str"}


class NotYet(ValueError):
    """The function uses something the experts cannot write yet."""


# ---------------------------------------------------------------- the tree


_TYPES_LOCK = threading.Lock()


@contextmanager
def _types_seen() -> Iterator[dict[int, str]]:
    """Collect the type the checker gives every expression it looks at."""

    seen: dict[int, str] = {}
    original = checker._expression_type

    @functools.wraps(original)
    def watching(expression: object, *args: Any, **named: Any) -> str:
        found = original(expression, *args, **named)
        seen[id(expression)] = found
        return found

    with _TYPES_LOCK:
        checker._expression_type = watching
        try:
            yield seen
        finally:
            checker._expression_type = original


class _Tree:
    """One function as the nodes `std/expert.kos` reads.

    Where Kosika takes a `T` for a `T?`, or knows that a `T?` is there after
    `exists()`, other languages want it said, so `some` and `there` nodes are
    put in.
    """

    def __init__(self, program: k.Program, types: dict[int, str], language: str):
        self.program = program
        self.types = types
        self.words = _GO_WORDS if language == "go" else _PYTHON_WORDS
        self.enums = {enum.name for enum in program.enums}
        self.records = {record.name: record for record in program.records}
        self.functions = {function.name: function for function in program.functions}
        self.choices = {choice.name: choice for choice in program.choices}
        self.cases = {
            case.name: (choice.name, case)
            for choice in program.choices
            for case in choice.alternatives
        }
        self.methods: dict[str, Method] = {}
        self.calls: set[str] = set()
        self.used_records: set[str] = set()
        self.used_choices: set[str] = set()
        self.marks = 0

    def name(self, name: str) -> str:
        plain = re.sub(r"\W", "_", name)
        if (
            plain in self.words
            or plain in _TAKEN
            or plain in _PHRASE_NAMES
            or plain in self.records
            or plain in self.choices
        ):
            return plain + "_"
        if re.match(r"(part|turn)_[0-9]", plain) or plain.startswith("__"):
            return "own_" + plain
        return plain

    def type(self, name: str) -> str:
        base = name.rstrip("[]?{}")
        if name.startswith("fn"):
            raise NotYet("a function held in a name")
        if base in self.enums:
            return "Text" + name[len(base) :]
        if base in self.records:
            if self.records[base].methods:
                raise NotYet("a record with its own functions")
            if base not in self.used_records:
                self.used_records.add(base)
                for field in self.records[base].fields:
                    self.type(field.type_name)
        elif base in self.choices:
            if base not in self.used_choices:
                self.used_choices.add(base)
                for case in self.choices[base].alternatives:
                    for part in case.fields:
                        self.type(part.type_name)
        elif base not in ("Number", "Text", "Bool"):
            raise NotYet(f"the type {name}")
        return name

    def node(self, kind: str, kids: Any = (), text: str = "", type: str = "") -> dict:
        self.marks += 1
        return {
            "kind": kind,
            "text": text,
            "type": type,
            "mark": self.marks,
            "kids": list(kids),
        }

    def function(self, function: k.FunctionDecl) -> dict[str, Any]:
        if function.nested or "/" in function.name:
            raise NotYet("a function inside a function")
        scope = {
            field.name: (self.type(field.type_name), 0) for field in function.parameters
        }
        gives = self.type(function.output_type)
        self.gives = gives
        block = k.Block(k.function_body(function), function.return_value)
        body = self.tree(block, scope, gives, _Place())
        if function.ensures is not None:
            body = self._promised(function, body, scope, gives)
        return {
            "name": self.name(function.name),
            "parameters": [
                {"name": self.name(field.name), "type": self.type(field.type_name)}
                for field in function.parameters
            ],
            "gives": gives,
            "body": body,
        }

    def _promised(
        self, function: k.FunctionDecl, body: dict, scope: Any, gives: str
    ) -> dict:
        """The body as a function of its own, so that its early returns meet
        the `ensures` line too."""

        place = _Place()
        name = self.name("result")
        kept = self.tree(
            function.ensures, {**scope, "result": (gives, 0)}, "Bool", place.inside()
        )
        words = f"ensures failed: {function.ensures_text}"
        broken = self.node("fail", [self.node("text", text=words, type="Text")])
        return self.node(
            "block",
            [
                self.node("let", [self.node("own", [body], type=gives)], name, gives),
                self.node("if", [self.node("not", [kept], type="Bool"), broken]),
                self.node("name", text=name, type=gives),
            ],
            "gives",
            gives,
        )

    def _case(self, name: str, parts: list[dict]) -> dict:
        """One value of a `choice`."""

        return self.node("case", parts, name, self.type(self.cases[name][0]))

    def tree(
        self, value: Any, scope: dict[str, tuple[str, int]], want: str, place: _Place
    ) -> dict:
        """`want` is the type needed there, or "" when the value is dropped."""

        if isinstance(value, k.RepeatExpr) and want not in ("", "Null"):
            raise NotYet("a repeat whose value is used")
        node = self._tree(value, scope, want, place)
        if not want or node["kind"] in ("return", "break", "continue", "fail"):
            return node
        if want.endswith("?") and node["type"] and not node["type"].endswith("?"):
            if node["kind"] == "nothing":
                return {**node, "type": want}
            return self.node("some", [node], type=want)
        return node

    def _tree(self, value: Any, scope: Any, want: str, place: _Place) -> dict:
        inner = place.inside()
        found = self.types.get(id(value), want)

        def kid(part: Any, wanted: str | None = None) -> dict:
            kind = self.types.get(id(part), "") if wanted is None else wanted
            return self.tree(part, scope, kind, inner)

        if isinstance(value, k.LiteralExpr):
            item = value.value
            if item is None:
                return self.node("nothing", type=want)
            if isinstance(item, bool):
                return self.node("yes" if item else "no", type="Bool")
            if isinstance(item, str):
                return self.node("text", text=item, type="Text")
            return self.node("number", text=repr(item), type="Number")
        if isinstance(value, k.VariableExpr):
            if value.name not in scope:
                if value.name not in self.cases:
                    raise NotYet("a function held in a name")
                return self._case(value.name, [])
            declared = scope[value.name][0]
            node = self.node("name", text=self.name(value.name), type=declared)
            if declared.endswith("?") and found == declared[:-1]:
                return self.node("there", [node], type=found)
            return node
        if isinstance(value, k.UnaryExpr):
            kind = "not" if value.operator == "not" else "minus"
            return self.node(
                kind, [kid(value.operand)], type="Bool" if kind == "not" else "Number"
            )
        if isinstance(value, k.BinaryExpr):
            return self._binary(value, kid)
        if isinstance(value, k.FieldExpr):
            base = kid(value.base)
            fields = self._fields(base["type"])
            return self.node(
                "field", [base], value.field_name, self.type(fields[value.field_name])
            )
        if isinstance(value, k.IndexExpr):
            base = kid(value.base)
            if not base["type"].endswith("[]"):
                raise NotYet(f"a place in {base['type']}")
            return self.node(
                "call", [base, kid(value.index)], "at", self.type(base["type"][:-2])
            )
        if isinstance(value, k.ArrayExpr):
            kind = self.type((want if want.endswith("[]") else found).rstrip("?"))
            return self.node(
                "list", [kid(item, kind[:-2]) for item in value.items], type=kind
            )
        if isinstance(value, k.RecordExpr):
            kind = self.type((want or found).rstrip("?"))
            if kind.endswith("{}"):
                if value.base is not None:
                    raise NotYet("a copy of a map with changes")
                entries = [
                    self.node("entry", [kid(item, kind[:-2])], name)
                    for name, item in value.fields
                ]
                return self.node("map", entries, type=kind)
            fields = self._fields(kind)
            parts = [
                self.node("part", [kid(item, self.type(fields[name]))], name)
                for name, item in value.fields
            ]
            if value.base is None:
                return self.node("record", parts, type=kind)
            return self.node("copy", [kid(value.base), *parts], type=kind)
        if isinstance(value, k.FunctionCallExpr):
            called = self.functions.get(value.function_name)
            if value.function_name not in scope and value.function_name in self.cases:
                case = self.cases[value.function_name][1]
                held = dict(
                    resolve_unnamed(value.arguments, [f.name for f in case.fields])
                )
                return self._case(
                    case.name,
                    [
                        self.node(
                            "part", [kid(held[f.name], self.type(f.type_name))], f.name
                        )
                        for f in case.fields
                    ],
                )
            if called is None or value.function_name in scope:
                raise NotYet("a function held in a name")
            given = dict(value.arguments)
            self.calls.add(called.name)
            return self.node(
                "call",
                [kid(given[p.name], self.type(p.type_name)) for p in called.parameters],
                self.name(called.name),
                self.type(called.output_type),
            )
        if isinstance(value, k.MethodCallExpr):
            return self._method(value, kid)
        return self._lines(value, scope, want, found, place)

    def _lines(
        self, value: Any, scope: Any, want: str, found: str, place: _Place
    ) -> dict:
        """The kinds that hold statements, or are one."""

        inner = place.inside()
        if isinstance(value, k.ConditionalExpr):
            parts = [self.tree(value.condition, scope, "Bool", inner)]
            parts.append(self.tree(value.when_true, dict(scope), want, place))
            if want or value.when_false != k.LiteralExpr(None):
                parts.append(self.tree(value.when_false, dict(scope), want, place))
            return self.node("if", parts, type=self._kind(want))
        if isinstance(value, k.MatchExpr):
            return self._match(value, scope, want, place)
        if isinstance(value, k.Block):
            names = dict(scope)
            parts = []
            for item in value.statements:
                if isinstance(item, k.LocalBinding):
                    kind = self.type(item.type_name or self.types[id(item.value)])
                    made = self.tree(item.value, names, kind, place)
                    names[item.name] = (kind, place.depth)
                    parts.append(self.node("let", [made], self.name(item.name), kind))
                else:
                    parts.append(self.tree(item, names, "", place))
            if value.result is None:
                return self.node("block", parts)
            parts.append(self.tree(value.result, names, want, place))
            return self.node("block", parts, "gives", self._kind(want))
        if isinstance(value, k.ForExpr):
            if value.index_name is not None:
                raise NotYet("a loop that counts its items")
            over = self.tree(
                value.sequence, scope, self.types.get(id(value.sequence), ""), inner
            )
            if value.capped:
                most = self.node("number", text=str(value.limit), type="Number")
                over = self.node("call", [over, most], "within", over["type"])
            names = {**scope, value.item_name: (over["type"][:-2], place.depth)}
            kind = (want if want.endswith("[]") else found).rstrip("?")
            nothing = want == ""
            parts = [
                over,
                self.tree(
                    value.body, names, "" if nothing else kind[:-2], place.looped()
                ),
            ]
            if value.condition is not None:
                parts.append(self.tree(value.condition, names, "Bool", inner))
            return self.node(
                "for",
                parts,
                self.name(value.item_name),
                "" if nothing else self.type(kind),
            )
        if isinstance(value, k.RepeatExpr):
            return self.node(
                "repeat",
                [
                    self.tree(value.count, scope, "Number", inner),
                    self.tree(value.body, dict(scope), "", place.looped()),
                ],
            )
        if isinstance(value, k.Assignment):
            kind, depth = scope[value.target]
            if depth != place.depth:
                raise NotYet("a change to an outer name in the middle of a line")
            return self.node(
                "assign",
                [self.tree(value.value, scope, kind, place)],
                self.name(value.target),
            )
        if isinstance(value, k.ReturnExpr):
            if place.depth:
                raise NotYet("a return in the middle of a line")
            return self.node(
                "return", [self.tree(value.value, scope, self.gives, place)]
            )
        if isinstance(value, (k.BreakExpr, k.ContinueExpr)):
            if not place.loop:
                raise NotYet("leaving a loop in the middle of a line")
            return self.node("break" if isinstance(value, k.BreakExpr) else "continue")
        if isinstance(value, k.FailExpr):
            return self.node("fail", [self.tree(value.message, scope, "Text", inner)])
        if isinstance(value, k.TryExpr):
            if value.fallback is None:
                return self.tree(value.body, scope, want, place)
            if self._kind(want) == "":
                raise NotYet("a try whose value is not used")
            # A second go at a body that changes nothing fails the same way,
            # so `retry` needs no code.
            names = dict(scope)
            if value.error_name is not None:
                names[value.error_name] = ("Text", inner.depth)
            return self.node(
                "try",
                [
                    self.tree(value.body, dict(scope), want, inner),
                    self.tree(value.fallback, names, want, inner),
                ],
                self.name(value.error_name or "problem"),
                want,
            )
        names = {"FunctionExpr": "a function held in a name"}
        kind = type(value).__name__
        raise NotYet(names.get(kind, kind))

    def _kind(self, name: str) -> str:
        return "" if name in ("", "Null") else self.type(name)

    def _fields(self, kind: str) -> dict[str, str]:
        if kind not in self.records:
            raise NotYet(f"a field of {kind}")
        return {field.name: field.type_name for field in self.records[kind].fields}

    def _match(self, value: Any, scope: Any, want: str, place: _Place) -> dict:
        """`match` as a name for the subject and one `if` after another."""

        subject = self.tree(
            value.subject, scope, self.types.get(id(value.subject), ""), place.inside()
        )
        if subject["type"].endswith("?"):
            raise NotYet("a match on a value that may be missing")
        self.marks += 1
        name = f"part_{self.marks}"
        held = self.node("name", text=name, type=subject["type"])
        made: dict | None = None
        for arm in reversed(value.arms):
            names = dict(scope)
            lets = []
            if arm.alternative is not None:
                for part, own in zip(
                    self.cases[arm.alternative][1].fields, arm.bindings
                ):
                    if own == "_":
                        continue
                    kind = self.type(part.type_name)
                    names[own] = (kind, place.depth)
                    carried = self.node(
                        "carried", [held], f"{arm.alternative}.{part.name}", kind
                    )
                    lets.append(self.node("let", [carried], self.name(own), kind))
            body = self.tree(arm.value, names, want, place)
            if lets:
                gives = "gives" if want else ""
                body = self.node("block", [*lets, body], gives, self._kind(want))
            if made is None or (arm.pattern is None and arm.alternative is None):
                made = body
                continue
            if arm.alternative is not None:
                ask = self.node("is", [held], arm.alternative, "Bool")
            else:
                pattern = self.tree(arm.pattern, scope, subject["type"], place)
                ask = self.node("sum", [held, pattern], "==", "Bool")
            made = self.node("if", [ask, body, made], type=self._kind(want))
        assert made is not None
        return self.node(
            "block",
            [self.node("let", [subject], name, subject["type"]), made],
            "gives",
            self._kind(want),
        )

    def _joined(self, value: Any, kid: Callable[..., dict]) -> dict:
        """`a + b + c` for texts, side by side: a page of text is joined from
        more pieces than any language nests brackets."""

        parts = []
        while (
            isinstance(value, k.BinaryExpr)
            and value.operator == "+"
            and self.types.get(id(value.left)) == "Text"
        ):
            part = kid(value.right)
            if part["type"] == "Number":
                part = self._phrase(_find("Number", "to_text"), [part], "Text")
            parts.append(part)
            value = value.left
        return self.node("join", [kid(value), *reversed(parts)], type="Text")

    def _binary(self, value: Any, kid: Callable[..., dict]) -> dict:
        sign = value.operator
        if sign == "+" and self.types.get(id(value.left)) == "Text":
            return self._joined(value, kid)
        kinds = [self.types.get(id(part), "") for part in (value.left, value.right)]
        # An empty list has no type of its own; the other side has it.
        for i, kind in enumerate(kinds):
            if kind.startswith("Null") and sign in ("==", "!="):
                kinds[i] = kinds[1 - i]
        left, right = kid(value.left, kinds[0]), kid(value.right, kinds[1])
        if sign in ("and", "or"):
            return self.node(sign, [left, right], type="Bool")
        if sign in ("/", "%"):
            name = "divide" if sign == "/" else "remainder"
            return self.node("call", [left, right], name, "Number")
        if sign in ("==", "!="):
            if left["type"] == right["type"] and left["type"] in _SCALARS:
                return self.node("sum", [left, right], sign, "Bool")
            same = self.node("call", [left, right], "same", "Bool")
            return same if sign == "==" else self.node("not", [same], type="Bool")
        kind = "Bool" if sign[0] in "<>" else "Number"
        return self.node("sum", [left, right], sign, kind)

    def _method(self, value: Any, kid: Callable[..., dict]) -> dict:
        target = kid(value.target)
        if value.method in ("or", "exists", "value") and not target["type"].endswith(
            "?"
        ):
            # The checker already knows that the value is there.
            if value.method == "exists":
                return self.node("yes", type="Bool")
            return target
        method = _find(target["type"], value.method)
        element = target["type"].rstrip("?")
        if method.receiver in ("$array", "$map"):
            element = target["type"][:-2]
        given = dict(
            resolve_unnamed(value.arguments, [name for name, _ in method.parameters])
        )

        def real(kind: str) -> str:
            return kind.replace("$element", element).replace(
                "$receiver", target["type"]
            )

        if method.parameters and method.parameters[0][1].startswith("$field"):
            field = given["field"]
            if not isinstance(field, k.LiteralExpr):
                raise NotYet("a field whose name is worked out")
            name = str(field.value)
            kind = self.type(self._fields(element)[name])
            key = self.node("key", [self.node("nothing", type=kind)], name, element)
            return self.node(
                "call",
                [target, key],
                f"list_{method.name}",
                self.type(real(method.returns)),
            )
        if method.receiver == "$map":
            return self.node(
                "call",
                [target, *(kid(given[n], real(t)) for n, t in method.parameters)],
                f"map_{method.name}",
                self.type(real(method.returns)),
            )
        return self._phrase(
            method,
            [
                target,
                *(kid(given[n], self.type(real(t))) for n, t in method.parameters),
            ],
            self.type(real(method.returns)),
        )

    def _phrase(self, method: Method, kids: list[dict], gives: str) -> dict:
        name = phrase_name(method)
        self.methods[name] = method
        return self.node("call", kids, name, gives)


@dataclasses.dataclass(frozen=True)
class _Place:
    """Where in the written code a piece stands. A value in the middle of a
    line that needs several lines is written as a small function of its own
    (`depth`), and `return`, `break` and changes do not reach out of one."""

    depth: int = 0
    loop: bool = False

    def inside(self) -> _Place:
        return _Place(self.depth + 1, False)

    def looped(self) -> _Place:
        return _Place(self.depth, True)


# ------------------------------------------------------------- the phrases


_SCALARS = ("Number", "Text", "Bool")
_RECEIVERS = {
    "Text": "text",
    "Number": "number",
    "Number[]": "numbers",
    "Text[]": "texts",
    "$array": "list",
    "$optional": "maybe",
}


def phrase_name(method: Method) -> str:
    return f"{_RECEIVERS[method.receiver]}_{method.name}"


def _teachable(method: Method) -> bool:
    kinds = [method.returns, *(kind for _, kind in method.parameters)]
    return method.receiver in _RECEIVERS and not any(
        "{" in kind or "$field" in kind or "[][]" in kind for kind in kinds
    )


#: Every built-in method a phrase can stand for, by the phrase's name.
PHRASES: dict[str, Method] = {
    phrase_name(method): method for method in METHODS if _teachable(method)
}
_PHRASE_NAMES = set(PHRASES)


def _find(receiver: str, name: str) -> Method:
    kinds = ["$optional"] if receiver.endswith("?") else [receiver]
    if receiver.endswith("[]"):
        kinds.append("$array")
    if receiver.endswith("{}"):
        kinds = ["$map"]
    for kind in kinds:
        for method in METHODS:
            if method.receiver == kind and method.name == name:
                fields = [kind for _, kind in method.parameters if "$field" in kind]
                if not (_teachable(method) or fields or kind == "$map"):
                    raise NotYet(f"the method {name}")
                return method
    raise NotYet(f"the method {name}")


def phrase(method: Method, body: str) -> dict[str, Any]:
    """A phrase as `XpPhrase`: any element is `$T`."""

    receiver = {"$array": "$T[]", "$optional": "$T?"}.get(
        method.receiver, method.receiver
    )

    def plain(kind: str) -> str:
        return kind.replace("$element", "$T").replace("$receiver", receiver)

    return {
        "name": phrase_name(method),
        "parameters": [
            {"name": "self", "type": receiver},
            *(
                {"name": _phrase_word(name), "type": plain(kind)}
                for name, kind in method.parameters
            ),
        ],
        "gives": plain(method.returns),
        "body": body,
    }


def _phrase_word(name: str) -> str:
    return name + "_" if name in _GO_WORDS | _PYTHON_WORDS else name


def read_book(path: Path = BOOK) -> dict[str, dict[str, dict[str, str]]]:
    """language -> phrase name -> {"body", "by"}."""

    if not path.exists():
        return {language: {} for language in LANGUAGES}
    return json.loads(path.read_text(encoding="utf-8"))


# -------------------------------------------------- running Kosika itself


def _call(
    program: k.Program,
    name: str,
    arguments: dict[str, Any],
    calls: int,
    seconds: float | None = None,
) -> Any:
    limits = ExecutionLimits(max_function_calls=calls, deadline_seconds=seconds)
    registry = _FunctionRegistry(program.functions, ExecutionControl(limits))
    result, _ = _execute_function(
        program, registry[name], arguments, registry, argument_events=[], depth=0
    )
    return result


@functools.cache
def _expert() -> k.Program:
    return load_program(STD / "expert.kos")


def _ask_expert(name: str, **arguments: Any) -> Any:
    return _call(_expert(), name, arguments, 1_000_000)


# ------------------------------------------------------------- translating


@dataclasses.dataclass
class Translation:
    language: str
    function: str
    code: str
    signature: list[str]
    called: str
    missing: list[str]


def _reached(
    program: k.Program, types: dict[int, str], language: str, names: list[str]
) -> tuple[_Tree, dict[str, dict]]:
    tree = _Tree(program, types, language)
    waiting: list[str] = list(reversed(names))
    done: dict[str, dict] = {}
    while waiting:
        current = waiting.pop()
        if current in done:
            continue
        done[current] = tree.function(tree.functions[current])
        waiting.extend(sorted(tree.calls - set(done)))
    return tree, done


def translate(
    program: k.Program,
    types: dict[int, str],
    language: str,
    function: str,
    book: dict[str, dict[str, dict[str, str]]],
    beside: Iterable[str] = (),
) -> Translation:
    """One function, with every function, record and phrase it needs. `beside`
    names more functions to write into the same file."""

    tree, done = _reached(program, types, language, [function, *beside])
    known = book.get(language, {})
    missing = sorted(set(tree.methods) - set(known))
    phrases = [
        phrase(method, known[name]["body"])
        for name, method in sorted(tree.methods.items())
        if name in known
    ]
    records = [
        {
            "name": name,
            "fields": [
                {"name": field.name, "type": tree.type(field.type_name)}
                for field in tree.records[name].fields
            ],
        }
        for name in sorted(tree.used_records)
    ]
    choices = [
        {
            "name": name,
            "cases": [
                {
                    "name": case.name,
                    "fields": [
                        {"name": part.name, "type": tree.type(part.type_name)}
                        for part in case.fields
                    ],
                }
                for case in tree.choices[name].alternatives
            ],
        }
        for name in sorted(tree.used_choices)
    ]
    job = {
        "language": language,
        "records": records,
        "choices": choices,
        "functions": list(reversed(done.values())),
        "phrases": phrases,
    }
    try:
        code = "" if missing else _ask_expert("xp_program", job=job)
    except RuntimeError as problem:
        if "depth" not in str(problem).lower() and "Recursion" not in str(problem):
            raise
        raise NotYet("a line that is nested too deep") from problem
    made = tree.functions[function]
    return Translation(
        language,
        function,
        code,
        [tree.type(field.type_name) for field in made.parameters],
        tree.name(function),
        missing,
    )


def open_program(path: Path) -> tuple[k.Program, dict[int, str]]:
    program = load_program(path)
    with _types_seen() as types:
        checker._check(program)
    return program, types


def declared_in(path: Path) -> list[str]:
    """The functions a file declares itself, without those it imports."""

    return [
        function.name for function in parse(path.read_text(encoding="utf-8")).functions
    ]


@dataclasses.dataclass
class Verdict:
    function: str
    proof: Proof | None
    reason: str

    @property
    def proved(self) -> bool:
        return self.proof is not None and self.proof.same


def translate_file(
    path: Path,
    language: str,
    names: Iterable[str] = (),
    book: dict[str, dict[str, dict[str, str]]] | None = None,
) -> tuple[str, list[Verdict]]:
    """The proved functions of a file as one source text, and what became of
    each. A function that is not proved is left out, and says why."""

    book = read_book() if book is None else book
    program, types = open_program(path)
    asked = list(names) or declared_in(path)
    unknown = sorted(set(asked) - {function.name for function in program.functions})
    if unknown:
        raise ValueError(f"There is no function {unknown[0]!r} in {path.name}")
    verdicts = []
    for name in asked:
        try:
            made = translate(program, types, language, name, book)
        except NotYet as problem:
            verdicts.append(Verdict(name, None, f"not covered yet: {problem}"))
            continue
        if made.missing:
            words = ", ".join(made.missing)
            verdicts.append(Verdict(name, None, f"no phrase in the book for {words}"))
            continue
        proof = prove(program, made)
        verdicts.append(Verdict(name, proof, proof.problem))
    good = [verdict.function for verdict in verdicts if verdict.proved]
    if not good:
        return "", verdicts
    first, *others = good
    return translate(program, types, language, first, book, others).code, verdicts


# ------------------------------------------------------- inputs to try


_NUMBERS = [0, 1, 2, 3, 4, 5, 7, 10, 12, 100, -1, -2, -3, 0.5, 2.5, -2.5, 0.1, 7.25]
_WORDS = [
    "", "a", "b", "A", "kosika", "Kosika runs", "hello world", "  two  spaces ",
    "a,b,,c", "12", "-3.5", "007", "1e3", "é🙂x", "Ünïcode çase", "one\ntwo\n", "x-y z",
]  # fmt: skip


class _Inputs:
    """Made-up values of a type, leaning on what the program itself mentions."""

    def __init__(self, program: k.Program | None, seed: int, mentioned: Any = ()):
        self.dice = random.Random(seed)
        self.records = {r.name: r for r in program.records} if program else {}
        self.enums = {e.name: e.values for e in program.enums} if program else {}
        self.choices = {c.name: c for c in program.choices} if program else {}
        self.numbers = _NUMBERS + [
            m for m in mentioned if isinstance(m, (int, float)) and abs(m) < 1e6
        ]
        self.words = _WORDS + [m for m in mentioned if isinstance(m, str)]

    def make(self, kind: str, depth: int = 0) -> Any:
        dice = self.dice
        if kind.endswith("?"):
            return None if dice.random() < 0.25 else self.make(kind[:-1], depth)
        if kind.endswith("[]"):
            most = 5 if depth < 2 else 1
            return [
                self.make(kind[:-2], depth + 1) for _ in range(dice.randrange(most))
            ]
        if kind.endswith("{}"):
            most = 5 if depth < 2 else 1
            return {
                dice.choice(self.words): self.make(kind[:-2], depth + 1)
                for _ in range(dice.randrange(most))
            }
        if kind == "Number":
            if dice.random() < 0.5:
                return dice.randrange(0, 9)
            return dice.choice(self.numbers)
        if kind == "Bool":
            return dice.random() < 0.5
        if kind in self.enums:
            return dice.choice(self.enums[kind])
        if kind in self.records:
            return {
                field.name: self.make(field.type_name, depth + 1)
                for field in self.records[kind].fields
            }
        if kind in self.choices:
            cases = self.choices[kind].alternatives
            if depth > 2:
                fewest = min(len(case.fields) for case in cases)
                cases = [case for case in cases if len(case.fields) == fewest]
            case = dice.choice(cases)
            return {
                "$case": case.name,
                **{f.name: self.make(f.type_name, depth + 1) for f in case.fields},
            }
        return dice.choice(self.words)


def _mentioned(function: k.FunctionDecl) -> list[Any]:
    found: list[Any] = []

    def look(value: Any) -> None:
        if isinstance(value, k.LiteralExpr):
            if not isinstance(value.value, bool) and value.value is not None:
                found.append(value.value)
        elif dataclasses.is_dataclass(value):
            for field in dataclasses.fields(value):
                look(getattr(value, field.name))
        elif isinstance(value, tuple):
            for item in value:
                look(item)

    look(function)
    return found


# ------------------------------------------------ running the translation


_PYTHON_RUNNER = """
import copy, json, sys
cases = json.load(sys.stdin)
said = []
for i, given in enumerate(cases):
    kept = copy.deepcopy(given)
    try:
        value = CALLED(*given)
    except Exception as problem:
        said.append({"fails": str(problem)[:200]})
        continue
    if TWICE:
        try:
            CALLED(given[0], *copy.deepcopy(cases[(i + 1) % len(cases)][1:]))
        except Exception:
            pass
    if json.dumps(given) != json.dumps(kept):
        said.append({"fails": "it changed the values it was given", "wrong": True})
    else:
        said.append({"value": value})
json.dump(said, sys.stdout)
"""

_GO_RUNNER = """package main

import (
    "encoding/json"
    "fmt"
    "os"
)

type said struct {
    Value any `json:"value"`
    Fails string `json:"fails,omitempty"`
    Wrong bool `json:"wrong,omitempty"`
}

func must(raw json.RawMessage, into any) {
    if err := json.Unmarshal(raw, into); err != nil {
        panic(err)
    }
}

func quietly(run func()) {
    defer func() { _ = recover() }()
    run()
}

func try(given []json.RawMessage, next []json.RawMessage) (out said) {
    defer func() {
        if problem := recover(); problem != nil {
            out = said{Fails: fmt.Sprint(problem)}
        }
    }()
DECLARED
    before, _ := json.Marshal([]any{NAMES})
    value := CALLED(NAMES)
AGAIN
    text, err := json.Marshal(value)
    if err != nil {
        panic(err)
    }
    after, _ := json.Marshal([]any{NAMES})
    if string(before) != string(after) {
        return said{Fails: "it changed the values it was given", Wrong: true}
    }
    return said{Value: json.RawMessage(text)}
}

func main() {
    var cases [][]json.RawMessage
    if err := json.NewDecoder(os.Stdin).Decode(&cases); err != nil {
        panic(err)
    }
    all := []said{}
    for i, given := range cases {
        all = append(all, try(given, cases[(i+1)%len(cases)]))
    }
    _ = json.NewEncoder(os.Stdout).Encode(all)
}
"""


def _go_type(kind: str) -> str:
    return _ask_expert("xp_type", type=kind)


def _run(
    language: str, code: str, called: str, types: list[str], cases: list, twice: bool
) -> tuple[list[dict[str, Any]], str]:
    """What the translation says for every case, or why it does not run. It
    runs in an empty folder, with an empty environment and a time limit."""

    with tempfile.TemporaryDirectory(prefix="kosika-expert-") as folder:
        home = Path(folder)
        if language == "python":
            runner = _PYTHON_RUNNER.replace("CALLED", called).replace(
                "TWICE", str(twice)
            )
            (home / "main.py").write_text(code + "\n" + runner, encoding="utf-8")
            command = [sys.executable, "-I", "-S", "-X", "utf8", "main.py"]
            environment = {"PATH": ""}
            if os.name == "nt":
                environment["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")
        else:
            go = shutil.which("go")
            if go is None:
                return [], "Go is not installed here"
            names = [f"given_{i}" for i in range(len(types))]
            declared = [
                f"    var {name} {_go_type(kind)}\n    must(given[{i}], &{name})"
                for i, (name, kind) in enumerate(zip(names, types))
            ]
            again = ""
            if twice and len(types) > 1:
                others = [f"next_{i}" for i in range(1, len(types))]
                again = (
                    "    quietly(func() {\n"
                    + "\n".join(
                        f"    var {name} {_go_type(kind)}\n    must(next[{i}], &{name})"
                        for i, (name, kind) in enumerate(zip(others, types[1:]), 1)
                    )
                    + f"\n    {called}({', '.join([names[0], *others])})\n    }})"
                )
            runner = (
                _GO_RUNNER.replace("DECLARED", "\n".join(declared))
                .replace("AGAIN", again)
                .replace("CALLED", called)
                .replace("NAMES", ", ".join(names))
            )
            (home / "made.go").write_text(code, encoding="utf-8")
            (home / "runner.go").write_text(runner, encoding="utf-8")
            (home / "go.mod").write_text("module made\n\ngo 1.21\n", encoding="utf-8")
            program = home / ("made.exe" if os.name == "nt" else "made")
            built = subprocess.run(
                [go, "build", "-o", str(program), "."],
                cwd=home,
                env={
                    **os.environ,
                    "GOFLAGS": "-mod=mod",
                    "GOPROXY": "off",
                    "CGO_ENABLED": "0",
                },
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=180,
            )
            if built.returncode:
                lines = built.stderr.replace(str(home), "").splitlines()
                return [], "it does not compile: " + " ".join(lines[1:3])[:300]
            command, environment = [str(program)], {}
        try:
            ran = subprocess.run(
                command,
                cwd=home,
                env=environment,
                input=json.dumps(cases),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=20,
            )
        except subprocess.TimeoutExpired:
            return [], "it did not finish in 20 seconds"
        if ran.returncode:
            last = ran.stderr.strip().splitlines()[-1:] or ["no reason given"]
            return [], "it does not run: " + last[0][:300]
        # Go writes the zero below zero as -0, which would be read as plain 0.
        return json.loads(
            ran.stdout, parse_int=lambda text: -0.0 if text == "-0" else int(text)
        ), ""


# --------------------------------------------------------------- proving


@dataclasses.dataclass
class Proof:
    same: bool
    answered: int
    failed: int
    problem: str = ""


def _as_go_holds_it(value: Any) -> Any:
    """A whole number past 2**53 as the nearest one Go's float64 has."""

    if isinstance(value, dict):
        return {name: _as_go_holds_it(item) for name, item in value.items()}
    if isinstance(value, list):
        return [_as_go_holds_it(item) for item in value]
    if type(value) is int and abs(value) > 2**53:
        return float(value)
    return value


# Python and Go round the last digit of these differently, and Kosika's own two
# engines do too, so a phrase for one of them may be off by that digit. A whole
# translated function still has to give exactly what the original gives.
_LAST_DIGIT = {"number_power", "number_exp", "number_log", "number_sin", "number_cos"}


def _last_digit_apart(left: Any, right: Any) -> bool:
    return all(type(item) in (int, float) for item in (left, right)) and math.isclose(
        left, right, rel_tol=1e-15
    )


# Where a plain zero has to stay one. `max(-0.0, 0)` may be either.
_ZEROS = {"number_floor", "number_ceil", "number_round", "number_sin", "number_cos"}


def _other_zero(left: Any, right: Any) -> bool:
    """0 and -0.0 are equal, but `to_fixed` writes them differently."""

    return all(
        type(item) in (int, float) and item == 0 for item in (left, right)
    ) and math.copysign(1, left) != math.copysign(1, right)


def _compare(
    language: str,
    cases: list,
    originals: list,
    said: list,
    shown: Callable[[list], str],
    last_digit: bool = False,
    zeros: bool = False,
) -> Proof:
    answered = sum("value" in item for item in originals)
    proof = Proof(True, answered, len(originals) - answered)
    if language == "go":
        originals = _as_go_holds_it(originals)
        said = _as_go_holds_it(said)
    for given, right, got in zip(cases, originals, said):
        if "value" in right:
            if "fails" in got:
                wrong = f"it failed with: {got['fails']}"
            elif _value_equal(got["value"], right["value"]) and not (
                zeros and _other_zero(got["value"], right["value"])
            ):
                continue
            elif last_digit and _last_digit_apart(got["value"], right["value"]):
                continue
            else:
                wrong = f"it gives {json.dumps(got['value'], ensure_ascii=False)[:200]}"
            right_text = json.dumps(right["value"], ensure_ascii=False)[:200]
            proof.problem = f"{shown(given)} must give {right_text}, but {wrong}."
        elif "fails" in got and not got.get("wrong"):
            continue
        else:
            value = json.dumps(got.get("value"), ensure_ascii=False)[:200]
            proof.problem = f"{shown(given)} must fail, but it gives {value}."
        proof.same = False
        return proof
    return proof


def _shown(name: str) -> Callable[[list], str]:
    def show(given: list) -> str:
        parts = (json.dumps(item, ensure_ascii=False) for item in given)
        return f"{name}({', '.join(parts)})"[:400]

    return show


def _attempt(run: Callable[[], Any]) -> dict[str, Any]:
    try:
        return {"value": run()}
    except ExecutionError:
        raise
    except (
        RuntimeError,
        ValueError,
        ArithmeticError,
        TypeError,
        IndexError,
    ) as problem:
        return {"fails": str(problem)}


def prove(program: k.Program, made: Translation, seed: int = 1) -> Proof:
    """Run the original and the translation side by side."""

    function = next(f for f in program.functions if f.name == made.function)
    names = [field.name for field in function.parameters]
    kinds = [field.type_name for field in function.parameters]
    inputs = _Inputs(program, seed, _mentioned(function))
    cases = [
        [inputs.make(kind) for kind in kinds] for _ in range(CASES if kinds else 1)
    ]
    originals = []
    tried, cases = cases, []
    until = time.monotonic() + SECONDS
    for given in tried:
        if time.monotonic() > until:
            break
        run = functools.partial(
            _call, program, function.name, dict(zip(names, given)), 20_000, SECONDS / 4
        )
        try:
            originals.append(_attempt(run))
        except ExecutionError:
            # Too much work for one input. That is Kosika's own limit and says
            # nothing about the answer, so the input is left out.
            continue
        cases.append(given)
    enough = ENOUGH if kinds else 1
    if sum("value" in item for item in originals) < enough:
        return Proof(
            False, 0, len(cases), "Kosika itself answers too few of the inputs"
        )
    said, problem = _run(
        made.language, made.code, made.called, made.signature, cases, False
    )
    if problem:
        return Proof(False, 0, 0, problem)
    return _compare(made.language, cases, originals, said, _shown(function.name))


# --------------------------------------------------------------- lessons


#: Values that tell a right answer from one that is only nearly right.
_TELLING = {
    "is_hex_colour": ["#fff", "#A1b2C3", "#0aF", "#12345", "#ggg", "#fff"] * 4,
    "is_upper_letter": ["A", "Z", "M", "É", "a", "@", "["] * 2,
    "sin": [-360, -180, -90, 90, 180, 270, 360] * 4,
    "cos": [-360, -180, -90, 90, 180, 270, 360] * 4,
    "to_fixed": [-0.04, -0.0004, -0.5, -0.96, -0.00000001] * 4,
    "to_text": [0.000000001, 0.00000015, 0.00012, -0.00000725] * 4,
}


def phrase_cases(method: Method, seed: int = 1) -> list[tuple[list[str], list]]:
    """Inputs for one method, as (types, values). Lists are tried with two
    kinds of element, because a phrase for any list has to fit both."""

    found = []
    generic = method.receiver in ("$array", "$optional")
    for element in ("Number", "Text") if generic else ("Number",):
        receiver = {"$array": f"{element}[]", "$optional": f"{element}?"}.get(
            method.receiver, method.receiver
        )
        kinds = [
            receiver,
            *(
                kind.replace("$element", element).replace("$receiver", receiver)
                for _, kind in method.parameters
            ),
        ]
        inputs = _Inputs(None, seed, _TELLING.get(method.name, ()))
        cases = []
        for _ in range(CASES):
            case = [inputs.make(kind) for kind in kinds]
            for i, kind in enumerate(kinds[1:], 1):
                # A part that is really in the text, or an item of the list,
                # is what most questions about them are about.
                if inputs.dice.random() < 0.6 and case[0]:
                    if kind == receiver == "Text":
                        start = inputs.dice.randrange(len(case[0]))
                        case[i] = case[0][start : start + inputs.dice.randint(1, 2)]
                    elif isinstance(case[0], list) and receiver == kind + "[]":
                        if method.name in ("contains", "index_of", "count"):
                            case[i] = inputs.dice.choice(case[0])
            for i, kind in enumerate(kinds):
                if kind != "Number":
                    continue
                draw = inputs.dice.random()
                if i and draw < 0.6:
                    # A place in the text or list, both ends included, or a
                    # small count: most random numbers are neither.
                    long = isinstance(case[0], (str, list))
                    case[i] = inputs.dice.randint(0, len(case[0]) if long else 6)
                elif not i and draw < 0.3:
                    # What a sum leaves behind, with more digits than people type.
                    case[i] = inputs.dice.uniform(-100, 100)
                elif not i and draw < 0.5 and isinstance(case[i], int):
                    # Kosika has one kind of number: 2.0 is 2, also in a text.
                    case[i] = float(case[i])
                elif not i and draw < 0.53:
                    # 0 / -3 is this, and Kosika writes it as 0.
                    case[i] = -0.0
            if method.receiver == "$array" and method.name == "unique":
                case[0] = case[0] + case[0][:2]
            cases.append(case)
        found.append((kinds, cases))
    return found


def _originals(method: Method, cases: list) -> list[dict[str, Any]]:
    names = [name for name, _ in method.parameters]
    return [
        _attempt(lambda: call_method(method, given[0], dict(zip(names, given[1:]))))
        for given in cases
    ]


def prove_phrase(language: str, name: str, body: str, seed: int = 1) -> Proof:
    """Whether a phrase does what the built-in method does."""

    method = PHRASES[name]
    made = phrase(method, body)
    refused = unsafe(language, body, [p["name"] for p in made["parameters"]])
    if refused:
        return Proof(False, 0, 0, refused)
    code = _ask_expert(
        "xp_program",
        job={
            "language": language,
            "records": [],
            "choices": [],
            "functions": [],
            "phrases": [made],
        },
    )
    total = Proof(True, 0, 0)
    for kinds, cases in phrase_cases(method, seed):
        said, problem = _run(language, code, name, kinds, cases, True)
        if problem:
            return Proof(False, 0, 0, "Your function: " + problem)
        right = _originals(method, cases)
        proof = _compare(
            language,
            cases,
            right,
            said,
            _shown(name),
            language == "go" and name in _LAST_DIGIT,
            name in _ZEROS,
        )
        if method.returns == "Bool" and len({str(o.get("value")) for o in right}) < 2:
            return Proof(False, 0, 0, "The inputs only ever give one answer")
        total.answered += proof.answered
        total.failed += proof.failed
        if not proof.same:
            return proof
    return total


def lesson(
    language: str, name: str, meaning: str, wrong: str = "", seed: int = 1
) -> str:
    """The question for a teacher, with a few of the inputs as examples."""

    method = PHRASES[name]
    show = _shown(name)
    lines: list[str] = []
    fails = 0
    for _, cases in phrase_cases(method, seed):
        room = len(lines) + 4
        for given, right in zip(cases, _originals(method, cases)):
            if len(lines) >= room:
                break
            if "value" in right:
                text = json.dumps(right["value"], ensure_ascii=False)
                line = f"{show(given)} gives {text}"
            elif fails == 0:
                line, fails = f"{show(given)} fails", 1
            else:
                continue
            if line not in lines:
                lines.append(line)
    return _ask_expert(
        "xp_lesson",
        language=language,
        phrase=phrase(method, ""),
        meaning=meaning,
        shown=lines,
        wrong=wrong,
    )


def taught_body(language: str, answer: str) -> str:
    return _ask_expert("xp_body", language=language, answer=answer)


# -------------------------------------------- what a teacher may not write


_PYTHON_NAMES = {
    "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int",
    "isinstance", "len", "list", "map", "max", "min", "ord", "chr", "range",
    "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip", "math",
    "re", "ValueError", "TypeError", "IndexError", "Exception", "True", "False", "None",
}  # fmt: skip
_GO_PACKAGES = {
    "strings",
    "math",
    "big",
    "sort",
    "strconv",
    "slices",
    "unicode",
    "utf8",
}


def unsafe(language: str, body: str, parameters: Iterable[str] = ()) -> str:
    """Why a taught phrase will not even be tried, or "". A phrase works on
    the values it is given; it has no business with files, the network,
    other programs or the inside of the language."""

    if not body.strip():
        return "There was no function in the answer."
    if len(body) > 4000:
        return "The function is too long."
    if language == "python":
        return _unsafe_python(body, set(parameters))
    bare = re.sub(r'"(?:\\.|[^"\\\n])*"|`[^`]*`|\'(?:\\.|[^\'\\\n])+\'', '""', body)
    bare = re.sub(r"//[^\n]*", "", bare)
    if "/*" in bare or "`" in bare:
        return "Leave out block comments."
    word = re.search(r"\b(import|go|unsafe|package|select|chan|print|println)\b", bare)
    if word:
        return f"The function may not use {word.group()!r}."
    made = set(re.findall(r"\b([A-Za-z_]\w*)\s*(?:,\s*\w+\s*)*:=", bare))
    for owner in re.findall(r"(?<![\w.)\]])([A-Za-z_]\w*)\s*\.\s*[A-Z]\w*", bare):
        if owner not in _GO_PACKAGES and owner not in made and owner != "self":
            return f"The function may not use {owner!r}."
    # A body that closes its function could add declarations of its own.
    level = 0
    for sign in bare:
        level += (sign == "{") - (sign == "}")
        if level < 0:
            return "The braces do not match."
    return "" if level == 0 else "The braces do not match."


def _unsafe_python(body: str, parameters: set[str]) -> str:
    source = "def made():\n" + "\n".join("    " + line for line in body.split("\n"))
    try:
        tree = python_ast.parse(source)
    except (SyntaxError, ValueError) as problem:
        return f"The function does not parse: {problem}."
    if len(tree.body) != 1:
        return "Answer with one function."
    refused = (
        python_ast.Import, python_ast.ImportFrom, python_ast.Global,
        python_ast.Nonlocal, python_ast.ClassDef, python_ast.With,
        python_ast.AsyncFunctionDef, python_ast.Await, python_ast.Delete,
        python_ast.Yield, python_ast.YieldFrom,
    )  # fmt: skip
    own = (
        parameters
        | {
            node.id
            for node in python_ast.walk(tree)
            if isinstance(node, python_ast.Name)
            and isinstance(node.ctx, python_ast.Store)
        }
        | {
            node.arg
            for node in python_ast.walk(tree)
            if isinstance(node, python_ast.arg)
        }
    )
    for node in python_ast.walk(tree):
        if isinstance(node, refused):
            return f"The function may not use {type(node).__name__}."
        if isinstance(node, python_ast.Attribute) and (
            node.attr.startswith("_") or node.attr in ("format", "format_map")
        ):
            return f"The function may not use {node.attr!r}."
        if (
            isinstance(node, python_ast.Attribute)
            and node.attr == "is_integer"
            and not (
                isinstance(node.value, python_ast.Call)
                and isinstance(node.value.func, python_ast.Name)
                and node.value.func.id == "float"
            )
        ):
            return (
                "Before Python 3.12 only a float has is_integer: float(x).is_integer()."
            )
        if isinstance(node, python_ast.Name) and node.id.startswith("__"):
            return f"The function may not use {node.id!r}."
        if (
            isinstance(node, python_ast.Name)
            and isinstance(node.ctx, python_ast.Load)
            and node.id not in _PYTHON_NAMES | own
        ):
            return f"The function may not use {node.id!r}."
    return ""


#: What a teacher is told a method does. The examples say the rest.
MEANINGS = {
    "text_length": "Count the characters.",
    "text_upper": "Make every letter a capital.",
    "text_lower": "Make every letter small.",
    "text_trim": "Take white space off both ends.",
    "text_contains": "Say whether `part` is somewhere in the text.",
    "text_starts_with": "Say whether the text starts with `prefix`.",
    "text_ends_with": "Say whether the text ends with `suffix`.",
    "text_split": "Cut the text at every separator. An empty separator fails.",
    "text_slice": "The characters from position `start` up to, not including, `end`. "
    "Fails unless both are whole and 0 <= start <= end <= the length.",
    "text_is_empty": "Say whether the text has no characters.",
    "text_take": "The first `count` characters, or all when there are fewer. "
    "Fails when `count` is negative or not whole.",
    "text_drop": "The text without its first `count` characters. "
    "Fails when `count` is negative or not whole.",
    "text_words": "The words, cut at any run of white space, with no empty ones.",
    "text_replace": "Put `new` in place of every `old`. An empty `old` fails.",
    "text_to_number": "Read a number such as 12, -3.5 or 1e3, with white space around it "
    "allowed. Nothing when the text is not exactly one number.",
    "text_index_of": "The position, in characters, of the first `part`, or nothing. "
    "An empty `part` fails.",
    "text_chars": "Each character as a text of its own.",
    "text_lines": "The lines without their line ends. A line end at the very end adds "
    "no empty line.",
    "text_pad_left": "Put `fill` in front until the text has `width` characters. Fails "
    "unless `width` is whole and not negative and `fill` is exactly one character.",
    "text_trim_marks": "Take every white space and every character that is in `marks` off "
    "both ends.",
    "text_repeat": "The text `times` times over. Fails when `times` is negative or not "
    "whole.",
    "text_pad_right": "Put `fill` behind until the text has `width` characters. Fails "
    "unless `width` is whole and not negative and `fill` is exactly one character.",
    "text_trim_start": "Take white space off the start only.",
    "text_trim_end": "Take white space off the end only.",
    "text_capitalize": "Make the first character a capital and all the others small.",
    "text_title": "Cut at each single space, make the first character of every piece a "
    "capital and its others small, and join the pieces with one space again.",
    "text_count": "How often `part` is in the text, without overlaps. An empty `part` "
    "fails.",
    "text_reverse": "The characters in the opposite order.",
    "text_first_word": "The first word, cut at white space, or an empty text when there "
    "is none.",
    "text_truncate": "The text when it has at most `most` characters. Otherwise its first "
    "`most` - 1 characters and then the one character \u2026. Fails when `most` is not "
    "whole or is below 1.",
    "text_is_upper_letter": "Say whether the text is exactly one letter from A to Z.",
    "text_is_hex_colour": "Say whether the text is # and then exactly 3 or exactly 6 "
    "characters from 0-9, a-f and A-F.",
    "number_floor": "The nearest whole number below.",
    "number_ceil": "The nearest whole number above.",
    "number_round": "The nearest whole number; a half goes up, so -2.5 gives -2.",
    "number_abs": "The number without its sign.",
    "number_min": "The smaller of the two.",
    "number_max": "The larger of the two.",
    "number_sign": "-1, 0 or 1.",
    "number_is_whole": "Say whether there is nothing after the decimal point.",
    "number_to": "The whole numbers from this one to `end`, both included; none when "
    "`end` is smaller. Fails when either is not whole.",
    "number_until": "The whole numbers from this one up to, not including, `end`; none "
    "when `end` is not larger. Fails when either is not whole.",
    "number_sqrt": "The square root, rounded to 9 decimals. A negative number fails.",
    "number_sin": "The sine of an angle in degrees, rounded to 9 decimals.",
    "number_cos": "The cosine of an angle in degrees, rounded to 9 decimals.",
    "number_to_text": "The number as text. A whole number has no decimal point; any "
    "other is written as short as it can be.",
    "number_to_fixed": "The number as text with exactly `digits` decimals. Fails unless "
    "`digits` is whole and from 0 to 20.",
    "number_power": "The number raised to a power, rounded to 9 decimals unless both are "
    "whole. Fails when the exponent is above 1000 or below -1000, when 0 is raised to a "
    "negative power, or when a negative number is raised to one that is not whole.",
    "number_log": "The natural logarithm, rounded to 9 decimals. Fails unless the number "
    "is above zero.",
    "number_exp": "e raised to this number, rounded to 9 decimals.",
    "number_clamp": "The number, kept between `low` and `high`. Fails when low > high.",
    "list_length": "Count the items.",
    "list_append": "A new list with `item` at the end.",
    "list_concat": "A new list: the items of this one, then those of `other`.",
    "list_reverse": "A new list in the opposite order.",
    "list_unique": "Each item once, in the order they first come.",
    "list_slice": "The items from position `start` up to, not including, `end`. Fails "
    "unless both are whole and 0 <= start <= end <= the length.",
    "list_set": "A new list with the item at position `key` changed to `value`. Fails "
    "when `key` is not a whole position in the list.",
    "list_first": "The first item, or nothing.",
    "list_last": "The last item, or nothing.",
    "list_contains": "Say whether `item` is in the list.",
    "list_index_of": "The position of the first `item`, or nothing.",
    "list_count": "How many items are the same as `item`.",
    "list_is_empty": "Say whether there are no items.",
    "list_take": "The first `count` items, or all when there are fewer. Fails when "
    "`count` is negative or not whole.",
    "list_drop": "The list without its first `count` items. Fails when `count` is "
    "negative or not whole.",
    "numbers_sort": "A new list, smallest first.",
    "numbers_sum": "All the numbers added up.",
    "numbers_min": "The smallest number, or nothing when the list is empty.",
    "numbers_max": "The largest number, or nothing when the list is empty.",
    "numbers_average": "The sum divided by the count, or nothing when the list is empty.",
    "texts_sort": "A new list in the order of the characters' code numbers.",
    "texts_join": "One text, with `separator` between the items.",
    "maybe_or": "The value, or the default when there is none.",
    "maybe_exists": "Say whether there is a value.",
    "maybe_value": "The value. Fails when there is none.",
}


@dataclasses.dataclass
class Lesson:
    name: str
    body: str
    tries: int
    proof: Proof


def teach(
    language: str, name: str, ask: Callable[[str], str], tries: int = 3
) -> Lesson:
    """Ask a teacher for one phrase, and mark every answer. `body` is empty
    when no answer was right."""

    wrong = ""
    proof = Proof(False, 0, 0, "nothing was asked")
    for turn in range(1, tries + 1):
        body = taught_body(language, ask(lesson(language, name, MEANINGS[name], wrong)))
        # Forty inputs let two wrong Go phrases of the first 107 through, so an
        # answer that passes is tried on three more sets.
        for seed in range(1, 5):
            proof = prove_phrase(language, name, body, seed)
            if not proof.same:
                break
        else:
            return Lesson(name, body, turn, proof)
        wrong = proof.problem
    return Lesson(name, "", tries, proof)
