"""Go functions read into Kosika. See reading.py for what a reading is.

Go's own parser and type checker look at the file (app_assets/read_go.go.txt),
so Go has to be installed, as it has to be for writing Go.
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import string
import subprocess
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
from .reading_python import DEEPEST

Node = dict[str, Any]
_LOOKER = Path(__file__).with_name("app_assets") / "read_go.go.txt"
_PACKAGES = {
    "strings": "strings", "math": "math", "sort": "sort", "unicode": "unicode",
    "errors": "errors", "fmt": "fmt", "strconv": "strconv", "slices": "slices",
    "utf8": "unicode/utf8",
}  # fmt: skip
_ERRORS = ("errors.New", "fmt.Errorf")
# Names this reader or Kosika already uses for something else.
_TAKEN = {"Int", "Float", "Rune", "Text", "Bool", "Null", "Number", "Error", "Builder"}


def _go() -> str:
    found = shutil.which("go")
    if found is None:
        raise NotYet("Go code, because Go is not installed here")
    return found


def _built(folder: Path, name: str) -> Path:
    made = folder / (name + (".exe" if os.name == "nt" else ""))
    ran = subprocess.run(
        [_go(), "build", "-o", str(made), "."],
        cwd=folder,
        env={**os.environ, "GOFLAGS": "-mod=mod", "GOPROXY": "off", "CGO_ENABLED": "0"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    if ran.returncode:
        said = " ".join(ran.stderr.replace(str(folder), "").splitlines()[1:3])
        raise NotYet(f"the original on its own: {said[:250]}")
    return made


@functools.cache
def _looker() -> tuple[tempfile.TemporaryDirectory, Path]:
    held = tempfile.TemporaryDirectory(prefix="kosika-look-")
    folder = Path(held.name)
    (folder / "main.go").write_text(
        _LOOKER.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (folder / "go.mod").write_text("module look\n\ngo 1.21\n", encoding="utf-8")
    return held, _built(folder, "look")


def _called(node: Any) -> str:
    """`strings.Split` for a call of it, `len` for that."""

    if not isinstance(node, dict):
        return ""
    if node.get("is") == "Ident":
        return node["Name"]
    if node.get("is") == "SelectorExpr" and node["X"].get("what") == "PkgName":
        return f"{node['X']['Name']}.{node['Sel']['Name']}"
    return ""


def _every(node: Any, inside: Any = None) -> Any:
    if isinstance(node, dict):
        yield node
        for part in node.values():
            yield from _every(part)
    elif isinstance(node, list):
        for part in node:
            yield from _every(part)


def _root(node: Node) -> str:
    while node.get("is") in ("IndexExpr", "SelectorExpr", "ParenExpr"):
        node = node["X"]
    return node.get("id", "")


def _field(name: str) -> str:
    return name[:1].lower() + name[1:]


def _bare(kind: str) -> str:
    return re.sub(r"(\[\]|\{\})+$", "", kind)


class Package:
    def __init__(self, paths: list[Path]) -> None:
        ran = subprocess.run(
            [str(_looker()[1]), *map(str, paths)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        if ran.returncode:
            raise ValueError(f"Go cannot read it: {ran.stderr.strip()[:300]}")
        self.texts = {str(p): p.read_bytes() for p in paths}
        self.functions: dict[str, Node] = {}
        self.records: dict[str, Record] = {}
        self.places: dict[str, Node] = {}
        self.values: dict[str, tuple[Node, Node | None]] = {}
        structs = []
        for one in json.loads(ran.stdout):
            if one["is"] == "FuncDecl":
                if "Recv" not in one:
                    self.functions[one["Name"]["Name"]] = one
                continue
            for spec in one["Specs"]:
                if spec["is"] == "TypeSpec":
                    self.places[spec["Name"]["Name"]] = one
                    plain = (
                        spec["Type"]["is"] == "StructType" and "TypeParams" not in spec
                    )
                    if plain and spec["Name"]["Name"] not in _TAKEN:
                        structs.append(spec)
                elif spec["is"] == "ValueSpec":
                    held = spec.get("Values", [])
                    for at, name in enumerate(spec["Names"]):
                        own = held[at] if len(held) == len(spec["Names"]) else None
                        self.values[name.get("id", "")] = (one, own)
        for spec in structs:
            self.records[spec["Name"]["Name"]] = Record(spec["Name"]["Name"], {})
        for _ in range(len(structs) + 1):
            for spec in structs:
                name, fields = spec["Name"]["Name"], {}
                if name not in self.records:
                    continue
                try:
                    for field in spec["Type"]["Fields"]["List"]:
                        if not field.get("Names"):
                            raise NotYet("a struct inside a struct")
                        for one in field["Names"]:
                            fields[_field(one["Name"])] = self.type(field["Type"])
                    if not fields or not name[:1].isupper():
                        raise NotYet("an empty or private struct")
                    self.records[name].fields = fields
                except NotYet:
                    del self.records[name]
        for name in [n for n in self.records if self._inside(n, n, set())]:
            self.records.pop(name)
        for name in [
            n
            for n, one in self.records.items()
            if any(
                _bare(t) not in _TAKEN | set(self.records) for t in one.fields.values()
            )
        ]:
            self.records.pop(name)
        # A package variable that is ever changed is not a constant.
        for made in self.functions.values():
            for node in _every(made):
                for left in (
                    node.get("Lhs", [])
                    if node["is"] == "AssignStmt"
                    else [node.get("X")]
                    if node["is"] in ("IncDecStmt", "UnaryExpr")
                    and node.get("Op") in (None, "&")
                    else []
                ):
                    if isinstance(left, dict):
                        self.values.pop(_root(left), None)

    def _inside(self, name: str, start: str, seen: set[str]) -> bool:
        """Whether a record holds itself, which Kosika has no way to build."""

        for kind in self.records[start].fields.values():
            inner = _bare(kind)
            if inner == name:
                return True
            if inner in self.records and inner not in seen:
                seen.add(inner)
                if self._inside(name, inner, seen):
                    return True
        return False

    def called(self, name: str) -> str:
        """Its Kosika name. Go has both `split` and `Split`; Kosika cannot."""

        plain = _field(name)
        return plain + "_public" if plain != name and plain in self.functions else plain

    def type(self, node: Node) -> str:
        return self.named(node.get("type", ""), node.get("under", ""))

    def named(self, kind: str, under: str = "") -> str:
        plain = {
            "int": "Int", "int64": "Int", "untyped int": "Int", "float64": "Float", "untyped float": "Float",
            "string": "Text", "untyped string": "Text", "bool": "Bool", "untyped bool": "Bool",
            "rune": "Rune", "byte": "Rune", "untyped rune": "Rune", "untyped nil": "Null", "error": "Error",
        }  # fmt: skip
        if kind in plain:
            return plain[kind]
        if kind in self.records:
            return kind
        if kind == "Builder":
            return "Builder"
        if kind.startswith("[]"):
            return self.named(kind[2:]) + "[]"
        fixed = re.match(r"\[\d+\](.+)", kind)
        if fixed:
            return self.named(fixed[1]) + "[]"
        if kind.startswith("map[string]"):
            return self.named(kind[11:]) + "{}"
        if under and under != kind and under in plain:
            return plain[under]
        raise NotYet(f"the type {kind or 'of something'}")

    def text(self, node: Node) -> str:
        return self.texts[node["file"]][node["from"] : node["to"]].decode("utf-8")


class _Function:
    def __init__(self, package: Package, node: Node) -> None:
        self.package, self.node, self.out = package, node, Writer()
        self.calls: list[str] = []
        self.used: list[Node] = []
        self.packages: set[str] = set()
        self.early: list[str] = []
        self.changed: set[str] = set()
        self.fine: set[str] = set()
        self.after: list[Node | None] = []
        self.out.taken |= {package.called(n) for n in package.functions}
        for part in _every(node.get("Body", {})):
            kind = part.get("is")
            if kind == "AssignStmt":
                for left in part["Lhs"]:
                    if part["Tok"] != ":=" or left.get("what") is None:
                        self.changed.add(_root(left))
                if part["Tok"] == ":=":
                    self._again(part)
            elif kind == "IncDecStmt":
                self.changed.add(_root(part["X"]))
            elif kind == "RangeStmt" and part.get("Tok") == "=":
                self.changed |= {
                    _root(part[k]) for k in ("Key", "Value") if part.get(k)
                }
            elif kind == "ExprStmt" and part["X"]["is"] == "CallExpr":
                call = part["X"]
                if (
                    call["Fun"]["is"] == "SelectorExpr"
                    and call["Fun"]["X"].get("type") == "Builder"
                ):
                    self.changed.add(_root(call["Fun"]["X"]))
                elif call["Args"]:
                    self.changed.add(_root(call["Args"][0]))

    def _again(self, part: Node) -> None:
        # `a, err := ...` gives an older `a` a new value.
        for left in part["Lhs"]:
            if left.get("id") in self.fine:
                self.changed.add(left["id"])
            self.fine.add(left.get("id", ""))

    # the whole function

    def read(self) -> str:
        node, out, package = self.node, self.out, self.package
        name = node["Name"]["Name"]
        if "TypeParams" in node["Type"]:
            raise NotYet("a function for any type")
        if "Body" not in node:
            raise NotYet("a function with no body")
        self.parameters: list[str] = []
        parts, copies = [], []
        slices = {part_id for part_id in self.changed}
        for field in node["Type"]["Params"]["List"]:
            if field["Type"]["is"] == "Ellipsis":
                kind = package.type(field["Type"]["Elt"]) + "[]"
            else:
                kind = package.type(field["Type"])
            if kind in ("Error", "Builder") or "Error" in kind:
                raise NotYet(f"{kind} as a parameter")
            names = field.get("Names") or [{"Name": "_", "id": f"none {len(parts)}"}]
            for one in names:
                self.parameters.append(kind)
                key = one.get("id", f"none {len(parts)}")
                plain = out.fresh(_field(one["Name"]))
                parts.append(f"{plain}: {kosika_type(kind)}")
                out.names[key] = plain
                if key in slices:
                    if kind.endswith(("[]", "{}")) and self._written(key):
                        raise NotYet(
                            f"changing {one['Name']}, which belongs to the caller"
                        )
                    own = out.fresh(_field(one["Name"]))
                    out.names[key] = own
                    copies.append(f"var {own}: {kosika_type(kind)} = {plain}")
        for line in copies:
            out.say(line)
        self.results: list[Node] = []
        self.kinds: list[str] = []
        for field in (node["Type"].get("Results") or {"List": []})["List"]:
            for one in field.get("Names") or [None]:
                self.kinds.append(package.type(field["Type"]))
                if one is not None:
                    self.results.append(one)
        self.shape = "plain"
        if (
            len(self.kinds) == 2
            and self.kinds[1] in ("Error", "Bool")
            and self.kinds[0] not in ("Error", "Builder")
        ):
            self.shape = "error" if self.kinds[1] == "Error" else "found"
        elif len(self.kinds) != 1 or self.kinds[0] in ("Error", "Builder"):
            raise NotYet("a function with no result, or with several")
        self.result = self.kinds[0] + ("?" if self.shape == "found" else "")
        for one, kind in zip(self.results, self.kinds):
            if kind != "Error" and one["Name"] != "_":
                own = out.fresh(_field(one["Name"]))
                out.names[one["id"]] = own
                self.changed.add(one["id"])
                out.say(f"var {own}: {kosika_type(kind)} = {self.zero(kind)}")
        self.lines(node["Body"]["List"])
        if not out.lines or not out.lines[-1].startswith("  return "):
            out.say(f"return {self.zero(self.result)}")
        ours = package.called(name)
        head = f"fn {ours}({', '.join(parts)}) -> {kosika_type(self.result)}"
        if name in self.calls:
            head += f" recurse {DEEPEST}"
        first = (node.get("doc") or "").strip().split("\n")[0]
        comment = f"// {first}\n" if first else ""
        return comment + "\n".join([head + " {", *self.early, *out.lines, "}"])

    def _written(self, key: str) -> bool:
        """Whether an element of it is given a value, not only its name."""

        for part in _every(self.node["Body"]):
            if part.get("is") == "AssignStmt":
                if any(
                    left.get("is") != "Ident" and _root(left) == key
                    for left in part["Lhs"]
                ):
                    return True
            elif (
                part.get("is") == "IncDecStmt"
                and part["X"].get("is") != "Ident"
                and _root(part["X"]) == key
            ):
                return True
            elif (
                part.get("is") == "ExprStmt"
                and part["X"].get("Args")
                and _root(part["X"]["Args"][0]) == key
            ):
                return True
        return False

    def zero(self, kind: str) -> str:
        return self.out.nothing_yet(
            "Text" if kind == "Builder" else kind, self.package.records
        )

    # statements

    def lines(self, body: list[Node]) -> None:
        for at, line in enumerate(body):
            last = at == len(body) - 1 and self.out.depth == 1
            if (
                last
                and line["is"] == "IfStmt"
                and "Else" in line
                and "Init" not in line
                and self._leaves(line["Body"]["List"])
            ):
                self.line({**line, "Else": None})
                other = line["Else"]
                self.lines(other["List"] if other["is"] == "BlockStmt" else [other])
                return
            self.line(line)

    def _leaves(self, body: list[Node]) -> bool:
        return bool(body) and body[-1]["is"] == "ReturnStmt"

    def line(self, node: Node) -> None:
        out, kind = self.out, node["is"]
        if kind == "ReturnStmt":
            self.leave(node.get("Results", []))
        elif kind == "AssignStmt":
            self.assign(node)
        elif kind == "IncDecStmt":
            sign = "+" if node["Tok"] == "++" else "-"
            self.store(
                node["X"],
                out.arithmetic(sign, self.code(self.value(node["X"])), number(1)),
            )
        elif kind == "DeclStmt":
            self.declared(node["Decl"])
        elif kind == "BlockStmt":
            self.lines(node["List"]) if node["List"] else None
        elif kind == "IfStmt":
            if node.get("Init"):
                self.line(node["Init"])
            test = self.value(node["Cond"])
            if test.text == "false" and "Else" not in node:
                # The only such test is `err != nil` after a call that fails
                # by itself in Kosika.
                if not self._gives_up(node["Body"]["List"]):
                    raise NotYet("an error that is dealt with")
                return
            with out.block(f"if {test.text}"):
                self.lines(node["Body"]["List"])
            if node.get("Else"):
                out.lines.pop()
                with out.block("} else"):
                    self.line(node["Else"])
        elif kind == "ForStmt":
            self.loop(node)
        elif kind == "RangeStmt":
            self.through(node)
        elif kind == "SwitchStmt":
            self.switch(node)
        elif kind == "BranchStmt":
            if "Label" in node or node["Tok"] not in ("break", "continue"):
                raise NotYet("a jump to a label")
            if node["Tok"] == "continue" and self.after[-1]:
                self.line(self.after[-1])
            out.say(node["Tok"])
        elif kind == "ExprStmt" and node["X"]["is"] == "CallExpr":
            self.change(node["X"])
        elif kind != "EmptyStmt":
            raise NotYet(kind)

    def _gives_up(self, body: list[Node]) -> bool:
        if len(body) != 1 or body[0]["is"] != "ReturnStmt":
            return False
        last = (body[0].get("Results") or [{}])[-1]
        return self.shape == "error" and last.get("Name") != "nil"

    def leave(self, given: list[Node]) -> None:
        out = self.out
        if not given and self.results:
            if self.shape != "plain":
                raise NotYet("a bare return of several results")
            out.say(f"return {out.names[self.results[0]['id']]}")
            return
        if self.shape == "error":
            if len(given) == 1:
                out.say(f"return {self.value(given[0]).text}")
                return
            if given[1].get("Name") != "nil":
                out.say(f"fail {self.problem(given[1])}")
                return
        if self.shape == "found":
            if len(given) != 2 or not isinstance(given[1].get("value"), bool):
                raise NotYet("a result that says whether it was found, worked out")
            if not given[1]["value"]:
                out.say("return null")
                return
        out.say(f"return {self.fit(self.value(given[0]), self.kinds[0]).text}")

    def problem(self, node: Node) -> str:
        said = '"a problem"'
        if (
            node["is"] == "CallExpr"
            and _called(node["Fun"]) in _ERRORS
            and node["Args"]
        ):
            self.packages.add(_called(node["Fun"]).split(".")[0])
            words = node["Args"][0].get("value")
            said = quoted(words) if isinstance(words, str) else said
            for part in node["Args"]:
                self.value(part) if _called(part) != "err" and part.get(
                    "type"
                ) != "error" else None
        elif node["is"] == "BasicLit" and isinstance(node.get("value"), str):
            said = quoted(node["value"])
        elif (
            node["is"] == "Ident"
            and node.get("top")
            and node.get("id") in self.package.values
        ):
            place, value = self.package.values[node["id"]]
            if (
                value is None
                or value["is"] != "CallExpr"
                or _called(value["Fun"]) not in _ERRORS
            ):
                raise NotYet("an error made elsewhere")
            self.keep(place)
            return self.problem(value)
        elif node["is"] != "Ident":
            raise NotYet("an error that is worked out")
        return said

    def keep(self, place: Node) -> None:
        """This declaration is needed to run the original."""

        if place not in self.used:
            for spec in place["Specs"]:
                for value in spec.get("Values", []):
                    if place["Tok"] != "const" and not (
                        value["is"] == "CallExpr" and _called(value["Fun"]) in _ERRORS
                    ):
                        self.value(value)
            self.used.append(place)

    def declared(self, node: Node) -> None:
        for spec in node["Specs"]:
            if spec["is"] != "ValueSpec":
                raise NotYet("a type inside a function")
            if node["Tok"] == "const":
                continue
            given = spec.get("Values", [])
            if given and len(given) != len(spec["Names"]):
                raise NotYet("several values from one call")
            for at, name in enumerate(spec["Names"]):
                kind = self.package.type(name)
                size = re.match(r"\[(\d+)\]", name.get("type", ""))
                if given:
                    value = self.value(given[at])
                elif size:
                    value = self.filled(name["type"])
                else:
                    value = E(self.zero(kind), kind)
                self.begin(name, value, kind)

    def filled(self, kind: str) -> E:
        size = re.match(r"\[(\d+)\](.*)", kind)
        if not size:
            made = self.package.named(kind)
            return E(self.zero(made), made)
        inner = self.filled(size[2])
        return E(
            f"for _ in 0 until {size[1]} {{ {inner.text} }}", inner.type + "[]", WHOLE
        )

    def begin(self, name: Node, value: E, kind: str = "") -> None:
        if name["Name"] == "_":
            return
        kind = kind or self.package.type(name)
        own = self.out.fresh(_field(name["Name"]))
        self.out.names[name["id"]] = own
        word = "var" if name["id"] in self.changed else "let"
        plain = "Text" if kind == "Builder" else kind
        said = (
            f": {kosika_type(plain)}"
            if plain.endswith(("[]", "{}")) or plain in self.package.records
            else ""
        )
        self.out.say(f"{word} {own}{said} = {self.fit(value, plain).text}")

    def assign(self, node: Node) -> None:
        out, left, right, sign = self.out, node["Lhs"], node["Rhs"], node["Tok"]
        if sign not in ("=", ":="):
            made = self.operate(
                sign[:-1],
                self.value(left[0]),
                self.value(right[0]),
                left[0].get("type", ""),
            )
            self.store(left[0], made)
            return
        if len(left) == len(right) == 1:
            value = self.value(right[0])
            source = _root(right[0])
            if (
                source
                and value.type.endswith(("[]", "{}"))
                and {source, _root(left[0])} & self.changed
                and not re.match(r"\[\d", right[0].get("type", ""))
            ):
                raise NotYet("two names for one list that changes")
            self.give(left[0], value, sign)
            return
        if len(left) == len(right):
            kept = []
            for one in map(self.value, right):
                name = out.fresh("kept")
                told = (
                    f": {kosika_type(one.type)}"
                    if one.type.endswith(("[]", "{}"))
                    else ""
                )
                out.say(f"let {name}{told} = {one.text}")
                kept.append(E(name, one.type))
            for name, one in zip(left, kept):
                self.give(name, one, sign)
            return
        if len(left) == 2 and len(right) == 1:
            self.pair(left, right[0], sign)
            return
        raise NotYet("several values from one call")

    def pair(self, left: list[Node], right: Node, sign: str) -> None:
        """`v, ok := m[key]` and `v, err := f(x)`."""

        out = self.out
        if right["is"] == "IndexExpr":
            held = self.value(right["X"])
            if held.type.endswith("{}"):
                name, inner = out.fresh("found"), held.type[:-2]
                key = self.value(right["Index"])
                out.say(
                    f"let {name}: {kosika_type(inner)}? = {held.at(ATOM)}.get(key: {key.text})"
                )
                self.give(
                    left[0], E(f"{name}.or(default: {self.zero(inner)})", inner), sign
                )
                self.give(left[1], E(f"{name} != null", "Bool", COMPARE), sign)
                return
        if right["is"] == "CallExpr":
            called = _called(right["Fun"])
            shape = ""
            if called in self.package.functions:
                results = [
                    self.package.type(f["Type"])
                    for f in self.package.functions[called]["Type"]["Results"]["List"]
                ]
                shape = (
                    {"Error": "error", "Bool": "found"}.get(results[-1], "")
                    if len(results) == 2
                    else ""
                )
            if shape == "found":
                name = out.fresh("found")
                made = self.value(right)
                out.say(f"let {name}: {kosika_type(made.type)} = {made.text}")
                inner = made.type[:-1]
                self.give(
                    left[0], E(f"{name}.or(default: {self.zero(inner)})", inner), sign
                )
                self.give(left[1], E(f"{name} != null", "Bool", COMPARE), sign)
                return
            if shape == "error" or called in ("strconv.Atoi", "strconv.ParseFloat"):
                if left[1]["Name"] == "_":
                    raise NotYet("an error that is thrown away")
                self.give(left[0], self.value(right), sign)
                out.names[left[1]["id"]] = "null"
                return
        raise NotYet("several values from one call")

    def give(self, left: Node, value: E, sign: str) -> None:
        if left["is"] == "Ident" and left["Name"] == "_":
            return
        if sign == ":=" and left.get("id") not in self.out.names:
            self.begin(left, value)
        else:
            self.store(left, value)

    def store(self, left: Node, value: E) -> None:
        out = self.out
        if left["is"] == "ParenExpr":
            left = left["X"]
        if left["is"] == "Ident":
            if left.get("top") or left.get("id") not in out.names:
                raise NotYet("changing something outside the function")
            out.say(
                f"{out.names[left['id']]} = {self.fit(value, self.package.type(left)).text}"
            )
            return
        held = self.value(left["X"])
        if left["is"] == "IndexExpr" and held.type.endswith(("[]", "{}")):
            key, value = self.value(left["Index"]), self.fit(value, held.type[:-2])
            if left["X"]["is"] == "Ident":
                out.say(f"{held.text}[{key.text}] = {value.text}")
                return
            name = out.fresh("row")
            out.say(f"var {name} = {held.text}")
            out.say(f"{name}[{key.text}] = {value.text}")
            self.store(left["X"], E(name, held.type))
            return
        if left["is"] == "SelectorExpr" and held.type in self.package.records:
            field = _field(left["Sel"]["Name"])
            value = self.fit(value, self.package.records[held.type].fields[field])
            self.store(
                left["X"], E(f"{{..{held.text}, {field}: {value.text}}}", held.type)
            )
            return
        raise NotYet("giving a value to this")

    def change(self, call: Node) -> None:
        out, called = self.out, _called(call["Fun"])
        if called == "panic":
            said = call["Args"][0].get("value")
            if said is None:
                self.problem(call["Args"][0])
            out.say(f"fail {quoted(str(said or 'panic'))}")
            return
        if called == "delete":
            held, key = self.value(call["Args"][0]), self.value(call["Args"][1])
            self.store(call["Args"][0], out.method(held, "remove", held.type, key=key))
            return
        if called in (
            "sort.Ints",
            "sort.Strings",
            "sort.Float64s",
            "slices.Sort",
            "slices.Reverse",
        ):
            self.packages.add(called.split(".")[0])
            held = self.value(call["Args"][0])
            if not called.endswith("Reverse") and not (
                is_number(held.type[:-2]) or held.type == "Text[]"
            ):
                raise NotYet(called)
            self.store(
                call["Args"][0],
                out.method(
                    held, "reverse" if called.endswith("Reverse") else "sort", held.type
                ),
            )
            return
        fun = call["Fun"]
        if fun["is"] == "SelectorExpr" and fun["X"].get("type") == "Builder":
            does, held = fun["Sel"]["Name"], self.value(fun["X"])
            if does in ("WriteString", "WriteByte", "WriteRune"):
                one = self.letter(self.value(call["Args"][0]))
                self.store(fun["X"], out.add(held, one))
                return
            if does == "Reset":
                self.store(fun["X"], E('""', "Text"))
                return
            if does == "Grow":
                self.value(call["Args"][0])
                return
        raise NotYet(f"the call {called or 'of a method'}")

    def _ids(self, node: Any, changed: bool = False) -> set[str]:
        found = set()
        for part in _every(node):
            if not changed and part.get("is") == "Ident":
                found.add(part.get("id", ""))
            if changed and part.get("is") == "AssignStmt":
                found |= {_root(left) for left in part["Lhs"]}
            if changed and part.get("is") == "IncDecStmt":
                found.add(_root(part["X"]))
            if changed and part.get("is") == "ExprStmt" and part["X"].get("Args"):
                found.add(_root(part["X"]["Args"][0]))
        return found - {""}

    def loop(self, node: Node) -> None:
        out = self.out
        first, test, after = node.get("Init"), node.get("Cond"), node.get("Post")
        body = node["Body"]["List"]
        counted = (
            first and test and after
            and first["is"] == "AssignStmt" and first["Tok"] == ":=" and len(first["Lhs"]) == 1
            and after["is"] == "IncDecStmt" and after["Tok"] == "++"
            and test["is"] == "BinaryExpr" and test["Op"] in ("<", "<=")
            and test["X"].get("id") == first["Lhs"][0]["id"] == after["X"].get("id")
            and first["Lhs"][0]["id"] not in self._ids(body, changed=True)
            and first["Lhs"][0]["id"] not in self._ids(test["Y"])
            and not self._ids(test["Y"]) & self._ids(body, changed=True)
            and self.package.type(first["Lhs"][0]) == "Int"
        )  # fmt: skip
        if counted:
            assert first and test
            start, end = self.value(first["Rhs"][0]), self.value(test["Y"])
            own = out.fresh(_field(first["Lhs"][0]["Name"]))
            out.names[first["Lhs"][0]["id"]] = own
            word = "until" if test["Op"] == "<" else "to"
            self.after.append(None)
            with out.block(f"for {own} in {start.at(ADD)} {word} {end.at(ADD)}"):
                self.lines(body)
            self.after.pop()
            return
        if first:
            self.line(first)
        self.after.append(after)
        with out.block(f"while {self.value(test).text if test else 'true'}"):
            self.lines(body)
            if after and not (body and body[-1]["is"] in ("ReturnStmt", "BranchStmt")):
                self.line(after)
        self.after.pop()

    def through(self, node: Node) -> None:
        out = self.out
        held = self.value(node["X"])
        key, one = node.get("Key"), node.get("Value")
        key = None if key and key.get("Name") == "_" else key
        one = None if one and one.get("Name") == "_" else one
        if node.get("Tok") == "=" and (key or one):
            raise NotYet("a loop that gives older names a value")
        if held.type.endswith("{}"):
            raise NotYet("going through a map, whose order Go changes every time")
        body, inner = node["Body"]["List"], self._ids(node["Body"], changed=True)
        source = _root(node["X"])
        self.after.append(None)
        if is_number(held.type):
            own = out.fresh(_field(key["Name"]) if key else "turn")
            head = f"for {own} in 0 until {held.at(ADD)}"
            if key:
                out.names[key["id"]] = own
            with out.block(head):
                self.own(key, inner, "Int")
                self.lines(body)
            self.after.pop()
            return
        if is_text(held.type):
            out.english = out.english or key is not None
            held = out.method(held, "chars", "Rune[]")
        if not held.text.isidentifier() or source in inner:
            if key or source in inner:
                name = out.fresh("items")
                out.say(f"let {name} = {held.text}")
                held = E(name, held.type)
        if key:
            at = out.fresh(_field(key["Name"]))
            out.names[key["id"]] = at
            with out.block(f"for {at} in 0 until {held.at(ATOM)}.length()"):
                self.own(key, inner, "Int")
                if one:
                    self.begin(one, E(f"{held.text}[{at}]", held.type[:-2]))
                self.lines(body)
        else:
            own = out.fresh(_field(one["Name"]) if one else "each")
            if one:
                out.names[one["id"]] = own
            with out.block(f"for {own} in {held.at(ATOM)}"):
                self.own(one, inner, held.type[:-2])
                self.lines(body)
        self.after.pop()

    def own(self, name: Node | None, inner: set[str], kind: str) -> None:
        """A loop's name that the body changes needs one of its own."""

        if name and name["id"] in inner:
            old = self.out.names[name["id"]]
            made = self.out.fresh(_field(name["Name"]))
            self.out.names[name["id"]] = made
            self.out.say(f"var {made} = {old}")

    def switch(self, node: Node) -> None:
        out = self.out
        if node.get("Init"):
            self.line(node["Init"])
        tag = None
        if node.get("Tag"):
            made = self.value(node["Tag"])
            name = out.fresh("which")
            out.say(f"let {name} = {made.text}")
            tag = E(name, made.type)
        cases, other = [], None
        for case in node["Body"]["List"]:
            for part in self._outside_loops(case["Body"]):
                if part.get("is") == "BranchStmt" and part["Tok"] in (
                    "break",
                    "fallthrough",
                ):
                    raise NotYet("break or fallthrough in a switch")
            if case.get("List"):
                tests = [self.value(t) for t in case["List"]]
                if tag:
                    tests = [self.same(tag, t, True) for t in tests]
                cases.append(
                    (
                        tests[0] if len(tests) == 1 else out.both("or", tests),
                        case["Body"],
                    )
                )
            else:
                other = case["Body"]
        if not cases:
            self.lines(other or [])
            return
        for at, (test, body) in enumerate(cases):
            if at:
                out.lines.pop()
            with out.block(f"{'} else ' if at else ''}if {test.text}"):
                self.lines(body)
        if other is not None:
            out.lines.pop()
            with out.block("} else"):
                self.lines(other)

    def _outside_loops(self, node: Any) -> Any:
        if isinstance(node, list):
            for part in node:
                yield from self._outside_loops(part)
        elif isinstance(node, dict):
            yield node
            for part in node.values():
                if isinstance(part, (dict, list)) and node.get("is") not in (
                    "ForStmt",
                    "RangeStmt",
                    "SwitchStmt",
                ):
                    yield from self._outside_loops(part)

    # expressions

    def fit(self, value: E, want: str) -> E:
        want = "Text" if want == "Builder" else want
        if want == "Rune" and value.type == "Int":
            return self.letter(value)
        if is_number(want) and value.type == "Rune":
            return self.code(value)
        if want.endswith("[]") and value.type == "Null":
            return E("[]", want)
        if want.endswith("{}") and value.type == "Null":
            return E("{}", want)
        if "Error" in want + value.type or "Null" in value.type:
            raise NotYet("an error kept as a value")
        joined(value.type, want)
        return value

    def letter(self, value: E) -> E:
        if value.type == "Int":
            return E(f"{self.out.help('letter_of')}({value.text})", "Rune")
        return value

    def code(self, value: E) -> E:
        if value.type == "Rune":
            return E(f"{self.out.help('code_of')}({value.text})", "Int")
        return value

    def constant(self, node: Node) -> E:
        value, kind = node["value"], self.package.type(node)
        if isinstance(value, dict):
            value = value["float"]
        if kind == "Rune":
            if not 0 <= value < 0x110000 or 0xD800 <= value < 0xE000:
                raise NotYet("a letter that is not one")
            return E(quoted(chr(value)), "Rune")
        self.out.mentioned.append(value)
        if isinstance(value, bool):
            return E("true" if value else "false", "Bool")
        if isinstance(value, str):
            return E(quoted(value), "Text")
        if kind == "Float":
            value = float(value)
            made = number(value)
            return E(made.text, "Float", made.hold)
        return number(value)

    def value(self, node: Node) -> E:
        out, kind = self.out, node["is"]
        if "value" in node and not node.get("istype"):
            for part in _every(node):
                place = self.package.values.get(part.get("id", ""))
                if place and place[0] not in self.used:
                    self.used.append(place[0])
                if part.get("what") == "PkgName":
                    self.package_named(part["Name"])
                if part.get("is") == "CallExpr" and _called(part["Fun"]) not in (
                    "len",
                    "float64",
                    "int",
                    "int64",
                    "string",
                    "rune",
                    "byte",
                    "min",
                    "max",
                ):
                    raise NotYet("a constant from a call")
            return self.constant(node)
        if kind == "Ident":
            return self.name(node)
        if kind == "ParenExpr":
            return self.value(node["X"])
        if kind == "BinaryExpr":
            return self.binary(node)
        if kind == "UnaryExpr":
            held = self.value(node["X"])
            if node["Op"] == "!":
                return out.negated(held)
            if node["Op"] == "-" and is_number(held.type):
                return E(f"-{held.at(ATOM)}", held.type, MINUS)
            raise NotYet(f"the operator {node['Op']}")
        if kind == "IndexExpr":
            held, at = self.value(node["X"]), self.code(self.value(node["Index"]))
            if held.type.endswith("{}"):
                inner = held.type[:-2]
                return E(
                    f"{held.at(ATOM)}.get(key: {at.text}).or(default: {self.zero(inner)})",
                    inner,
                )
            if is_text(held.type):
                out.english = True
                return out.method(
                    held,
                    "slice",
                    "Rune",
                    start=at,
                    end=E(f"{at.at(ADD)} + 1", "Int", ADD),
                )
            if held.type.endswith("[]"):
                return E(f"{held.at(ATOM)}[{at.text}]", held.type[:-2])
        if kind == "SliceExpr" and not node.get("Slice3"):
            held = self.value(node["X"])
            out.english = out.english or is_text(held.type)
            low = self.value(node["Low"]) if node.get("Low") else number(0)
            high = (
                self.value(node["High"])
                if node.get("High")
                else E(f"{held.at(ATOM)}.length()", "Int")
            )
            return out.method(
                held,
                "slice",
                "Text" if is_text(held.type) else held.type,
                start=low,
                end=high,
            )
        if kind == "SelectorExpr":
            held = self.value(node["X"])
            record = self.package.records.get(held.type)
            field = _field(node["Sel"]["Name"])
            if record and field in record.fields:
                return E(f"{held.at(ATOM)}.{field}", record.fields[field])
        if kind == "CompositeLit":
            return self.literal(node)
        if kind == "CallExpr":
            return self.call(node)
        raise NotYet(
            {"FuncLit": "a function inside a function", "StarExpr": "a pointer"}.get(
                kind, kind
            )
        )

    def package_named(self, name: str) -> None:
        if name not in _PACKAGES:
            raise NotYet(f"the package {name}")
        self.packages.add(name)

    def name(self, node: Node) -> E:
        if node["Name"] == "nil":
            return E("null", "Null")
        key = node.get("id", "")
        if key in self.out.names:
            kind = self.package.type(node)
            return E(self.out.names[key], {"Builder": "Text"}.get(kind, kind))
        if node.get("top") and key in self.package.values:
            place, value = self.package.values[key]
            if value is None:
                raise NotYet(f"the name {node['Name']}")
            made = self.value(value)
            self.keep(place)
            own = self.out.fresh(_field(node["Name"]))
            self.out.names[key] = own
            self.early.append(f"  let {own}: {kosika_type(made.type)} = {made.text}")
            return E(own, made.type)
        raise NotYet(f"the name {node['Name']}")

    def literal(self, node: Node) -> E:
        kind = self.package.type(node)
        given = node.get("Elts") or []
        if kind in self.package.records:
            self.keep(self.package.places[kind])
            fields = self.package.records[kind].fields
            said = {}
            for name, one in zip(fields, given):
                keyed = one["is"] == "KeyValueExpr"
                said[_field(one["Key"]["Name"]) if keyed else name] = (
                    one["Value"] if keyed else one
                )
            parts = [
                f"{f}: {self.fit(self.value(said[f]), t).text if f in said else self.zero(t)}"
                for f, t in fields.items()
            ]
            return E("{" + ", ".join(parts) + "}", kind)
        inner = kind[:-2]
        if kind.endswith("{}"):
            pairs = [
                (self.value(e["Key"]), self.fit(self.value(e["Value"]), inner))
                for e in given
            ]
            if any(not k.text.startswith('"') for k, _ in pairs):
                raise NotYet("a map key that is worked out")
            return E(
                "{" + ", ".join(f"{k.text}: {v.text}" for k, v in pairs) + "}", kind
            )
        if kind.endswith("[]"):
            size = re.match(r"\[(\d+)\]", node.get("type", ""))
            if any(e["is"] == "KeyValueExpr" for e in given):
                raise NotYet("a list written with places")
            if size and int(size[1]) != len(given):
                if given:
                    raise NotYet("a list that is only partly written")
                return self.filled(node["type"])
            return E(
                f"[{', '.join(self.fit(self.value(e), inner).text for e in given)}]",
                kind,
            )
        raise NotYet(f"a {kind} written out")

    def same(self, a: E, b: E, equal: bool) -> E:
        if {a.type, b.type} == {"Rune", "Int"}:
            a, b = self.code(a), self.code(b)
        if "Null" in (a.type, b.type):
            other = a if b.type == "Null" else b
            if other.text == "null":
                return E("true" if equal else "false", "Bool")
            if other.type.endswith(("[]", "{}")):
                raise NotYet("a list compared with nil")
            raise NotYet("nil")
        return self.out.same(a, b, equal)

    def binary(self, node: Node) -> E:
        out, sign = self.out, node["Op"]
        if sign in ("==", "!=") and "error" in (
            node["X"].get("type"),
            node["Y"].get("type"),
        ):
            names = [
                self.out.names.get(n.get("id", ""), n.get("Name"))
                for n in (node["X"], node["Y"])
            ]
            if set(names) <= {"null", "nil"}:
                return E("true" if sign == "==" else "false", "Bool")
            raise NotYet("comparing errors")
        before = out.english
        a, b = self.value(node["X"]), self.value(node["Y"])
        if _called(node["X"].get("Fun")) == "len" and node["Y"].get("value") == 0:
            # Bytes or letters, none is none.
            out.english = before
        if sign in ("&&", "||"):
            return out.both("and" if sign == "&&" else "or", [a, b])
        if sign in ("==", "!="):
            return self.same(a, b, sign == "==")
        if sign in ("<", "<=", ">", ">="):
            if {a.type, b.type} == {"Rune", "Int"}:
                a, b = self.code(a), self.code(b)
            return out.ordered(sign, a, b)
        return self.operate(sign, a, b, node.get("type", ""))

    def operate(self, sign: str, a: E, b: E, kind: str) -> E:
        out = self.out
        if (
            sign == "+"
            and is_text(a.type)
            and is_text(b.type)
            and kind.endswith("string")
        ):
            return out.add(a, b)
        a, b = self.code(a), self.code(b)
        if sign in ("+", "-", "*"):
            made = out.arithmetic(sign, a, b)
        elif sign == "/" and "Float" in (a.type, b.type):
            made = out.arithmetic("/", a, b)
        elif sign == "/":
            made = E(
                f"{out.help('toward_zero')}({out.arithmetic('/', a, b).text})", "Int"
            )
        elif sign == "%":
            made = E(f"{out.help('remainder')}({a.text}, {b.text})", "Int")
        elif sign == "&" and b.text == "1" and a.type == "Int":
            made = E(f"{a.at(TIMES)} % 2", "Int", TIMES)
        elif sign in ("<<", ">>") and a.type == b.type == "Int":
            two = E(f"(2).power(exponent: {b.text})", "Int")
            made = out.arithmetic("*" if sign == "<<" else "/", a, two)
            made = made if sign == "<<" else out.method(made, "floor", "Int")
        else:
            raise NotYet(f"the operator {sign}")
        return made

    def call(self, node: Node) -> E:
        out, fun, args = self.out, node["Fun"], node.get("Args") or []
        called = _called(fun)
        if fun.get("istype") or fun["is"] == "ArrayType":
            return self.turned(self.package.type(fun), self.value(args[0]), node)
        if called == "make":
            kind = self.package.type(args[0])
            if kind.endswith("{}"):
                return E("{}", kind)
            many = self.value(args[1])
            if many.text == "0":
                return E("[]", kind)
            return E(
                f"for _ in 0 until {many.at(ADD)} {{ {self.zero(kind[:-2])} }}",
                kind,
                WHOLE,
            )
        if called in self.package.functions and fun.get("top"):
            made = self.package.functions[called]
            if any(
                f["Type"]["is"] == "Ellipsis" for f in made["Type"]["Params"]["List"]
            ):
                raise NotYet("a call with any number of values")
            kinds = [
                self.package.type(f["Type"])
                for f in made["Type"]["Params"]["List"]
                for _ in f.get("Names") or [0]
            ]
            if len(kinds) != len(args):
                raise NotYet("the results of one call given to another")
            given = [self.fit(self.value(a), k) for a, k in zip(args, kinds)]
            self.calls.append(called)
            names = _parameter_names(self.package, made)
            results = [
                self.package.type(f["Type"]) for f in made["Type"]["Results"]["List"]
            ]
            kind = results[0] + (
                "?" if len(results) == 2 and results[1] == "Bool" else ""
            )
            return E(
                f"{self.package.called(called)}({', '.join(f'{n}: {g.at(OR)}' for n, g in zip(names, given))})",
                kind,
            )
        if fun["is"] == "SelectorExpr" and fun["X"].get("type") == "Builder":
            held = self.value(fun["X"])
            if fun["Sel"]["Name"] == "String":
                return held
            if fun["Sel"]["Name"] == "Len":
                out.english = True
                return out.method(held, "length", "Int")
        if "." in called:
            self.package_named(called.split(".")[0])
        if called == "fmt.Sprintf":
            return self.told(args)
        given = [self.value(a) for a in args]
        if called == "append":
            held = given[0]
            spread = len(args) == 2 and (
                given[1].type == held.type
                or held.type == "Rune[]"
                and given[1].type == "Text"
            )
            if spread:
                other = (
                    out.method(given[1], "chars", "Rune[]")
                    if is_text(given[1].type)
                    else given[1]
                )
                return out.method(held, "concat", held.type, other=other)
            for one in given[1:]:
                held = out.method(
                    held, "append", held.type, item=self.fit(one, held.type[:-2])
                )
            return held
        return self.known(called, given)

    def turned(self, kind: str, value: E, node: Node) -> E:
        out = self.out
        if kind == "Rune":
            return value if value.type in ("Rune", "Int") else self._no(kind)
        if kind == "Int":
            if value.type == "Float":
                return E(f"{out.help('toward_zero')}({value.text})", "Int")
            return self.code(value)
        if kind == "Float" and is_number(value.type):
            return E(value.text, "Float", value.hold)
        if kind == "Text":
            if value.type == "Rune[]":
                return out.method(value, "join", "Text", separator=E('""', "Text"))
            if value.type == "Text":
                return value
            made = self.letter(value)
            return E(made.text, "Text", made.hold)
        if "byte" in (node.get("type", ""), node["Args"][0].get("type", "")) or "[]byte" in (
            node.get("type", ""), node["Args"][0].get("type", "")):  # fmt: skip
            out.english = True
        if kind == "Rune[]" and value.type == "Text":
            return out.method(value, "chars", "Rune[]")
        if kind == value.type:
            return value
        return self._no(kind)

    def _no(self, kind: str) -> E:
        raise NotYet(f"turning a value into {kind}")

    def told(self, args: list[Node]) -> E:
        out, shape = self.out, args[0].get("value")
        if not isinstance(shape, str):
            raise NotYet("a format that is worked out")
        given = [self.value(a) for a in args[1:]]
        parts, at = [], 0
        for piece in re.findall(r"%%|%[^a-zA-Z%]*[a-zA-Z]|[^%]+", shape):
            if piece == "%%":
                parts.append(E('"%"', "Text"))
            elif not piece.startswith("%"):
                parts.append(E(quoted(piece), "Text"))
            else:
                if at >= len(given):
                    raise NotYet("a format with too few values")
                one, at = given[at], at + 1
                digits = re.fullmatch(r"%\.(\d+)f", piece)
                if (
                    piece in ("%s", "%v")
                    and one.type == "Text"
                    or piece == "%c"
                    and one.type == "Rune"
                ):
                    parts.append(one)
                elif piece in ("%d", "%v") and one.type == "Int":
                    parts.append(out.method(one, "to_text", "Text"))
                elif digits and one.type == "Float":
                    parts.append(
                        out.method(
                            one, "to_fixed", "Text", digits=number(int(digits[1]))
                        )
                    )
                elif piece in ("%t", "%v") and one.type == "Bool":
                    parts.append(
                        E(
                            f'if {one.text} {{ "true" }} else {{ "false" }}',
                            "Text",
                            WHOLE,
                        )
                    )
                else:
                    raise NotYet(f"the format {piece}")
        if at != len(given) or not parts:
            raise NotYet("a format with too many values")
        return E(
            " + ".join(p.at(TIMES) for p in parts),
            "Text",
            ADD if len(parts) > 1 else parts[0].hold,
        )

    def known(self, called: str, given: list[E]) -> E:
        """The functions of Go's own library that have a Kosika method."""

        out = self.out
        if called.startswith(("strings.Index", "strings.LastIndex", "unicode.Is")):
            out.english = True
        one = given[0] if given else E("", "")
        two = given[1] if len(given) > 1 else E("", "")
        texts = {
            "strings.Contains": ("contains", "part", "Bool"), "strings.HasPrefix": ("starts_with", "prefix", "Bool"),
            "strings.HasSuffix": ("ends_with", "suffix", "Bool"), "strings.Split": ("split", "separator", "Text[]"),
            "strings.Count": ("count", "part", "Int"), "strings.Repeat": ("repeat", "times", "Text"),
            "strings.Join": ("join", "separator", "Text"), "strings.ContainsRune": ("contains", "part", "Bool"),
        }  # fmt: skip
        if called in texts:
            name, key, kind = texts[called]
            return out.method(one, name, kind, **{key: two})
        simple = {
            "strings.ToUpper": ("upper", "Text"), "strings.ToLower": ("lower", "Text"), "strings.TrimSpace": ("trim", "Text"),
            "strings.Fields": ("words", "Text[]"), "utf8.RuneCountInString": ("length", "Int"), "unicode.ToUpper": ("upper", "Rune"),
            "unicode.ToLower": ("lower", "Rune"), "math.Abs": ("abs", "Float"), "math.Floor": ("floor", "Float"),
            "math.Ceil": ("ceil", "Float"), "math.Sqrt": ("sqrt", "Float"), "math.Exp": ("exp", "Float"), "math.Log": ("log", "Float"),
            "strconv.Itoa": ("to_text", "Text"),
        }  # fmt: skip
        if called in simple:
            name, kind = simple[called]
            if name in ("sqrt", "exp", "log"):
                out.nearly = True
            return out.method(
                self.letter(one) if called.startswith("unicode") else one, name, kind
            )
        if called == "len":
            out.english = out.english or is_text(one.type)
            return out.method(one, "length", "Int")
        if called in ("min", "max", "math.Min", "math.Max") and all(
            is_number(g.type) for g in given
        ):
            for other in given[1:]:
                one = out.method(
                    one, called[-3:].lower(), joined(one.type, other.type), other=other
                )
            return one
        if called == "math.Pow":
            out.nearly = True
            return out.method(one, "power", "Float", exponent=two)
        if (
            called == "strings.ReplaceAll"
            or called == "strings.Replace"
            and given[3].text == "-1"
        ):
            return out.method(one, "replace", "Text", old=two, new=given[2])
        if called in ("strings.Trim", "strings.TrimLeft", "strings.TrimRight"):
            start, end = (
                str(called != "strings.TrimRight").lower(),
                str(called != "strings.TrimLeft").lower(),
            )
            return E(
                f"{out.help('trim_of')}({one.text}, {two.text}, {start}, {end})", "Text"
            )
        if called in ("strings.TrimPrefix", "strings.TrimSuffix"):
            test, key = (
                ("starts_with", "prefix")
                if called.endswith("Prefix")
                else ("ends_with", "suffix")
            )
            size = f"{two.at(ATOM)}.length()"
            cut = (
                f"drop(count: {size})"
                if key == "prefix"
                else f"take(count: {one.at(ATOM)}.length() - {size})"
            )
            return E(
                f"if {out.method(one, test, 'Bool', **{key: two}).text} {{ {one.at(ATOM)}.{cut} }} else {{ {one.text} }}",
                "Text",
                WHOLE,
            )
        if called in ("strings.Index", "strings.IndexByte", "strings.IndexRune"):
            return E(
                f"{one.at(ATOM)}.index_of(part: {two.text}).or(default: -1)", "Int"
            )
        if called in ("strings.LastIndex", "strings.LastIndexByte"):
            return E(f"{out.help('last_place')}({one.text}, {two.text})", "Int")
        if called == "strings.EqualFold":
            return E(
                f"{one.at(ATOM)}.lower() == {two.at(ATOM)}.lower()", "Bool", COMPARE
            )
        if called == "strconv.Atoi":
            return E(f"{out.help('whole_from')}({one.text})", "Int")
        if called == "slices.Contains":
            return out.method(
                one, "contains", "Bool", item=self.fit(two, one.type[:-2])
            )
        if called in ("slices.Max", "slices.Min") and is_number(one.type[:-2]):
            return E(f"{one.at(ATOM)}.{called[-3:].lower()}().value()", one.type[:-2])
        classes = {"unicode.IsDigit": string.digits, "unicode.IsLetter": string.ascii_letters, "unicode.IsUpper": string.ascii_uppercase,
                   "unicode.IsLower": string.ascii_lowercase, "unicode.IsSpace": " \t\n\r\x0b\x0c"}  # fmt: skip
        if called in classes:
            return E(
                f"{quoted(classes[called])}.contains(part: {self.letter(one).text})",
                "Bool",
            )
        raise NotYet(f"the call {called or 'of a method'}")


def _parameter_names(package: Package, node: Node) -> list[str]:
    out = Writer()
    out.taken |= {package.called(n) for n in package.functions}
    return [
        out.fresh(_field(one["Name"]))
        for f in node["Type"]["Params"]["List"]
        for one in f.get("Names") or [{"Name": "_"}]
    ]


# ------------------------------------------------------------ a whole file


def read(package: Package, name: str) -> Read:
    done: dict[str, tuple[_Function, str]] = {}
    waiting = [name]
    while waiting:
        current = waiting.pop()
        if current in done:
            continue
        made = _Function(package, package.functions[current])
        done[current] = made, made.read()
        waiting.extend(made.calls)
    first = done[name][0]
    texts = [text for _, text in done.values()]
    helpers = {h for made, _ in done.values() for h in made.out.helpers}
    if "remainder" in helpers:
        helpers.add("toward_zero")
    if helpers & {package.called(n) for n in done}:
        raise NotYet("a name that Kosika's helpers use")
    # Only the records it uses, and the records inside those.
    wanted = re.sub(r'//.*|"(\\.|[^"\\])*"', "", "\n".join(texts))
    names = [n for n in package.records if re.search(rf"\b{n}\b", wanted)]
    for one in names:
        inner = map(_bare, package.records[one].fields.values())
        names += [n for n in inner if n in package.records and n not in names]
    records = [package.records[n] for n in dict.fromkeys(names)]
    shown = [
        f"record {r.name} {{ "
        + "  ".join(f"{f}: {kosika_type(t)}" for f, t in r.fields.items())
        + " }"
        for r in records
    ]
    source = (
        "\n\n".join([*shown, *(HELPERS[h] for h in sorted(helpers)), *reversed(texts)])
        + "\n"
    )
    places: list[Node] = [package.places[r.name] for r in records]
    for made, _ in done.values():
        places += made.used
    kept: list[str] = []
    for place in places:
        if package.text(place) not in kept:
            kept.append(package.text(place))
    bodies = [package.text(package.functions[n]) for n in done]
    needs = {p for made, _ in done.values() for p in made.packages}
    out = Read(
        name, package.called(name), source, first.parameters, first.result, package.records,
        [m for made, _ in done.values() for m in made.out.mentioned],
        any(made.out.nearly for made, _ in done.values()),
        english=bool(ENGLISH & helpers) or any(made.out.english for made, _ in done.values()),
        original="\n\n".join([*kept, *bodies]),
        imports=sorted(_PACKAGES[p] for p in needs),
        shape=first.shape,
    )  # fmt: skip
    return out


_RUNNER = """package main

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"reflect"
	"strings"
	"time"
)

type kosikaJob struct {
	Cases [][]any  `json:"cases"`
	Shape string   `json:"shape"`
}

func kosikaRune(t reflect.Type) bool { return t.Kind() == reflect.Int32 || t.Kind() == reflect.Uint8 }

func kosikaGive(v any, t reflect.Type) reflect.Value {
	out := reflect.New(t).Elem()
	switch t.Kind() {
	case reflect.Slice, reflect.Array:
		items, _ := v.([]any)
		if t.Kind() == reflect.Slice {
			out.Set(reflect.MakeSlice(t, len(items), len(items)))
		} else if len(items) != t.Len() {
			panic("skip")
		}
		for i, item := range items {
			out.Index(i).Set(kosikaGive(item, t.Elem()))
		}
	case reflect.Map:
		out.Set(reflect.MakeMap(t))
		for k, item := range v.(map[string]any) {
			out.SetMapIndex(reflect.ValueOf(k).Convert(t.Key()), kosikaGive(item, t.Elem()))
		}
	case reflect.Struct:
		for i := 0; i < t.NumField(); i++ {
			name := t.Field(i).Name
			out.Field(i).Set(kosikaGive(v.(map[string]any)[strings.ToLower(name[:1])+name[1:]], t.Field(i).Type))
		}
	case reflect.String:
		out.SetString(v.(string))
	case reflect.Bool:
		out.SetBool(v.(bool))
	case reflect.Float64:
		out.SetFloat(v.(float64))
	case reflect.Int, reflect.Int64:
		out.SetInt(int64(v.(float64)))
	case reflect.Int32:
		out.SetInt(int64([]rune(v.(string))[0]))
	case reflect.Uint8:
		if r := []rune(v.(string))[0]; r < 128 {
			out.SetUint(uint64(r))
		} else {
			panic("skip")
		}
	default:
		panic("a value of kind " + t.Kind().String())
	}
	return out
}

func kosikaTake(v reflect.Value) any {
	switch v.Kind() {
	case reflect.Slice, reflect.Array:
		out := []any{}
		for i := 0; i < v.Len(); i++ {
			out = append(out, kosikaTake(v.Index(i)))
		}
		return out
	case reflect.Map:
		out := map[string]any{}
		for _, k := range v.MapKeys() {
			out[k.String()] = kosikaTake(v.MapIndex(k))
		}
		return out
	case reflect.Struct:
		out := map[string]any{}
		for i := 0; i < v.NumField(); i++ {
			name := v.Type().Field(i).Name
			out[strings.ToLower(name[:1])+name[1:]] = kosikaTake(v.Field(i))
		}
		return out
	case reflect.String:
		return v.String()
	case reflect.Bool:
		return v.Bool()
	case reflect.Float64:
		if math.IsNaN(v.Float()) || math.IsInf(v.Float(), 0) {
			panic("not a number, or too large")
		}
		return v.Float()
	case reflect.Int, reflect.Int64:
		return v.Int()
	case reflect.Int32:
		return string(rune(v.Int()))
	case reflect.Uint8:
		if v.Uint() > 127 {
			panic("half a letter")
		}
		return string(rune(v.Uint()))
	}
	panic("an answer of kind " + v.Kind().String())
}

func kosikaTry(given []any, shape string) (said map[string]any) {
	defer func() {
		if p := recover(); p != nil {
			if p == "skip" {
				said = map[string]any{"skip": true}
				return
			}
			said = map[string]any{"fails": fmt.Sprint(p)}
		}
	}()
	f := reflect.ValueOf(KOSIKACALLED)
	values, before := []reflect.Value{}, []any{}
	for i, one := range given {
		values = append(values, kosikaGive(one, f.Type().In(i)))
		before = append(before, kosikaTake(values[i]))
	}
	var answers []reflect.Value
	if f.Type().IsVariadic() {
		answers = f.CallSlice(values)
	} else {
		answers = f.Call(values)
	}
	for i := range values {
		if !reflect.DeepEqual(before[i], kosikaTake(values[i])) {
			panic("it changes the values it is given")
		}
	}
	if shape == "error" && !answers[1].IsNil() {
		return map[string]any{"fails": fmt.Sprint(answers[1].Interface())}
	}
	if shape == "found" && !answers[1].Bool() {
		return map[string]any{"value": nil}
	}
	return map[string]any{"value": kosikaTake(answers[0])}
}

func main() {
	var job kosikaJob
	if err := json.NewDecoder(os.Stdin).Decode(&job); err != nil {
		panic(err)
	}
	all := []map[string]any{}
	for _, given := range job.Cases {
		done := make(chan map[string]any, 1)
		go func() { done <- kosikaTry(given, job.Shape) }()
		select {
		case said := <-done:
			all = append(all, said)
		case <-time.After(300 * time.Millisecond):
			all = append(all, map[string]any{"skip": true})
		}
	}
	_ = json.NewEncoder(os.Stdout).Encode(all)
}
"""


def run_original(read: Read, cases: list) -> list[dict[str, Any]]:
    imports = "".join(f'import "{one}"\n' for one in read.imports)
    with tempfile.TemporaryDirectory(prefix="kosika-original-") as folder:
        home = Path(folder)
        (home / "original.go").write_text(
            f"package main\n\n{imports}\n{read.original}\n", encoding="utf-8"
        )
        (home / "runner.go").write_text(
            _RUNNER.replace("KOSIKACALLED", read.function), encoding="utf-8"
        )
        (home / "go.mod").write_text("module original\n\ngo 1.22\n", encoding="utf-8")
        made = _built(home, "original")
        job = {"cases": cases, "shape": read.shape}
        try:
            ran = subprocess.run(
                [str(made)], cwd=home, env={}, input=json.dumps(job), capture_output=True,
                text=True, encoding="utf-8", timeout=40,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            raise NotYet("the original takes too long") from None
    if ran.returncode:
        last = (ran.stderr.strip().splitlines() or ["no reason given"])[0]
        raise NotYet(f"the original does not run: {last[:200]}")
    return json.loads(ran.stdout)


def read_files(
    paths: list[Path], names: list[str] | None = None, seed: int = 1
) -> list[Reading]:
    package = Package(paths)
    made = []
    for name in names or list(package.functions):
        if name not in package.functions:
            made.append(Reading(name, reason="the file has no function of that name"))
            continue
        try:
            made.append(prove(read(package, name), run_original, seed))
        except NotYet as problem:
            made.append(Reading(name, reason=f"not yet: {problem}"))
        except RecursionError:
            made.append(Reading(name, reason="not yet: an expression nested too deep"))
    return made
