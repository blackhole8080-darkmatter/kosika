"""Python functions read into Kosika. See reading.py for what a reading is."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .experts import NotYet
from .reading import (
    ADD,
    ATOM,
    COMPARE,
    ENGLISH,
    HELPERS,
    MINUS,
    OR,
    TIMES,
    WHOLE,
    E,
    Read,
    Reading,
    Record,
    Writer,
    is_number,
    is_text,
    joined,
    kosika_type,
    number,
    prove,
    quoted,
)

#: How often a function that calls itself may do so. Kosika's own highest.
DEEPEST = 128
_LOOPS = (ast.For, ast.While)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
_CHANGES = {"append", "extend", "pop", "insert", "sort", "reverse", "add", "clear",
            "remove", "update", "setdefault", "popitem", "discard"}  # fmt: skip
_CACHES = {"cache", "lru_cache", "functools.cache", "functools.lru_cache"}


class Module:
    """What a file declares that its functions may use."""

    def __init__(self, source: str) -> None:
        self.tree = ast.parse(source)
        self.functions: dict[str, ast.FunctionDef] = {}
        self.records: dict[str, Record] = {}
        self.classes: dict[str, ast.ClassDef] = {}
        self.constants: dict[str, Any] = {}
        changed = set()
        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef):
                self.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                self._class(node)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value:
                targets = (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                )
                for target in targets:
                    if isinstance(target, ast.Name):
                        if target.id in self.constants:
                            changed.add(target.id)
                        try:
                            self.constants[target.id] = ast.literal_eval(node.value)
                        except (ValueError, TypeError, SyntaxError, MemoryError):
                            changed.add(target.id)
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Global):
                changed.update(node.names)
        for name in changed:
            self.constants.pop(name, None)

    def _class(self, node: ast.ClassDef) -> None:
        marks = [ast.unparse(mark).split("(")[0] for mark in node.decorator_list]
        if marks not in (["dataclass"], ["dataclasses.dataclass"]) or node.bases:
            return
        fields = {}
        for line in node.body:
            if isinstance(line, ast.AnnAssign) and isinstance(line.target, ast.Name):
                if line.value is not None:
                    return
                try:
                    fields[line.target.id] = self.type(line.annotation)
                except NotYet:
                    return
            elif not (
                isinstance(line, ast.Expr) and isinstance(line.value, ast.Constant)
            ):
                return
        if fields and node.name[:1].isupper():
            self.records[node.name] = Record(node.name, fields)
            self.classes[node.name] = node

    def type(self, node: ast.expr | None) -> str:
        if node is None:
            raise NotYet("a parameter or a result with no type written")
        if isinstance(node, ast.Constant):
            if node.value is None:
                return "Null"
            if isinstance(node.value, str):
                try:
                    return self.type(ast.parse(node.value, mode="eval").body)
                except SyntaxError:
                    pass
        plain = {"int": "Int", "float": "Float", "str": "Text", "bool": "Bool"}
        if isinstance(node, ast.Name):
            if node.id in plain:
                return plain[node.id]
            if node.id in self.records:
                return node.id
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return joined(self.type(node.left), self.type(node.right))
        if isinstance(node, ast.Subscript):
            outer = ast.unparse(node.value).split(".")[-1]
            inner = node.slice
            parts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            if outer in ("list", "List", "Sequence", "Iterable", "Collection"):
                return self.type(parts[0]) + "[]"
            if outer in ("set", "Set", "frozenset", "AbstractSet"):
                return self.type(parts[0]) + "<>"
            if outer in ("tuple", "Tuple"):
                kept = [p for p in parts if not _dots(p)]
                kinds = {self.type(p) for p in kept}
                if len(kinds) == 1:
                    return kinds.pop() + (
                        "[]" if len(kept) < len(parts) else f"[]#{len(kept)}"
                    )
                raise NotYet("a tuple of different types")
            if outer in ("dict", "Dict", "Mapping") and len(parts) == 2:
                if self.type(parts[0]) != "Text":
                    raise NotYet("a dict whose keys are not text")
                return self.type(parts[1]) + "{}"
            if outer == "Optional":
                return joined(self.type(parts[0]), "Null")
            if outer == "Union":
                kind = self.type(parts[0])
                for part in parts[1:]:
                    kind = joined(kind, self.type(part))
                return kind
        raise NotYet(f"the type {ast.unparse(node)}")


def _dots(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is Ellipsis


def _ends(body: list[ast.stmt]) -> bool:
    """Whether a block always returns or fails."""

    if not body:
        return False
    last = body[-1]
    if isinstance(last, (ast.Return, ast.Raise)):
        return True
    if isinstance(last, ast.If):
        return _ends(last.body) and _ends(last.orelse)
    if isinstance(last, ast.Try):
        return _ends(last.body) and all(_ends(h.body) for h in last.handlers)
    if isinstance(last, (ast.With, ast.Match)):
        return True  # refused by name when the line itself is read
    if (
        isinstance(last, ast.While)
        and isinstance(last.test, ast.Constant)
        and last.test.value
    ):
        return not any(isinstance(n, ast.Break) for n in ast.walk(last))
    return False


def _flat(body: list[ast.stmt]) -> list[ast.stmt]:
    """`if a: return x else: return y` as an early return, then the rest: a
    Kosika function ends with a `return` that is not inside anything."""

    if (
        body
        and isinstance(body[-1], ast.If)
        and body[-1].orelse
        and _ends(body[-1].body)
    ):
        last = body[-1]
        first = ast.If(test=last.test, body=last.body, orelse=[])
        return [*body[:-1], first, *_flat(last.orelse)]
    return body


def _root(node: ast.AST) -> str | None:
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


class _Function:
    def __init__(
        self,
        module: Module,
        node: ast.FunctionDef,
        hints: dict[str, str],
        strict: bool,
        careful: bool = False,
    ):
        self.module, self.node, self.strict = module, node, strict
        #: Places in a list may be below zero, so every one is checked.
        self.careful = careful
        self.out = Writer()
        self.hints = hints
        self.types: dict[str, str] = {}
        self.calls: list[str] = []
        self.used: set[str] = set()
        self.early: list[str] = []
        self.sets: set[str] = set()
        for name in module.functions:
            self.out.taken.add(name)
        self.stores: dict[str, int] = {}
        self.changed: set[str] = set()
        for part in ast.walk(node):
            if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store):
                self.stores[part.id] = self.stores.get(part.id, 0) + 1
            if isinstance(part, ast.Subscript) and isinstance(part.ctx, ast.Store):
                self.changed.add(_root(part) or "")
            if (
                isinstance(part, ast.Call)
                and isinstance(part.func, ast.Attribute)
                and part.func.attr in _CHANGES
            ):
                self.changed.add(_root(part.func.value) or "")
            if isinstance(part, (ast.Attribute, ast.Delete)) and isinstance(
                getattr(part, "ctx", ast.Store()), ast.Store
            ):
                raise NotYet("changing a record in place, or deleting")

    # the whole function

    def read(self) -> str:
        node, module, out = self.node, self.module, self.out
        if any(
            ast.unparse(d).split("(")[0] not in _CACHES for d in node.decorator_list
        ):
            raise NotYet("a decorator")
        given = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        if node.args.vararg or node.args.kwarg:
            raise NotYet("*args or **kwargs")
        parts = []
        body = [s for s in node.body if not _words_only(s)]
        for one in given:
            kind = module.type(one.annotation)
            if "#" in kind or "<>" in kind:
                raise NotYet("a tuple or a set as a parameter")
            if one.arg in self.changed and one.arg not in self.stores:
                raise NotYet(f"changing {one.arg}, which belongs to the caller")
            name = out.name(one.arg)
            parts.append(f"{name}: {kosika_type(kind)}")
            self.types[one.arg] = kind
            out.scopes[0][one.arg] = kind
            if one.arg in self.stores:
                kind = self.types[one.arg] = joined(kind, self.hints.get(one.arg, kind))
                own = out.fresh(one.arg)
                out.names[one.arg] = own
                out.say(f"var {own}: {kosika_type(kind)} = {name}")
        self.result = module.type(node.returns).split("#")[0]
        if "<>" in self.result:
            raise NotYet("a set as the result")
        if self.result == "Null":
            raise NotYet("a function that returns nothing")
        body = _flat(body)
        self.hoist(body)
        self.lines(body)
        if not out.lines or not out.lines[-1].startswith("  return "):
            if _ends(body):
                out.say(f"return {out.nothing_yet(self.result, module.records)}")
            elif self.result.endswith("?"):
                out.say("return null")
            else:
                raise NotYet("a way through that returns nothing")
        head = f"fn {node.name}({', '.join(parts)}) -> {kosika_type(self.result)}"
        if node.name in self.calls:
            head += f" recurse {DEEPEST}"
        note = ast.get_docstring(node) or ""
        first = note.strip().split("\n")[0].strip()
        comment = f"// {first}\n" if first else ""
        return comment + "\n".join([head + " {", *self.early, *out.lines, "}"])

    def hoist(self, body: list[ast.stmt]) -> None:
        """Python's names live in the whole function, Kosika's in their block.
        One that is first given inside a block and used outside it is
        declared at the top."""

        outside: set[str] = set()

        def names(node: ast.AST, bound: frozenset[str]) -> set[str]:
            if isinstance(node, (ast.For, *_COMPREHENSIONS)):
                targets = (
                    [node.target]
                    if isinstance(node, ast.For)
                    else [g.target for g in node.generators]
                )
                bound = bound | {
                    n.id
                    for t in targets
                    for n in ast.walk(t)
                    if isinstance(n, ast.Name)
                }
            if isinstance(node, ast.Name):
                return set() if node.id in bound else {node.id}
            found: set[str] = set()
            for child in ast.iter_child_nodes(node):
                found |= names(child, bound)
            return found

        def look(block: list[ast.stmt], known: set[str]) -> None:
            known = set(known)
            for at, line in enumerate(block):
                inner = [getattr(line, part, []) for part in ("body", "orelse")]
                if any(inner):
                    elsewhere: set[str] = set()
                    for other in [*block[:at], *block[at + 1 :]]:
                        elsewhere |= names(other, frozenset())
                    head = getattr(line, "test", None)
                    if head is not None:
                        elsewhere |= names(head, frozenset())
                    for part in inner:
                        rest = elsewhere.union(
                            *(
                                names(s, frozenset())
                                for o in inner
                                if o is not part
                                for s in o
                            )
                        )
                        for piece in part:
                            for one in ast.walk(piece):
                                if (
                                    isinstance(one, ast.Name)
                                    and isinstance(one.ctx, ast.Store)
                                    and one.id in rest
                                    and one.id not in known
                                ):
                                    outside.add(one.id)
                        look(part, known | outside)
                    if isinstance(line, ast.For):
                        for one in ast.walk(line.target):
                            if (
                                isinstance(one, ast.Name)
                                and one.id in elsewhere
                                and one.id not in known
                            ):
                                outside.add(one.id)
                for one in ast.walk(line) if not any(inner) else ():
                    if isinstance(one, ast.Name) and isinstance(one.ctx, ast.Store):
                        known.add(one.id)

        look(body, set(self.types))
        for name in sorted(outside):
            kind = self.hints.get(name, "Unknown")
            if "Unknown" in kind or kind == "Null":
                if self.strict:
                    raise NotYet(f"the type of {name}")
                self.declare(name, "Unknown")
                continue
            start = self.out.nothing_yet(kind, self.module.records)
            self.declare(name, kind)
            self.out.say(f"var {self.out.name(name)}: {kosika_type(kind)} = {start}")

    def declare(self, name: str, kind: str) -> None:
        self.out.scopes[-1][name] = kind
        self.types[name] = kind

    # statements

    def lines(self, body: list[ast.stmt]) -> None:
        for line in body:
            try:
                self.line(line)
            except NotYet:
                if self.strict:
                    raise

    def line(self, node: ast.stmt) -> None:
        out = self.out
        if isinstance(node, ast.Pass) or _words_only(node):
            return
        if isinstance(node, ast.Return):
            if node.value is None:
                out.say("return null")
                return
            value = self.value(node.value, self.result)
            out.say(f"return {self.fit(value, self.result).text}")
        elif isinstance(node, ast.Assign):
            if len(node.targets) != 1:
                value = self.value(node.value)
                if not is_number(value.type) and value.type not in ("Text", "Bool"):
                    raise NotYet("one list given two names")
                for target in node.targets:
                    self.store(target, value)
                return
            self.assign(node.targets[0], node.value)
        elif isinstance(node, ast.AnnAssign):
            if node.value is None:
                return
            kind = self.module.type(node.annotation).split("#")[0]
            if isinstance(node.target, ast.Name):
                self.hint(node.target.id, kind)
            self.store(node.target, self.value(node.value, kind))
        elif isinstance(node, ast.AugAssign):
            old = self.value(_loaded(node.target))
            new = self.operate(node.op, old, self.value(node.value, old.type))
            self.store(node.target, new)
        elif isinstance(node, ast.If):
            with out.block(f"if {self.test(node.test).text}"):
                self.lines(node.body)
            if node.orelse:
                out.lines.pop()
                with out.block("} else"):
                    self.lines(node.orelse)
        elif isinstance(node, ast.While):
            if node.orelse:
                raise NotYet("while with else")
            with out.block(f"while {self.test(node.test).text}"):
                self.lines(node.body)
        elif isinstance(node, ast.For):
            self.loop(node)
        elif isinstance(node, ast.Break):
            out.say("break")
        elif isinstance(node, ast.Continue):
            out.say("continue")
        elif isinstance(node, ast.Raise):
            said = self.problem(node.exc)
            out.say(f"fail {said}" if said.startswith('"') else f'fail "" + {said}')
        elif isinstance(node, ast.Assert):
            with out.block(f"if {out.negated(self.test(node.test)).text}"):
                out.say('fail "an assertion does not hold"')
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            self.change(node.value)
        elif isinstance(node, ast.Try):
            self.attempt(node)
        elif (
            isinstance(node, (ast.Import, ast.ImportFrom))
            and ast.unparse(node) == "import math"
        ):
            return
        else:
            raise NotYet(_plainly(node))

    def attempt(self, node: ast.Try) -> None:
        """`try: return a  except E: return b`, which Kosika has as a value."""

        if (
            len(node.body) != 1
            or len(node.handlers) != 1
            or node.orelse
            or node.finalbody
        ):
            raise NotYet("try")
        does, other = node.body[0], node.handlers[0].body
        if (
            len(other) == 1
            and isinstance(does, ast.Return)
            and isinstance(other[0], ast.Return)
            and does.value
            and other[0].value
        ):
            pair, want = (does.value, other[0].value), self.result
        elif (
            len(other) == 1
            and isinstance(does, ast.Assign)
            and isinstance(other[0], ast.Assign)
            and ast.unparse(does.targets[0]) == ast.unparse(other[0].targets[0])
        ):
            pair, want = (does.value, other[0].value), ""
        else:
            raise NotYet("try")
        first, second = (self.value(v, want) for v in pair)
        if want:
            first, second = self.fit(first, want), self.fit(second, want)
        made = E(
            f"try {{ {first.text} }} otherwise {{ {second.text} }}",
            joined(first.type, second.type),
            WHOLE,
        )
        if want:
            self.out.say(f"return {made.text}")
        else:
            assert isinstance(does, ast.Assign)
            self.store(does.targets[0], made)

    def problem(self, node: ast.expr | None) -> str:
        if isinstance(node, ast.Call) and node.args:
            try:
                said = self.value(node.args[0])
                if is_text(said.type):
                    return said.text
            except NotYet:
                pass
        name = ast.unparse(node).split("(")[0] if node is not None else "a problem"
        return quoted(name)

    def assign(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(
                target.elts
            ):
                # Every right side is worked out before any name changes.
                made = [self.value(v) for v in value.elts]
                if len(made) > 1:
                    kept = []
                    for one in made:
                        name = self.out.fresh("kept")
                        told = (
                            f": {kosika_type(one.type)}"
                            if one.type.endswith(("[]", "{}", "?"))
                            and "Unknown" not in one.type
                            else ""
                        )
                        self.out.say(f"let {name}{told} = {one.text}")
                        kept.append(E(name, one.type))
                    made = kept
                for part, one in zip(target.elts, made):
                    self.store(part, one)
                return
            whole = self.value(value)
            if not whole.type.endswith("[]"):
                raise NotYet("taking a value apart")
            name = self.out.fresh("parts")
            self.out.say(f"let {name} = {whole.text}")
            wrong = f"if {name}.length() != {len(target.elts)}"
            with self.out.block(wrong):
                self.out.say('fail "a list of another length was expected"')
            for at, part in enumerate(target.elts):
                self.store(part, E(f"{name}[{at}]", whole.type[:-2]))
            return
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Attribute)
            and value.func.attr == "pop"
        ):
            taken, rest = self.popped(value)
            name = self.out.fresh("taken")
            self.out.say(f"let {name} = {taken.text}")
            self.store(_stored(value.func.value), rest)
            self.store(target, E(name, taken.type))
            return
        want = self.hints.get(target.id, "") if isinstance(target, ast.Name) else ""
        made = self.value(value, want)
        source = _root(value) if isinstance(value, (ast.Name, ast.Subscript)) else None
        if (
            source
            and made.type.endswith(("[]", "{}", "<>"))
            and {source, _root(target)} & self.changed
        ):
            raise NotYet("two names for one list that changes")
        self.store(target, made)

    def hint(self, name: str, kind: str) -> None:
        self.hints[name] = joined(self.hints.get(name, "Unknown"), kind)

    def store(self, target: ast.expr, value: E) -> None:
        out = self.out
        if isinstance(target, ast.Name):
            name = target.id
            if name in self.module.constants and name not in self.stores:
                raise NotYet("changing a constant")
            self.hint(name, value.type)
            kind = self.hints[name]
            if self.strict and kind == "Null":
                raise NotYet(f"{name}, which is only ever nothing")
            if out.known(name) is not None:
                self.types[name] = joined(self.types.get(name, kind), kind)
                out.say(f"{out.name(name)} = {self.fit(value, kind).text}")
                return
            word = (
                "var" if self.stores.get(name, 0) > 1 or name in self.changed else "let"
            )
            written = self.fit(value, kind)
            own = out.name(name)
            told = kind.endswith(("?", "[]", "{}", "<>")) or kind in self.module.records
            said = (
                f": {kosika_type(kind)}"
                if told and (self.strict or "Unknown" not in kind)
                else ""
            )
            out.say(f"{word} {own}{said} = {written.text}")
            self.declare(name, kind)
            return
        if isinstance(target, ast.Subscript):
            held = self.value(_loaded(target.value))
            if held.type.endswith("{}"):
                key = self.value(target.slice)
                if not is_text(key.type):
                    raise NotYet("a dict whose keys are not text")
                self.learn(target.value, value.type + "{}")
                self.put(target.value, held, key, self.fit(value, held.type[:-2]))
                return
            if held.type.endswith("[]") and not isinstance(target.slice, ast.Slice):
                self.learn(target.value, value.type + "[]")
                self.put(
                    target.value,
                    held,
                    self.index(held, target.slice),
                    self.fit(value, held.type[:-2]),
                )
                return
        raise NotYet(f"giving a value to {ast.unparse(target)}")

    def put(self, where: ast.expr, held: E, key: E, value: E) -> None:
        if isinstance(where, ast.Name):
            self.out.say(f"{self.out.name(where.id)}[{key.text}] = {value.text}")
            return
        name = self.out.fresh("row")
        self.out.say(f"var {name} = {held.text}")
        self.out.say(f"{name}[{key.text}] = {value.text}")
        self.store(where, E(name, held.type))

    def learn(self, where: ast.expr, kind: str) -> None:
        """What is put into a list says what the list holds."""

        if isinstance(where, ast.Name):
            self.hint(where.id, kind)
            self.types[where.id] = self.hints[where.id]
        elif isinstance(where, ast.Subscript):
            outer = self.value(_loaded(where.value)).type
            self.learn(where.value, kind + outer[-2:])

    def change(self, call: ast.Call) -> None:
        """A line that is only a call: it must change something."""

        if (
            not isinstance(call.func, ast.Attribute)
            or call.keywords
            and call.func.attr != "sort"
        ):
            raise NotYet(f"the call {ast.unparse(call.func)}")
        where, does = call.func.value, call.func.attr
        held = self.value(where)
        given = [self.value(a) for a in call.args] if does != "pop" else []
        out = self.out
        if held.type.endswith("[]"):
            if does == "append" and len(given) == 1:
                self.learn(where, given[0].type + "[]")
                held = self.value(where)
                new = out.method(
                    held, "append", held.type, item=self.fit(given[0], held.type[:-2])
                )
            elif does == "extend" and len(given) == 1:
                self.learn(where, given[0].type.split("#")[0])
                new = out.add(self.value(where), self.letters(given[0]))
            elif does == "pop":
                new = self.popped(call)[1]
            elif does == "reverse" and not given:
                new = out.method(held, "reverse", held.type)
            elif does == "clear" and not given:
                new = E("[]", held.type)
            elif does == "sort" and not given:
                new = self.sort(held, call.keywords)
            elif does == "insert" and len(given) == 2 and given[0].text == "0":
                self.learn(where, given[1].type + "[]")
                new = out.method(
                    E(f"[{given[1].text}]", held.type), "concat", held.type, other=held
                )
            else:
                raise NotYet(f"list.{does}")
        elif held.type.endswith("<>") and does == "add" and len(given) == 1:
            self.learn(where, given[0].type + "<>")
            held = self.value(where)
            with out.block(
                f"if not {out.method(held, 'contains', 'Bool', item=given[0]).text}"
            ):
                self.store(
                    _stored(where), out.method(held, "append", held.type, item=given[0])
                )
            return
        else:
            raise NotYet(f"the call {ast.unparse(call.func)}")
        self.store(_stored(where), new)

    def popped(self, call: ast.Call) -> tuple[E, E]:
        out = self.out
        assert isinstance(call.func, ast.Attribute)
        held = self.value(call.func.value)
        if not held.type.endswith("[]") or len(call.args) > 1:
            raise NotYet("pop")
        first = len(call.args) == 1 and ast.unparse(call.args[0]) == "0"
        if call.args and not first and ast.unparse(call.args[0]) != "-1":
            raise NotYet("pop from the middle")
        taken = out.method(
            out.method(held, "first" if first else "last", held.type[:-2] + "?"),
            "value",
            held.type[:-2],
        )
        if first:
            return taken, out.method(held, "drop", held.type, count=number(1))
        size = E(f"({held.at(ATOM)}.length() - 1).max(0)", "Int")
        return taken, out.method(held, "take", held.type, count=size)

    def loop(self, node: ast.For) -> None:
        if node.orelse:
            raise NotYet("for with else")
        out = self.out
        inner = {
            n.id
            for s in node.body
            for n in ast.walk(s)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        }
        source, before, kinds = self.source(node.iter, node.target)
        with out.block(f"for {source}"):
            for line in before:
                out.say(line)
            for theirs, ours, kind in kinds:
                if out.known(theirs) is not None:
                    self.hint(theirs, kind)
                    out.say(f"{out.name(theirs)} = {ours}")
                elif theirs in inner:
                    self.hint(theirs, kind)
                    own = out.fresh(theirs)
                    out.names[theirs] = own
                    out.say(f"var {own} = {ours}")
                    self.declare(theirs, self.hints[theirs])
                else:
                    out.names[theirs] = ours
                    self.declare(theirs, kind)
            self.lines(node.body)

    def source(
        self, over: ast.expr, target: ast.expr
    ) -> tuple[str, list[str], list[tuple[str, str, str]]]:
        """`x in xs`, the lines that begin the body, and the names given."""

        out = self.out
        single = target.id if isinstance(target, ast.Name) else None
        call = ast.unparse(over.func) if isinstance(over, ast.Call) else ""
        if call == "range" and single and isinstance(over, ast.Call):
            given = [self.whole(a) for a in over.args]
            start = given[0] if len(given) > 1 else number(0)
            end = given[1] if len(given) > 1 else given[0]
            if len(given) == 3:
                step = given[2]
                turn, own = out.fresh("turn"), out.fresh(single)
                many = f"(({end.at(ADD)} - {start.at(TIMES)}) / {step.at(MINUS)}).ceil().max(0)"
                return (
                    f"{turn} in 0 until {many}",
                    [f"let {own} = {start.at(ADD)} + {turn} * {step.at(MINUS)}"],
                    [(single, own, "Int")],
                )
            own = out.fresh(single)
            return (
                f"{own} in {start.at(ADD)} until {end.at(ADD)}",
                [],
                [(single, own, "Int")],
            )
        pair = (
            target.elts
            if isinstance(target, ast.Tuple) and len(target.elts) == 2
            else None
        )
        names = [p.id for p in pair if isinstance(p, ast.Name)] if pair else []
        if call == "enumerate" and isinstance(over, ast.Call) and len(names) == 2:
            held = self.keep(self.letters(self.value(over.args[0])), "items")
            at, one = out.fresh(names[0]), out.fresh(names[1])
            lines = [f"let {one} = {held.text}[{at}]"]
            shown = at
            begin = (
                over.args[1]
                if len(over.args) > 1
                else next((k.value for k in over.keywords if k.arg == "start"), None)
            )
            if begin is not None:
                shown = out.fresh(names[0])
                lines.append(f"let {shown} = {at} + {self.whole(begin).at(TIMES)}")
            return (
                f"{at} in 0 until {held.text}.length()",
                lines,
                [(names[0], shown, "Int"), (names[1], one, held.type[:-2])],
            )
        if (
            call == "zip"
            and isinstance(over, ast.Call)
            and len(names) == len(over.args) == 2
            and not over.keywords
        ):
            both = [self.keep(self.letters(self.value(a)), "items") for a in over.args]
            at, own = out.fresh("at"), [out.fresh(n) for n in names]
            lines = [f"let {n} = {h.text}[{at}]" for n, h in zip(own, both)]
            most = f"{both[0].text}.length().min({both[1].text}.length())"
            return (
                f"{at} in 0 until {most}",
                lines,
                [(t, n, h.type[:-2]) for t, n, h in zip(names, own, both)],
            )
        if (
            call.endswith(".items")
            and len(names) == 2
            and isinstance(over, ast.Call)
            and isinstance(over.func, ast.Attribute)
        ):
            held = self.value(over.func.value)
            if held.type.endswith("{}"):
                held = self.keep(held, "entries")
                key, one = out.fresh(names[0]), out.fresh(names[1])
                line = f"let {one} = {held.text}.get(key: {key}).value()"
                return (
                    f"{key} in {held.text}.keys()",
                    [line],
                    [(names[0], key, "Text"), (names[1], one, held.type[:-2])],
                )
        held = self.letters(self.value(over))
        if single:
            own = out.fresh(single)
            return f"{own} in {held.at(ATOM)}", [], [(single, own, held.type[:-2])]
        if names and held.type.endswith("[][]"):
            part = out.fresh("pair")
            own = [out.fresh(n) for n in names]
            lines = [f"let {n} = {part}[{i}]" for i, n in enumerate(own)]
            return (
                f"{part} in {held.at(ATOM)}",
                lines,
                [(t, n, held.type[:-4]) for t, n in zip(names, own)],
            )
        raise NotYet("a loop over more than one name")

    def keep(self, value: E, like: str) -> E:
        """A name for a value that is used more than once."""

        if value.text.isidentifier():
            return value
        if self.in_expression:
            raise NotYet("a comprehension over something worked out")
        name = self.out.fresh(like)
        self.out.say(f"let {name} = {value.text}")
        return E(name, value.type)

    in_expression = 0

    # expressions

    def value(self, node: ast.expr, want: str = "") -> E:
        found = self._value(node, want)
        if self.strict and "Unknown" in found.type and found.text not in ("[]", "{}"):
            raise NotYet(f"the type of {ast.unparse(node)}")
        return found

    def fit(self, value: E, want: str) -> E:
        """A value where a type is wanted: a `T?` is opened for a `T`."""

        if (
            value.type.endswith("?")
            and not want.endswith("?")
            and want not in ("", "Unknown", "Null")
        ):
            return self.out.plain(value)
        if want and "Unknown" not in want and "Unknown" not in value.type:
            whole = joined(value.type, want)
            if whole.endswith("?") and not want.endswith("?"):
                raise NotYet("nothing where a value is needed")
            if is_text(value.type) and is_number(want):
                raise NotYet("text where a number is needed")
        return value

    def whole(self, node: ast.expr) -> E:
        value = self.out.plain(self.value(node))
        if value.type != "Int":
            raise NotYet(f"{ast.unparse(node)} as a whole number")
        return value

    def letters(self, value: E) -> E:
        value = self.out.plain(value)
        if is_text(value.type):
            return self.out.method(value, "chars", "Rune[]")
        if value.type.endswith("{}"):
            return self.out.method(value, "keys", "Text[]")
        if value.type.endswith("[]"):
            return value
        if value.type.endswith("<>"):
            raise NotYet("the order of a set")
        raise NotYet(f"going through a {value.type}")

    def test(self, node: ast.expr) -> E:
        try:
            # In a condition, `a and b` asks only whether both are true.
            if isinstance(node, ast.BoolOp):
                return self.out.both(
                    "and" if isinstance(node.op, ast.And) else "or",
                    [self.test(v) for v in node.values],
                )
            return self.truth(self.value(node))
        except NotYet:
            if self.strict:
                raise
            # A first look only gathers types, and the block may hold them.
            return E("true", "Bool")

    def truth(self, value: E) -> E:
        kind = value.type
        if kind == "Bool":
            return value
        if is_number(kind):
            return E(f"{value.at(ADD)} != 0", "Bool", COMPARE)
        if is_text(kind):
            return E(f'{value.at(ADD)} != ""', "Bool", COMPARE)
        if kind.endswith(("[]", "{}", "<>")):
            return E(f"{value.at(ATOM)}.length() > 0", "Bool", COMPARE)
        if kind.endswith("?"):
            inner = kind[:-1]
            if inner in self.module.records:
                return E(f"{value.at(ADD)} != null", "Bool", COMPARE)
            held = self.out.plain(value)
            return self.out.both(
                "and",
                [E(f"{value.at(ADD)} != null", "Bool", COMPARE), self.truth(held)],
            )
        raise NotYet(f"a {kind} as a condition")

    def _value(self, node: ast.expr, want: str) -> E:
        out = self.out
        if isinstance(node, ast.Constant):
            return self.constant(node.value)
        if isinstance(node, ast.Name):
            return self.named(node.id)
        if isinstance(node, ast.BinOp):
            left = self.value(node.left)
            if isinstance(node.op, ast.Mult) and isinstance(node.left, ast.List):
                return self.filled(left, self.whole(node.right))
            return self.operate(node.op, left, self.value(node.right))
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return out.negated(self.test(node.operand))
            value = out.plain(self.value(node.operand))
            if isinstance(node.op, ast.USub) and is_number(value.type):
                if isinstance(node.operand, ast.Constant):
                    return number(-node.operand.value)
                return E(f"-{value.at(ATOM)}", value.type, MINUS)
        if isinstance(node, ast.BoolOp):
            return self.either(node, want)
        if isinstance(node, ast.Compare):
            return self.compare(node)
        if isinstance(node, ast.IfExp):
            return out.choose(
                self.test(node.test),
                self.value(node.body, want),
                self.value(node.orelse, want),
            )
        if isinstance(node, (ast.List, ast.Tuple)):
            return self.list(node, want)
        if isinstance(node, ast.Set) and node.elts:
            made = self.list(node, want)
            return E(f"{made.text}.unique()", made.type[:-2] + "<>")
        if isinstance(node, ast.Dict):
            return self.map(node, want)
        if isinstance(node, ast.JoinedStr):
            return self.told(node)
        if isinstance(node, ast.Subscript):
            return self.part(node)
        if isinstance(node, ast.Attribute):
            if ast.unparse(node) in ("math.pi", "math.e"):
                import math

                return number(getattr(math, node.attr))
            held = out.plain(self.value(node.value))
            record = self.module.records.get(held.type)
            if record and node.attr in record.fields:
                return E(f"{held.at(ATOM)}.{node.attr}", record.fields[node.attr])
        if isinstance(node, (ast.ListComp, ast.GeneratorExp)):
            return self.each(node)
        if isinstance(node, ast.SetComp):
            made = self.each(node)
            return out.method(made, "unique", made.type[:-2] + "<>")
        if isinstance(node, ast.Call):
            return self.call(node, want)
        raise NotYet(_plainly(node))

    def constant(self, value: Any) -> E:
        if value is None:
            return E("null", "Null")
        if isinstance(value, bool):
            return E("true" if value else "false", "Bool")
        if isinstance(value, (int, float)):
            self.out.mentioned.append(value)
            return number(value)
        if isinstance(value, str):
            self.out.mentioned.append(value)
            return E(quoted(value), "Text")
        if isinstance(value, (list, tuple)) and value:
            parts = [self.constant(v) for v in value]
            kind = "Unknown"
            for part in parts:
                kind = joined(kind, part.type)
            return E(f"[{', '.join(p.text for p in parts)}]", kind + "[]")
        if isinstance(value, (set, frozenset)) and value:
            made = self.constant(sorted(value, key=str))
            return E(made.text, made.type[:-2] + "<>")
        if isinstance(value, dict) and value and all(isinstance(k, str) for k in value):
            kind = "Unknown"
            parts = []
            for key, one in value.items():
                made = self.constant(one)
                kind = joined(kind, made.type)
                parts.append(f"{quoted(key)}: {made.text}")
            return E("{" + ", ".join(parts) + "}", kind + "{}")
        raise NotYet(f"a {type(value).__name__} written in the program")

    def named(self, name: str) -> E:
        kind = self.out.known(name)
        if kind is not None:
            return E(self.out.name(name), self.types.get(name, kind))
        if name in self.module.constants and name not in self.stores:
            value = self.constant(self.module.constants[name])
            if len(value.text) <= 24:
                return value
            if name not in self.types:
                own = self.out.name(name)
                self.early.append(
                    f"  let {own}: {kosika_type(value.type)} = {value.text}"
                )
                self.types[name] = value.type
                self.out.scopes[0][name] = value.type
            return E(self.out.name(name), value.type)
        raise NotYet(f"the name {name}")

    def operate(self, sign: ast.operator, a: E, b: E) -> E:
        out = self.out
        a, b = out.plain(a), out.plain(b)
        if "Unknown" in a.type + b.type and not self.strict:
            return E(
                a.text, joined(a.type, b.type) if "[]" in a.type + b.type else "Unknown"
            )
        if isinstance(sign, ast.Add):
            return out.add(a, b)
        if isinstance(sign, ast.Sub):
            return out.arithmetic("-", a, b)
        if isinstance(sign, ast.Mult):
            for one, many in ((a, b), (b, a)):
                if is_text(one.type) and many.type == "Int":
                    return out.method(
                        one, "repeat", "Text", times=E(f"{many.at(ATOM)}.max(0)", "Int")
                    )
            if a.type.endswith("[]") and b.type == "Int":
                return self.filled(a, b)
            return out.arithmetic("*", a, b)
        if isinstance(sign, ast.Div):
            made = out.arithmetic("/", a, b)
            return E(made.text, "Float", made.hold)
        if isinstance(sign, ast.FloorDiv):
            made = out.arithmetic("/", a, b)
            return out.method(made, "floor", joined(a.type, b.type))
        if isinstance(sign, ast.Mod):
            if is_text(a.type):
                raise NotYet("text put together with %")
            return out.arithmetic("%", a, b)
        if isinstance(sign, ast.Pow) and is_number(a.type) and is_number(b.type):
            whole = a.type == b.type == "Int" and b.text.isdigit()
            if not whole:
                out.nearly = True
            return out.method(a, "power", "Int" if whole else "Float", exponent=b)
        raise NotYet(f"the operator {type(sign).__name__}")

    def filled(self, one: E, many: E) -> E:
        """`[x] * n`"""

        if one.text.startswith("[") and one.type.endswith("[]") and "," not in one.text:
            return E(
                f"for _ in 0 until {many.at(ADD)} {{ {one.text[1:-1]} }}",
                one.type,
                WHOLE,
            )
        raise NotYet("a list repeated")

    def either(self, node: ast.BoolOp, want: str) -> E:
        parts = [self.value(v, want) for v in node.values]
        sign = "and" if isinstance(node.op, ast.And) else "or"
        if all(p.type == "Bool" for p in parts):
            return self.out.both(sign, parts)
        made = parts[-1]
        for part in reversed(parts[:-1]):
            test = self.truth(part)
            if sign == "or":
                if part.type.endswith("?") and not made.type.endswith("?"):
                    part = self.out.plain(part)
                made = self.out.choose(test, part, made)
            else:
                made = self.out.choose(test, made, part)
        return made

    def compare(self, node: ast.Compare) -> E:
        out = self.out
        sides = [self.value(v) for v in [node.left, *node.comparators]]
        parts = []
        for sign, a, b in zip(node.ops, sides, sides[1:]):
            if isinstance(sign, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq)):
                if isinstance(sign, (ast.Is, ast.IsNot)) and "Null" not in (
                    a.type,
                    b.type,
                ):
                    raise NotYet("is, for anything but None")
                equal = isinstance(sign, (ast.Is, ast.Eq))
                if "Null" in (a.type, b.type):
                    other = a if b.type == "Null" else b
                    if not other.type.endswith("?"):
                        parts.append(E("false" if equal else "true", "Bool"))
                        continue
                parts.append(out.same(a, b, equal))
            elif isinstance(sign, (ast.In, ast.NotIn)):
                found = self.inside(a, b)
                parts.append(found if isinstance(sign, ast.In) else out.negated(found))
            else:
                word = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}[
                    type(sign)
                ]
                parts.append(out.ordered(word, a, b))
        return parts[0] if len(parts) == 1 else out.both("and", parts)

    def inside(self, a: E, b: E) -> E:
        out, b = self.out, self.out.plain(b)
        if is_text(b.type) and is_text(a.type):
            return out.method(b, "contains", "Bool", part=a)
        if b.type.endswith("{}") and is_text(a.type):
            return out.method(b, "has", "Bool", key=a)
        if b.type.endswith(("[]", "<>")):
            if "[" in b.type[:-2] or b.type[:-2] in self.module.records:
                raise NotYet("looking for a list in a list")
            joined(a.type, b.type[:-2])
            return out.method(b, "contains", "Bool", item=out.plain(a))
        raise NotYet(f"{a.type} in {b.type}")

    def list(self, node: ast.List | ast.Tuple | ast.Set, want: str) -> E:
        inner = (
            want.removesuffix("?")[:-2]
            if want.removesuffix("?").endswith(("[]", "<>"))
            else ""
        )
        if any(isinstance(e, ast.Starred) for e in node.elts):
            made = E("[]", "Unknown[]")
            for one in node.elts:
                part = (
                    self.value(one.value)
                    if isinstance(one, ast.Starred)
                    else self.list(ast.List([one]), want)
                )
                part = self.letters(part)
                made = part if made.text == "[]" else self.out.add(made, part)
            return made
        parts = [self.value(e, inner) for e in node.elts]
        kind = inner or "Unknown"
        for part in parts:
            opened = bool(inner) and not inner.endswith("?") and part.type.endswith("?")
            kind = joined(kind, part.type[:-1] if opened else part.type)
        return E(f"[{', '.join(self.fit(p, kind).text for p in parts)}]", kind + "[]")

    def map(self, node: ast.Dict, want: str) -> E:
        inner = (
            want.removesuffix("?")[:-2] if want.removesuffix("?").endswith("{}") else ""
        )
        kind, parts = inner or "Unknown", []
        for key, one in zip(node.keys, node.values):
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                raise NotYet("a dict key that is worked out")
            made = self.value(one, inner)
            kind = joined(kind, made.type)
            parts.append(f"{quoted(key.value)}: {made.text}")
        return E("{" + ", ".join(parts) + "}", kind + "{}")

    def told(self, node: ast.JoinedStr) -> E:
        parts = [E('""', "Text")]
        for one in node.values:
            if isinstance(one, ast.Constant):
                parts.append(self.constant(one.value))
                continue
            assert isinstance(one, ast.FormattedValue)
            if one.conversion != -1:
                raise NotYet("!r in an f-string")
            value = self.out.plain(self.value(one.value))
            if one.format_spec is None:
                parts.append(self.as_text(value))
            else:
                parts.append(self.formatted(value, one.format_spec))
        kept = parts[1:] or parts
        return E(
            " + ".join(p.at(TIMES) for p in kept),
            "Text",
            ADD if len(kept) > 1 else kept[0].hold,
        )

    def formatted(self, value: E, how: ast.expr) -> E:
        import re

        if (
            isinstance(how, ast.JoinedStr)
            and len(how.values) == 1
            and isinstance(how.values[0], ast.Constant)
        ):
            shape = str(how.values[0].value)
            digits = re.fullmatch(r"\.(\d+)f", shape)
            if digits and is_number(value.type):
                return self.out.method(
                    value, "to_fixed", "Text", digits=number(int(digits[1]))
                )
            wide = re.fullmatch(r"0(\d+)d?", shape)
            if wide and value.type == "Int":
                return E(
                    f'{value.at(ATOM)}.to_text().pad_left(width: {wide[1]}, fill: "0")',
                    "Text",
                )
        raise NotYet("a format in an f-string")

    def as_text(self, value: E) -> E:
        if is_text(value.type):
            return value
        if value.type == "Int":
            return self.out.method(value, "to_text", "Text")
        if value.type == "Bool":
            return E(f'if {value.text} {{ "True" }} else {{ "False" }}', "Text", WHOLE)
        if value.type == "Float":
            return E(f"{self.out.help('decimal_text')}({value.text})", "Text")
        raise NotYet(f"a {value.type} as text")

    def index(self, held: E, node: ast.expr) -> E:
        at = self.whole(node)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            back = self.value(node.operand)
            if not self.careful or isinstance(node.operand, ast.Constant):
                return E(f"{held.at(ATOM)}.length() - {back.at(TIMES)}", "Int", ADD)
        if self.careful and not at.text.isdigit():
            return E(
                f"{self.out.help('from_end')}({at.text}, {held.at(ATOM)}.length())",
                "Int",
                MINUS,
            )
        return at

    def part(self, node: ast.Subscript) -> E:
        out, held = self.out, self.out.plain(self.value(node.value))
        if isinstance(node.slice, ast.Slice):
            return self.slice(held, node.slice)
        if held.type.endswith("{}"):
            key = out.plain(self.value(node.slice))
            return E(
                f"{out.method(held, 'get', '', key=key).text}.value()", held.type[:-2]
            )
        at = self.index(held, node.slice)
        if is_text(held.type):
            end = E(f"{at.at(ADD)} + 1", "Int", ADD)
            return out.method(held, "slice", "Rune", start=at, end=end)
        if held.type.endswith("[]"):
            return E(f"{held.at(ATOM)}[{at.text}]", held.type[:-2])
        raise NotYet(f"a part of a {held.type}")

    def slice(self, held: E, cut: ast.Slice) -> E:
        out = self.out
        if not (is_text(held.type) or held.type.endswith("[]")):
            raise NotYet(f"a part of a {held.type}")
        kind = "Text" if is_text(held.type) else held.type
        if cut.step is not None:
            if (
                ast.unparse(cut.step) == "-1"
                and cut.lower is None
                and cut.upper is None
            ):
                return out.method(held, "reverse", kind)
            raise NotYet("a slice with a step")

        def many(node: ast.expr) -> E:
            at = self.index(held, node)
            return E(f"{at.at(ATOM)}.max(0)", "Int") if at.hold < ATOM else at

        made = held
        if cut.upper is not None:
            made = out.method(made, "take", kind, count=many(cut.upper))
        if cut.lower is not None:
            made = out.method(made, "drop", kind, count=many(cut.lower))
        return E(made.text, kind, made.hold)

    def each(
        self, node: ast.ListComp | ast.GeneratorExp | ast.SetComp, found: str = ""
    ) -> E:
        """A comprehension. `found` asks only which elements pass that test."""

        if len(node.generators) != 1:
            raise NotYet("a comprehension with two loops")
        out, one = self.out, node.generators[0]
        self.in_expression += 1
        out.scopes.append({})
        before = dict(out.names), dict(self.types)
        try:
            source, lines, kinds = self.source(one.iter, one.target)
            for theirs, ours, kind in kinds:
                for line in lines:
                    # `let one = xs[at]` becomes what it stands for.
                    name, _, made = line.removeprefix("let ").partition(" = ")
                    if name == ours:
                        ours = f"({made})" if " " in made else made
                out.names[theirs] = ours
                self.declare(theirs, kind)
            tests = [self.test(t) for t in one.ifs]
            made = self.value(node.elt)
            if found:
                last = self.truth(made)
                tests.append(last if found == "any" else out.negated(last))
                made = E("true", "Bool")
        finally:
            out.scopes.pop()
            out.names, self.types = before
            self.in_expression -= 1
        where = (
            f" where {out.both('and', tests).text if len(tests) > 1 else tests[0].text}"
            if tests
            else ""
        )
        return E(f"for {source}{where} {{ {made.text} }}", made.type + "[]", WHOLE)

    def sort(self, held: E, how: list[ast.keyword]) -> E:
        out, back = self.out, False
        field = ""
        for word in how:
            if word.arg == "reverse" and isinstance(word.value, ast.Constant):
                back = bool(word.value.value)
            elif (
                word.arg == "key"
                and isinstance(word.value, ast.Lambda)
                and isinstance(word.value.body, ast.Attribute)
            ):
                field = word.value.body.attr
            else:
                raise NotYet("sorting by something worked out")
        inner = held.type[:-2]
        if field:
            if inner not in self.module.records or back:
                raise NotYet("sorting by something worked out")
            return out.method(
                held, "sort_by", held.type, field=E(quoted(field), "Text")
            )
        if not (is_number(inner) or is_text(inner)):
            raise NotYet(f"sorting a list of {inner}")
        made = out.method(held, "sort", held.type)
        return out.method(made, "reverse", held.type) if back else made

    def call(self, node: ast.Call, want: str) -> E:
        out, name = self.out, ast.unparse(node.func)
        if isinstance(node.func, ast.Attribute) and not name.startswith("math."):
            return self.asked(node)
        if name in self.module.functions and out.known(name) is None:
            return self.own(name, node)
        if name in self.module.records:
            record = self.module.records[name]
            given = dict(zip(record.fields, node.args)) | {
                k.arg: k.value for k in node.keywords
            }
            if set(given) != set(record.fields):
                raise NotYet("a record with fields left out")
            parts = (
                f"{f}: {self.fit(self.value(given[f], t), t).text}"
                for f, t in record.fields.items()
            )
            return E("{" + ", ".join(parts) + "}", name)
        if (
            name in ("map", "filter")
            and len(node.args) == 2
            and not node.keywords
            and isinstance(node.args[0], (ast.Name, ast.Lambda))
        ):
            does = node.args[0]
            one = (
                does.args.args[0].arg
                if isinstance(does, ast.Lambda) and len(does.args.args) == 1
                else "one"
            )
            asks = (
                does.body
                if isinstance(does, ast.Lambda)
                else ast.Call(does, [ast.Name(one, ast.Load())], [])
            )
            kept = [asks] if name == "filter" else []
            gives = ast.Name(one, ast.Load()) if kept else asks
            return self.each(
                ast.ListComp(
                    gives,
                    [
                        ast.comprehension(
                            ast.Name(one, ast.Store()), node.args[1], kept, 0
                        )
                    ],
                )
            )
        if (
            name in ("any", "all")
            and len(node.args) == 1
            and isinstance(node.args[0], (ast.GeneratorExp, ast.ListComp))
        ):
            made = self.each(node.args[0], name)
            return E(
                f"({made.text}).length() {'> 0' if name == 'any' else '== 0'}",
                "Bool",
                COMPARE,
            )
        if name == "sorted" and len(node.args) == 1:
            held = self.value(node.args[0])
            held = (
                E(held.text, held.type[:-2] + "[]", held.hold)
                if held.type.endswith("<>")
                else self.letters(held)
            )
            return self.sort(held, node.keywords)
        if (
            name in ("min", "max")
            and any(k.arg == "default" for k in node.keywords)
            and len(node.args) == 1
        ):
            held = self.letters(self.value(node.args[0]))
            if is_number(held.type[:-2]) and len(node.keywords) == 1:
                other = self.value(node.keywords[0].value)
                return out.method(
                    out.method(held, name, ""),
                    "or",
                    joined(held.type[:-2], other.type),
                    default=out.plain(other),
                )
        if node.keywords:
            raise NotYet(f"{name} with named arguments")
        if name in ("list", "dict", "set") and not node.args:
            return E(
                "{}" if name == "dict" else "[]",
                want
                or {"list": "Unknown[]", "dict": "Unknown{}", "set": "Unknown<>"}[name],
            )
        given = [out.plain(self.value(a)) for a in node.args]
        return self.built_in(name, given)

    def built_in(self, name: str, given: list[E]) -> E:
        out = self.out
        one = given[0] if given else E("", "")
        kind = one.type
        many = kind.endswith(("[]", "<>"))
        if len(given) == 1:
            if name == "len" and (many or is_text(kind) or kind.endswith("{}")):
                return out.method(one, "length", "Int")
            if name == "abs" and is_number(kind):
                return out.method(one, "abs", kind)
            if name == "str":
                return self.as_text(one)
            if name == "bool":
                return self.truth(one)
            if name == "int":
                if kind == "Int":
                    return one
                if kind == "Float":
                    return E(f"{out.help('toward_zero')}({one.text})", "Int")
                if kind == "Bool":
                    return E(f"if {one.text} {{ 1 }} else {{ 0 }}", "Int", WHOLE)
                if is_text(kind):
                    return E(f"{out.help('whole_from')}({one.text})", "Int")
            if name == "float" and is_number(kind):
                return E(one.text, "Float", one.hold)
            if name == "float" and is_text(kind):
                return E(f"{out.method(one, 'to_number', '').text}.value()", "Float")
            if name == "round" and is_number(kind):
                return E(
                    f"{one.at(ATOM)}.to_fixed(digits: 0).to_number().value()", "Int"
                )
            if name in ("list", "tuple") and not kind.endswith("<>"):
                return self.letters(one)
            if name == "set" and kind.endswith("[]") and "[" not in kind[:-2]:
                return out.method(one, "unique", kind[:-2] + "<>")
            if name == "set" and is_text(kind):
                return out.method(self.letters(one), "unique", "Rune<>")
            if name == "reversed":
                return out.method(self.letters(one), "reverse", self.letters(one).type)
            if name == "sum" and many:
                if kind == "Bool[]":
                    return E(f"{one.at(ATOM)}.count(item: true)", "Int")
                if is_number(kind[:-2]):
                    out.nearly = out.nearly or kind == "Float[]"
                    return out.method(one, "sum", kind[:-2])
            if name in ("min", "max") and many and is_number(kind[:-2]):
                return out.method(out.method(one, name, ""), "value", kind[:-2])
            if name in ("min", "max") and many and is_text(kind[:-2]):
                made = out.method(
                    out.method(one, "sort", kind),
                    "first" if name == "min" else "last",
                    "",
                )
                return out.method(made, "value", kind[:-2])
            if name in ("any", "all") and kind == "Bool[]":
                made = out.method(
                    one,
                    "contains",
                    "Bool",
                    item=E("true" if name == "any" else "false", "Bool"),
                )
                return made if name == "any" else out.negated(made)
            if name in ("math.floor", "math.ceil") and is_number(kind):
                return out.method(one, name[5:], "Int")
            if name == "math.trunc" and is_number(kind):
                return E(f"{out.help('toward_zero')}({one.text})", "Int")
            if name in ("math.sqrt", "math.exp", "math.log") and is_number(kind):
                out.nearly = True
                return out.method(one, name[5:], "Float")
            if name == "math.isqrt" and kind == "Int":
                return out.method(out.method(one, "sqrt", ""), "floor", "Int")
            if name == "math.fabs" and is_number(kind):
                return out.method(one, "abs", "Float")
            if name == "ord" and is_text(kind):
                return E(f"{out.help('code_of')}({one.text})", "Int")
            if name == "chr" and kind == "Int":
                return E(f"{out.help('letter_of')}({one.text})", "Rune")
        if (
            name in ("min", "max")
            and len(given) > 1
            and all(is_number(g.type) for g in given)
        ):
            made = one
            for other in given[1:]:
                made = out.method(
                    made, name, joined(made.type, other.type), other=other
                )
            return made
        if name == "round" and len(given) == 2 and is_number(kind):
            return E(
                f"{one.at(ATOM)}.to_fixed(digits: {given[1].text}).to_number().value()",
                kind,
            )
        if (
            name == "divmod"
            and len(given) == 2
            and given[0].type == given[1].type == "Int"
        ):
            a, b = given
            return E(
                f"[({a.at(TIMES)} / {b.at(MINUS)}).floor(), {a.at(TIMES)} % {b.at(MINUS)}]",
                "Int[]",
            )
        if name in ("math.pow", "pow") and len(given) == 2:
            made = self.operate(ast.Pow(), *given)
            return E(made.text, "Float", made.hold) if name == "math.pow" else made
        raise NotYet(f"the call {name}")

    def own(self, name: str, node: ast.Call) -> E:
        made = self.module.functions[name]
        given = [*made.args.posonlyargs, *made.args.args]
        if len(node.args) > len(given) or any(
            isinstance(a, ast.Starred) for a in node.args
        ):
            raise NotYet(f"how {name} is called")
        said = {p.arg: a for p, a in zip(given, node.args)} | {
            k.arg: k.value for k in node.keywords
        }
        own = dict(zip([p.arg for p in reversed(given)], reversed(made.args.defaults)))
        own |= {
            p.arg: d
            for p, d in zip(made.args.kwonlyargs, made.args.kw_defaults)
            if d is not None
        }
        parts = []
        names = _parameter_names(made)
        for one in [*given, *made.args.kwonlyargs]:
            value = said.get(one.arg, own.get(one.arg))
            if value is None:
                raise NotYet(f"how {name} is called")
            kind = self.module.type(one.annotation)
            parts.append(
                f"{names[one.arg]}: {self.fit(self.value(value, kind), kind).at(OR)}"
            )
        self.calls.append(name)
        return E(
            f"{name}({', '.join(parts)})", self.module.type(made.returns).split("#")[0]
        )

    def asked(self, node: ast.Call) -> E:
        """A method: `text.upper()`."""

        assert isinstance(node.func, ast.Attribute)
        out, does = self.out, node.func.attr
        held = out.plain(self.value(node.func.value))
        if node.keywords:
            raise NotYet(f"{does} with named arguments")
        if does == "join" and is_text(held.type) and len(node.args) == 1:
            items = self.letters(self.value(node.args[0]))
            if not is_text(items.type[:-2]):
                raise NotYet("joining what is not text")
            return out.method(items, "join", "Text", separator=held)
        if (
            is_text(held.type)
            and does in ("startswith", "endswith")
            and len(node.args) == 1
            and isinstance(node.args[0], ast.Tuple)
        ):
            ours, key = (
                ("starts_with", "prefix")
                if does == "startswith"
                else ("ends_with", "suffix")
            )
            tests = [
                out.method(held, ours, "Bool", **{key: out.plain(self.value(e))})
                for e in node.args[0].elts
            ]
            return out.both("or", tests)
        given = [
            out.plain(self.value(a)) if not (does == "get" and at) else self.value(a)
            for at, a in enumerate(node.args)
        ]
        kinds = "".join(
            "t" if is_text(g.type) else "i" if g.type == "Int" else "x" for g in given
        )
        if is_text(held.type):
            plain = {"upper": "upper", "lower": "lower", "strip": "trim", "lstrip": "trim_start",
                     "rstrip": "trim_end", "split": "words", "splitlines": "lines", "capitalize": "capitalize"}  # fmt: skip
            if not given and does in plain:
                return out.method(
                    held,
                    plain[does],
                    "Text[]" if does in ("split", "splitlines") else "Text",
                )
            if not given and does in ("isdigit", "isalpha", "isalnum"):
                import string

                letters = {
                    "isdigit": string.digits,
                    "isalpha": string.ascii_letters,
                    "isalnum": string.ascii_letters + string.digits,
                }[does]
                return E(
                    f"{out.help('all_within')}({held.text}, {quoted(letters)})", "Bool"
                )
            if not given and does in ("isupper", "islower"):
                this, other = (
                    ("upper", "lower") if does == "isupper" else ("lower", "upper")
                )
                base = held.at(ATOM)
                return out.both(
                    "and",
                    [
                        E(f"{base}.{this}() == {base}", "Bool", COMPARE),
                        E(f"{base}.{other}() != {base}", "Bool", COMPARE),
                    ],
                )
            words = {"startswith": ("starts_with", "prefix", "Bool"), "endswith": ("ends_with", "suffix", "Bool"),
                     "split": ("split", "separator", "Text[]"), "count": ("count", "part", "Int")}  # fmt: skip
            if kinds == "t" and does in words:
                ours, key, kind = words[does]
                return out.method(held, ours, kind, **{key: given[0]})
            if kinds == "t" and does in ("find", "index"):
                made = out.method(held, "index_of", "Int?", part=given[0])
                return (
                    out.method(made, "or", "Int", default=number(-1))
                    if does == "find"
                    else out.plain(made)
                )
            if kinds == "t" and does in ("strip", "lstrip", "rstrip"):
                start, end = (
                    str(does != "rstrip").lower(),
                    str(does != "lstrip").lower(),
                )
                return E(
                    f"{out.help('trim_of')}({held.text}, {given[0].text}, {start}, {end})",
                    "Text",
                )
            if kinds == "ti" and does in ("split", "rsplit"):
                helper = out.help("split_first" if does == "split" else "split_last")
                return E(
                    f"{helper}({held.text}, {given[0].text}, {given[1].text})", "Text[]"
                )
            if kinds == "t" and does == "partition":
                return E(
                    f"{out.help('cut_in_three')}({held.text}, {given[0].text})",
                    "Text[]",
                )
            if kinds == "t" and does in ("removeprefix", "removesuffix"):
                test, key, cut = (
                    ("starts_with", "prefix", "drop")
                    if does == "removeprefix"
                    else ("ends_with", "suffix", "take")
                )
                size = f"{given[0].at(ATOM)}.length()"
                many = size if cut == "drop" else f"{held.at(ATOM)}.length() - {size}"
                yes = f"{held.at(ATOM)}.{cut}(count: {many})"
                return E(
                    f"if {out.method(held, test, 'Bool', **{key: given[0]}).text} {{ {yes} }} else {{ {held.text} }}",
                    "Text",
                    WHOLE,
                )
            if kinds == "tt" and does == "replace":
                return out.method(held, "replace", "Text", old=given[0], new=given[1])
            if kinds == "i" and does == "zfill" or kinds == "it" and does == "rjust":
                return out.method(
                    held,
                    "pad_left",
                    "Text",
                    width=given[0],
                    fill=given[1] if len(given) > 1 else E('"0"', "Text"),
                )
            if kinds == "it" and does == "ljust":
                return out.method(
                    held, "pad_right", "Text", width=given[0], fill=given[1]
                )
        if held.type.endswith("{}"):
            inner = held.type[:-2]
            if does == "get" and given and is_text(given[0].type):
                made = out.method(held, "get", inner + "?", key=out.plain(given[0]))
                if len(given) == 1:
                    return made
                if given[1].type == "Null":
                    return made
                return out.method(
                    made, "or", joined(inner, given[1].type), default=given[1]
                )
            if does in ("keys", "values") and not given:
                return out.method(
                    held, does, ("Text" if does == "keys" else inner) + "[]"
                )
            if does == "copy" and not given:
                return held
        if held.type.endswith("[]") and len(given) == 1 and does in ("count", "index"):
            made = out.method(
                held,
                "count" if does == "count" else "index_of",
                "Int" if does == "count" else "Int?",
                item=given[0],
            )
            return out.plain(made)
        if held.type.endswith(("[]", "<>")) and does == "copy" and not given:
            return held
        raise NotYet(f"the method {does}")


def _words_only(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)


def _loaded(node: ast.expr) -> ast.expr:
    made = ast.parse(ast.unparse(node), mode="eval").body
    return made


def _stored(node: ast.expr) -> ast.expr:
    return node


def _plainly(node: ast.AST) -> str:
    words = {"With": "with", "Try": "try", "Lambda": "a lambda", "Yield": "yield", "DictComp": "a dict comprehension",
             "FunctionDef": "a function inside a function", "Match": "match", "Delete": "del", "NamedExpr": ":="}  # fmt: skip
    return words.get(type(node).__name__, type(node).__name__)


def _parameter_names(node: ast.FunctionDef) -> dict[str, str]:
    """What a function's parameters are called once it is Kosika."""

    out = Writer()
    return {
        a.arg: out.name(a.arg)
        for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
    }


# ------------------------------------------------------------ a whole file


def _one(module: Module, name: str, careful: bool = False) -> _Function:
    hints: dict[str, str] = {}
    for _ in range(5):
        before = dict(hints)
        made = _Function(module, module.functions[name], hints, strict=False)
        made.read()
        if hints == before:
            break
    made = _Function(
        module, module.functions[name], hints, strict=True, careful=careful
    )
    made.source = made.read()  # type: ignore[attr-defined]
    return made


def read(module: Module, name: str, careful: bool = False) -> Read:
    """One function, with every function and record it needs, as Kosika."""

    done: dict[str, _Function] = {}
    waiting = [name]
    while waiting:
        current = waiting.pop()
        if current in done:
            continue
        done[current] = _one(module, current, careful)
        waiting.extend(done[current].calls)
    first = done[name]
    texts = [made.source for made in done.values()]  # type: ignore[attr-defined]
    helpers = sorted({h for made in done.values() for h in made.out.helpers})
    if set(helpers) & set(done):
        raise NotYet("a name that Kosika's helpers use")
    records = [
        f"record {r.name} {{ "
        + "  ".join(f"{f}: {kosika_type(t)}" for f, t in r.fields.items())
        + " }"
        for r in module.records.values()
        if any(r.name in text for text in texts)
        or any(r.name in t for o in module.records.values() for t in o.fields.values())
    ]
    source = (
        "\n\n".join([*records, *(HELPERS[h] for h in helpers), *reversed(texts)]) + "\n"
    )
    node = module.functions[name]
    given = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
    made = Read(
        name,
        name,
        source,
        [module.type(a.annotation) for a in given],
        first.result,
        module.records,
        [m for f in done.values() for m in f.out.mentioned],
        any(f.out.nearly for f in done.values()),
        english=bool(ENGLISH & set(helpers)),
        original=_original_source(module, list(done)),
    )
    return made


def _original_source(module: Module, names: list[str]) -> str:
    """Only what has been read: nothing else in the file is ever run."""

    parts = [f"{name} = {value!r}" for name, value in module.constants.items()]
    for record in module.records.values():
        fields = "\n".join(f"    {f}: object" for f in record.fields)
        parts.append(f"@dataclasses.dataclass\nclass {record.name}:\n{fields}")
    for name in names:
        node = module.functions[name]
        node = ast.parse(ast.unparse(node)).body[0]
        assert isinstance(node, ast.FunctionDef)
        node.decorator_list = []
        parts.append(ast.unparse(node))
    return (
        "from __future__ import annotations\nimport dataclasses, json, math, sys\n"
        + "\n\n".join(parts)
    )


_RUNNER = """

def _give(kind, value):
    if value is None:
        return None
    kind = kind.removesuffix("?")
    if kind.endswith("[]"):
        return [_give(kind[:-2], v) for v in value]
    if kind.endswith("{}"):
        return {k: _give(kind[:-2], v) for k, v in value.items()}
    if kind == "Float":
        return float(value)
    if kind in _RECORDS:
        return globals()[kind](**{f: _give(t, value[f]) for f, t in _RECORDS[kind].items()})
    return value


def _take(value):
    if dataclasses.is_dataclass(value):
        return {f.name: _take(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, (list, tuple)):
        return [_take(v) for v in value]
    if isinstance(value, dict):
        return {k: _take(v) for k, v in value.items()}
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    raise ValueError(f"an answer of type {type(value).__name__}")


class _TooLong(BaseException):
    pass


_left = 0


def _count(frame, event, argument):
    global _left
    _left -= 1
    if _left < 0:
        raise _TooLong
    return _count


_job = json.load(sys.stdin)
_RECORDS = _job["records"]
_said = []
for _given in _job["cases"]:
    _values = [_give(k, v) for k, v in zip(_job["kinds"], _given)]
    _before = json.dumps(_take(_values))
    _left = 60000
    try:
        sys.settrace(_count)
        try:
            _answer = globals()[_job["name"]](*_values[:_job["placed"]], **dict(zip(_job["named"], _values[_job["placed"]:])))
        finally:
            sys.settrace(None)
        _answer = _take(_answer)
        if json.dumps(_take(_values)) != _before:
            _said.append({"fails": "it changes the values it is given"})
        else:
            _said.append({"value": _answer})
    except _TooLong:
        _said.append({"skip": True})
    except RecursionError:
        _said.append({"skip": True})
    except MemoryError:
        _said.append({"skip": True})
    except Exception as problem:
        _said.append({"fails": f"{type(problem).__name__}: {problem}"[:200]})
json.dump(_said, sys.stdout)
"""


def run_original(read: Read, cases: list) -> list[dict[str, Any]]:
    node = next(
        n
        for n in ast.parse(read.original).body
        if isinstance(n, ast.FunctionDef) and n.name == read.function
    )
    job = {
        "name": read.function,
        "kinds": read.parameters,
        "placed": len(node.args.posonlyargs) + len(node.args.args),
        "named": [a.arg for a in node.args.kwonlyargs],
        "records": {r.name: r.fields for r in read.records.values()},
        "cases": cases,
    }
    with tempfile.TemporaryDirectory(prefix="kosika-original-") as folder:
        path = Path(folder) / "original.py"
        path.write_text(read.original + _RUNNER, encoding="utf-8")  # type: ignore[attr-defined]
        try:
            ran = subprocess.run(
                [sys.executable, "-I", "-S", "-X", "utf8", str(path)],
                cwd=folder,
                input=json.dumps(job),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            raise NotYet("the original takes too long") from None
    if ran.returncode:
        last = (ran.stderr.strip().splitlines() or ["no reason given"])[-1]
        raise NotYet(f"the original does not run: {last[:200]}")
    return json.loads(ran.stdout)


def read_source(
    source: str, names: list[str] | None = None, seed: int = 1
) -> list[Reading]:
    """Every function of a Python file that can be read, and why not the rest."""

    module = Module(source)
    made = []
    for name in names or list(module.functions):
        if name not in module.functions:
            made.append(Reading(name, reason="the file has no function of that name"))
            continue
        try:
            tried = prove(read(module, name), run_original, seed)
            if not tried.proved and tried.reason.startswith("not the same"):
                # Perhaps a place in a list is below zero, which Python allows.
                again = prove(read(module, name, careful=True), run_original, seed)
                tried = again if again.proved else tried
            made.append(tried)
        except NotYet as problem:
            made.append(Reading(name, reason=f"not yet: {problem}"))
        except RecursionError:
            made.append(Reading(name, reason="not yet: an expression nested too deep"))
    return made
