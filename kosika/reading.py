"""Other languages read back into Kosika, and proved.

`experts.py` goes from Kosika to Python or Go. This goes the other way: a
function that already exists is read, written as Kosika, and then both are run
on the same inputs. It counts only when every answer is the same. The original
is the answer key, so nobody has to write one.

A reader knows a closed list of things. A function that uses anything else is
refused with the reason, before any of it runs, so nothing here can run code
that reaches a file or the network: only what has been read is ever run, and
that is arithmetic, text, lists and maps.

This file holds what every reader needs (types, writing, names, proving) and
`reading_python.py` and `reading_go.py` know one language each.
"""

from __future__ import annotations

import dataclasses
import functools
import json
import math
import re
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .controls import ExecutionError
from .experts import _NUMBERS, _WORDS, NotYet, _attempt, _call, open_program

#: How many inputs a reading is tried on, and how many the original must answer.
CASES = 60
ENOUGH = 5
SECONDS = 6.0
#: Kosika keeps roots and powers to nine places. Functions that use one are
#: held to that, and the answer says so.
NEARLY = 1e-8

_KOSIKA_WORDS = {
    "fn", "let", "var", "if", "else", "for", "in", "repeat", "while", "return",
    "match", "case", "try", "otherwise", "break", "continue", "true", "false",
    "null", "and", "or", "not", "fail", "where", "to", "until",
}  # fmt: skip

#: Small functions a reading may lean on, written into its file when it does.
HELPERS = {
    "last_place": (
        "// Where part begins the last time, or -1.\n"
        "fn last_place(text: Text, part: Text) -> Number {\n"
        "  if part.length() == 0 { return text.length() }\n"
        '  let back = text.chars().reverse().join(separator: "")\n'
        '  let at = back.index_of(part: part.chars().reverse().join(separator: "")).or(default: -1)\n'
        "  return if at < 0 { -1 } else { text.length() - at - part.length() }\n}"
    ),
    "remainder": (
        "// What is left after dividing, with the sign of a.\n"
        "fn remainder(a: Number, b: Number) -> Number {\n"
        '  if b == 0 { fail "division by zero" }\n'
        "  return a - b * toward_zero(a / b)\n}"
    ),
    "whole_from": (
        "// A whole number written as text. Anything else fails.\n"
        "fn whole_from(text: Text) -> Number {\n"
        "  let digits = text.trim()\n"
        '  let bare = if digits.starts_with(prefix: "-") or digits.starts_with(prefix: "+") { digits.drop(count: 1) } else { digits }\n'
        "  for one in bare.chars() {\n"
        '    if not "0123456789".contains(part: one) { fail "not a whole number: " + text }\n'
        "  }\n"
        "  let size = bare.to_number().value()\n"
        '  return if digits.starts_with(prefix: "-") { 0 - size } else { size }\n}'
    ),
    "decimal_text": (
        "// A decimal as text, with .0 when it is whole.\n"
        "fn decimal_text(x: Number) -> Text {\n"
        '  return if x == x.floor() { x.to_text() + ".0" } else { x.to_text() }\n}'
    ),
    "from_end": (
        "// A place in a list of this size: below zero counts from its end.\n"
        "fn from_end(at: Number, size: Number) -> Number {\n"
        "  return if at < 0 { size + at } else { at }\n}"
    ),
    "trim_of": (
        "// The text without these letters at its start, its end or both.\n"
        "fn trim_of(text: Text, letters: Text, start: Bool, end: Bool) -> Text {\n"
        "  let all = text.chars()\n"
        "  var from = 0\n"
        "  var upto = all.length()\n"
        "  while start and from < upto and letters.contains(part: all[from]) { from += 1 }\n"
        "  while end and from < upto and letters.contains(part: all[upto - 1]) { upto -= 1 }\n"
        "  return text.slice(start: from, end: upto)\n}"
    ),
    "split_first": (
        "// The parts of a text, cut at the first few separators only.\n"
        "fn split_first(text: Text, separator: Text, cuts: Number) -> Text[] {\n"
        "  let parts = text.split(separator: separator)\n"
        "  if cuts < 0 or parts.length() <= cuts + 1 { return parts }\n"
        "  return parts.take(count: cuts).append(item: parts.drop(count: cuts).join(separator: separator))\n}"
    ),
    "split_last": (
        "// The parts of a text, cut at the last few separators only.\n"
        "fn split_last(text: Text, separator: Text, cuts: Number) -> Text[] {\n"
        "  let parts = text.split(separator: separator)\n"
        "  if cuts < 0 or parts.length() <= cuts + 1 { return parts }\n"
        "  let rest = parts.length() - cuts\n"
        "  return [parts.take(count: rest).join(separator: separator)].concat(other: parts.drop(count: rest))\n}"
    ),
    "cut_in_three": (
        "// What is before the first separator, the separator, and what is after.\n"
        "fn cut_in_three(text: Text, separator: Text) -> Text[] {\n"
        "  let parts = text.split(separator: separator)\n"
        '  if parts.length() == 1 { return [text, "", ""] }\n'
        "  return [parts[0], separator, parts.drop(count: 1).join(separator: separator)]\n}"
    ),
    "toward_zero": (
        "fn toward_zero(x: Number) -> Number {\n"
        "  return if x < 0 { x.ceil() } else { x.floor() }\n}"
    ),
    "in_order": (
        "// Whether a comes before b, or is the same, in the order of their letters.\n"
        "fn in_order(a: Text, b: Text) -> Bool {\n"
        "  return [a, b].sort()[0] == a\n}"
    ),
    "all_within": (
        "fn all_within(text: Text, letters: Text) -> Bool {\n"
        "  for one in text.chars() {\n"
        "    if not letters.contains(part: one) { return false }\n"
        "  }\n"
        "  return text.length() > 0\n}"
    ),
    "code_of": (
        "// The number of a plain letter, digit or sign.\n"
        "fn code_of(letter: Text) -> Number {\n"
        '  if letter == "\\n" { return 10 }\n'
        "  return "
        + json.dumps("".join(map(chr, range(32, 127))))
        + ".index_of(part: letter).value() + 32\n}"
    ),
    "letter_of": (
        "fn letter_of(code: Number) -> Text {\n"
        '  if code == 10 { return "\\n" }\n'
        "  return "
        + json.dumps("".join(map(chr, range(32, 127))))
        + ".slice(start: code - 32, end: code - 31)\n}"
    ),
}

# How tightly a written expression holds together.
WHOLE, OR, AND, NOT, COMPARE, ADD, TIMES, MINUS, ATOM = 0, 2, 3, 4, 5, 6, 7, 8, 9


@dataclasses.dataclass(frozen=True)
class E:
    """An expression written in Kosika, and its type.

    Types are Kosika's, with Number split into Int and Float, because other
    languages treat them differently, and Rune for a Text of one letter.
    """

    text: str
    type: str
    hold: int = ATOM

    def at(self, hold: int) -> str:
        return self.text if self.hold >= hold else f"({self.text})"


def quoted(text: str) -> str:
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def number(value: int | float) -> E:
    kind = "Int" if isinstance(value, int) else "Float"
    if isinstance(value, float) and not math.isfinite(value):
        raise NotYet("infinity or not-a-number")
    text = str(int(value)) if value == int(value) and abs(value) < 1e15 else repr(value)
    return E(text, kind, MINUS if value < 0 else ATOM)


def kosika_type(kind: str) -> str:
    if "Unknown" in kind:
        raise NotYet("a value whose type could not be worked out")
    kind = kind.replace("<>", "[]")
    return re.sub(r"\b(Int|Float)\b", "Number", re.sub(r"\bRune\b", "Text", kind))


def is_number(kind: str) -> bool:
    return kind in ("Int", "Float")


def is_text(kind: str) -> bool:
    return kind in ("Text", "Rune")


def joined(a: str, b: str) -> str:
    """The type that holds both."""

    if a == b or b == "Unknown":
        return a
    if a == "Unknown":
        return b
    if "Null" in (a, b):
        other = b if a == "Null" else a
        return other if other.endswith("?") else other + "?"
    if a.endswith("?") or b.endswith("?"):
        return joined(a.removesuffix("?"), b.removesuffix("?")) + "?"
    if is_number(a) and is_number(b):
        return "Float"
    if is_text(a) and is_text(b):
        return "Text"
    for shape in ("[]", "{}", "<>"):
        if a.endswith(shape) and b.endswith(shape):
            return joined(a[:-2], b[:-2]) + shape
    raise NotYet(f"a value that is sometimes {a} and sometimes {b}")


@dataclasses.dataclass
class Record:
    name: str
    fields: dict[str, str]


@dataclasses.dataclass
class Read:
    """One function as Kosika, with all it needs."""

    function: str
    called: str
    source: str
    parameters: list[str]
    result: str
    records: dict[str, Record]
    mentioned: list[Any]
    nearly: bool
    #: Known from the code itself to hold only for plain English letters, such
    #: as when Go counts the bytes of a text and Kosika counts its letters.
    english: bool = False
    #: The original, for whoever runs it.
    original: str = ""
    imports: list[str] = dataclasses.field(default_factory=list)
    shape: str = "plain"


#: These know plain letters only.
ENGLISH = {"code_of", "letter_of", "all_within"}


class Writer:
    """What a reader writes one function with."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.depth = 1
        self.names: dict[str, str] = {}
        self.taken: set[str] = set(_KOSIKA_WORDS)
        self.scopes: list[dict[str, str]] = [{}]
        self.count = 0
        self.helpers: set[str] = set()
        self.nearly = False
        self.english = False
        self.mentioned: list[Any] = []

    # names

    def name(self, theirs: str) -> str:
        if theirs not in self.names:
            self.names[theirs] = self.fresh(theirs)
        return self.names[theirs]

    def fresh(self, like: str) -> str:
        plain = re.sub(r"\W", "_", like)
        if not plain.isascii():
            raise NotYet("a name with letters outside a to z")
        if plain[:1].isupper():
            plain = plain.lower()
        plain = plain if plain.strip("_") else "unused"
        wanted, turn = plain, 1
        while wanted in self.taken:
            turn += 1
            wanted = f"{plain}_{turn}"
        self.taken.add(wanted)
        return wanted

    def known(self, theirs: str) -> str | None:
        for scope in reversed(self.scopes):
            if theirs in scope:
                return scope[theirs]
        return None

    # lines

    def say(self, line: str) -> None:
        self.lines.append("  " * self.depth + line)

    @contextmanager
    def block(self, head: str) -> Iterator[None]:
        self.say(head + " {")
        start = len(self.lines)
        self.depth += 1
        self.scopes.append({})
        yield
        if len(self.lines) == start:
            self.say("let nothing = 0")
        self.scopes.pop()
        self.depth -= 1
        self.say("}")

    def help(self, name: str) -> str:
        self.helpers.add(name)
        return name

    # expressions that every language needs

    def method(self, on: E, name: str, kind: str, **given: E) -> E:
        parts = ", ".join(f"{key}: {value.at(OR)}" for key, value in given.items())
        return E(f"{on.at(ATOM)}.{name}({parts})", kind)

    def plain(self, value: E) -> E:
        """What is in a `T?`, for a place that needs a T."""

        if value.type == "Null":
            raise NotYet("nothing used as a value")
        if value.type.endswith("?"):
            return self.method(value, "value", value.type[:-1])
        return value

    def binary(self, sign: str, a: E, b: E, kind: str, hold: int) -> E:
        # The right side of - and / needs brackets at the same strength.
        return E(f"{a.at(hold)} {sign} {b.at(hold + 1)}", kind, hold)

    def add(self, a: E, b: E) -> E:
        a, b = self.plain(a), self.plain(b)
        if is_text(a.type) and is_text(b.type):
            return self.binary("+", a, b, "Text", ADD)
        if a.type.endswith("[]") and b.type.endswith("[]"):
            return self.method(a, "concat", joined(a.type, b.type), other=b)
        return self.arithmetic("+", a, b)

    def arithmetic(self, sign: str, a: E, b: E) -> E:
        a, b = self.plain(a), self.plain(b)
        if not (is_number(a.type) and is_number(b.type)):
            raise NotYet(f"{a.type} {sign} {b.type}")
        hold = ADD if sign in "+-" else TIMES
        return self.binary(sign, a, b, joined(a.type, b.type), hold)

    def same(self, a: E, b: E, equal: bool = True) -> E:
        kinds = [value.type.removesuffix("?") for value in (a, b)]
        if "Null" not in kinds and "Unknown" not in "".join(kinds):
            if any("<>" in kind for kind in kinds):
                raise NotYet("comparing sets")
            joined(*kinds)
        if "Bool" in kinds and kinds[0] != kinds[1] and "Null" not in kinds:
            raise NotYet("a Bool compared with something else")
        return E(f"{a.at(ADD)} {'==' if equal else '!='} {b.at(ADD)}", "Bool", COMPARE)

    def ordered(self, sign: str, a: E, b: E) -> E:
        a, b = self.plain(a), self.plain(b)
        if is_number(a.type) and is_number(b.type):
            return E(f"{a.at(ADD)} {sign} {b.at(ADD)}", "Bool", COMPARE)
        if is_text(a.type) and is_text(b.type):
            first, second = (a, b) if sign in ("<=", ">") else (b, a)
            call = E(
                f"{self.help('in_order')}({first.at(OR)}, {second.at(OR)})", "Bool"
            )
            return call if sign in ("<=", ">=") else self.negated(call)
        raise NotYet(f"{a.type} {sign} {b.type}")

    def negated(self, value: E) -> E:
        return E(f"not {value.at(ATOM)}", "Bool", NOT)

    def both(self, sign: str, parts: list[E]) -> E:
        hold = AND if sign == "and" else OR
        return E(f" {sign} ".join(part.at(hold + 1) for part in parts), "Bool", hold)

    def choose(self, test: E, yes: E, no: E) -> E:
        kind = joined(yes.type, no.type)
        return E(f"if {test.text} {{ {yes.text} }} else {{ {no.text} }}", kind, WHOLE)

    def nothing_yet(self, kind: str, records: dict[str, Record], deep: int = 0) -> str:
        """A value to begin with, for a name that is given its own later."""

        if kind.endswith("?"):
            return "null"
        if kind.endswith(("[]", "<>")):
            return "[]"
        if kind.endswith("{}"):
            return "{}"
        plain = {"Int": "0", "Float": "0", "Text": '""', "Rune": '""', "Bool": "false"}
        if kind in plain:
            return plain[kind]
        if kind in records and deep < 4:
            fields = records[kind].fields.items()
            parts = (
                f"{f}: {self.nothing_yet(t, records, deep + 1)}" for f, t in fields
            )
            return "{" + ", ".join(parts) + "}"
        raise NotYet("a value whose type could not be worked out")


# --------------------------------------------------------------- proving


@dataclasses.dataclass
class Reading:
    """What came of one function."""

    function: str
    read: Read | None = None
    proved: bool = False
    #: Set when it is the same only for text in plain English letters.
    plain_only: bool = False
    answered: int = 0
    failed: int = 0
    reason: str = ""
    examples: list[tuple[list, Any]] = dataclasses.field(default_factory=list)

    @property
    def source(self) -> str:
        assert self.read is not None
        return self.read.source


class Inputs:
    """Made-up values of a type, leaning on what the function mentions."""

    def __init__(self, read: Read, seed: int, plain: bool) -> None:
        import random

        self.dice = random.Random(seed)
        self.records = read.records
        said = read.mentioned
        words = [w for w in _WORDS if not plain or w.isascii()]
        words += ["abc", "Hello World", "level", "12", "a1b2", "one two  three"]
        self.words = words + [w for w in said if isinstance(w, str)] * 2
        near = [n + step for n in said if type(n) is int for step in (-1, 0, 1)]
        self.whole = [n for n in _NUMBERS if n == int(n)] + near * 2
        self.whole = [int(n) for n in self.whole if abs(n) < 1e6]
        self.parts = [float(n) for n in [*_NUMBERS, *said] if type(n) in (int, float)]
        self.parts = [n for n in self.parts if abs(n) < 1e6]

    def make(self, kind: str, deep: int = 0) -> Any:
        dice = self.dice
        if kind.endswith("?"):
            return None if dice.random() < 0.25 else self.make(kind[:-1], deep)
        if kind.endswith("[]"):
            if kind.endswith("[][]") and dice.random() < 0.7:
                # A list of lists is most often a table.
                tall, wide = dice.randrange(1, 4), dice.randrange(1, 4)
                if dice.random() < 0.6:
                    wide = tall
                inner = kind[:-4]
                return [[self.make(inner, 2) for _ in range(wide)] for _ in range(tall)]
            return [
                self.make(kind[:-2], deep + 1)
                for _ in range(dice.randrange(6 if deep < 2 else 2))
            ]
        if kind.endswith("{}"):
            return {
                dice.choice(self.words): self.make(kind[:-2], deep + 1)
                for _ in range(dice.randrange(5 if deep < 2 else 2))
            }
        if kind == "Int":
            return (
                dice.randrange(0, 13)
                if dice.random() < 0.6
                else dice.choice(self.whole)
            )
        if kind == "Float":
            if dice.random() < 0.3:
                return float(dice.randrange(0, 9))
            if dice.random() < 0.3:
                return round(dice.uniform(-20, 20), 2)
            return dice.choice(self.parts)
        if kind == "Bool":
            return dice.random() < 0.5
        if kind == "Rune":
            return dice.choice([w for w in self.words if w])[0]
        if kind == "Text":
            word = dice.choice(self.words)
            return word + dice.choice(self.words) if dice.random() < 0.25 else word
        if kind in self.records:
            fields = self.records[kind].fields.items()
            return {name: self.make(part, deep + 1) for name, part in fields}
        raise NotYet(f"made-up values of type {kind}")


def agrees(theirs: Any, ours: Any, nearly: bool) -> bool:
    if isinstance(theirs, dict) and isinstance(ours, dict):
        return theirs.keys() == ours.keys() and all(
            agrees(theirs[key], ours[key], nearly) for key in theirs
        )
    if isinstance(theirs, list) and isinstance(ours, list):
        return len(theirs) == len(ours) and all(
            agrees(a, b, nearly) for a, b in zip(theirs, ours)
        )
    if isinstance(theirs, bool) or isinstance(ours, bool):
        return theirs is ours
    if isinstance(theirs, (int, float)) and isinstance(ours, (int, float)):
        if theirs == ours:
            return True
        return nearly and math.isclose(theirs, ours, rel_tol=NEARLY, abs_tol=NEARLY)
    return theirs == ours


#: Runs the original on every case: {"value"}, {"fails"} or {"skip"} for each.
Original = Callable[[Read, list], list[dict[str, Any]]]


def prove(read: Read, original: Original, seed: int = 1) -> Reading:
    """Run the original and the reading side by side. When they differ, look
    whether they are the same for plain English letters at least."""

    with tempfile.TemporaryDirectory(prefix="kosika-reading-") as folder:
        path = Path(folder) / "read.kos"
        path.write_text(read.source, encoding="utf-8")
        try:
            program, _ = open_program(path)
        except (ValueError, TypeError) as problem:
            said = str(problem).replace(str(path) + ": ", "")
            return Reading(read.function, reason=f"Kosika does not accept it: {said}")
    if read.english:
        made = _tried(read, program, original, seed, plain=True)
        made.plain_only = made.proved
        return made
    made = _tried(read, program, original, seed, plain=False)
    if made.proved or not made.reason.startswith("not the same"):
        return made
    if any("Text" in kind or "Rune" in kind for kind in read.parameters):
        again = _tried(read, program, original, seed, plain=True)
        if again.proved:
            again.plain_only = True
            again.reason = made.reason
            return again
    return made


def _tried(
    read: Read, program: Any, original: Original, seed: int, plain: bool
) -> Reading:
    made = Reading(read.function, read)
    inputs = Inputs(read, seed, plain)
    many = CASES if read.parameters else 1
    cases = [[inputs.make(kind) for kind in read.parameters] for _ in range(many)]
    theirs = original(read, cases)
    names = [f.name for f in _function(program, read.called).parameters]
    until, distinct = time.monotonic() + SECONDS, set()
    for given, right in zip(cases, theirs):
        if "skip" in right or time.monotonic() > until:
            continue
        run = functools.partial(
            _call, program, read.called, dict(zip(names, given)), 50_000, SECONDS / 4
        )
        try:
            ours = _attempt(run)
        except ExecutionError:
            continue
        except RecursionError:
            continue
        shown = f"{read.function}({', '.join(json.dumps(g, ensure_ascii=False) for g in given)})"
        shown = shown[:300]
        if "fails" in right and "fails" in ours:
            made.failed += 1
            continue
        if "fails" in right:
            value = json.dumps(ours["value"], ensure_ascii=False)[:150]
            made.reason = f"not the same: {shown} fails in the original ({right['fails'][:100]}), but Kosika gives {value}"
            return made
        value = json.dumps(right["value"], ensure_ascii=False)
        if "fails" in ours:
            made.reason = f"not the same: {shown} gives {value[:150]}, but Kosika fails: {ours['fails'][:150]}"
            return made
        if not agrees(right["value"], ours["value"], read.nearly):
            got = json.dumps(ours["value"], ensure_ascii=False)[:150]
            made.reason = (
                f"not the same: {shown} gives {value[:150]}, but Kosika gives {got}"
            )
            return made
        made.answered += 1
        if value not in distinct:
            distinct.add(value)
            made.examples.append((given, right["value"]))
    if made.answered < (ENOUGH if read.parameters else 1):
        made.reason = (
            f"only {made.answered} made-up inputs got an answer, too few to judge"
        )
        return made
    made.proved = True
    return made


def _function(program: Any, name: str) -> Any:
    return next(f for f in program.functions if f.name == name)


def with_examples(made: Reading, most: int = 3) -> str:
    """The reading with a test made of answers the original gave."""

    assert made.read is not None
    kinds = [*made.read.parameters, made.read.result]
    if made.read.nearly or any(k.strip("[]{}?<>") in made.read.records for k in kinds):
        return made.source
    lines = []
    for given, value in sorted(made.examples, key=lambda e: len(json.dumps(e)))[
        -most * 3 :
    ]:
        parts = [json.dumps(item, ensure_ascii=False) for item in given]
        line = f"  expect {made.read.called}({', '.join(parts)}) == {json.dumps(value, ensure_ascii=False)}"
        # An empty list has no type of its own in a test.
        if (
            len(line) < 100
            and "[]" not in line
            and "{}" not in line
            and "null" not in line
        ):
            lines.append(line)
    if not lines:
        return made.source
    name = f"{made.function} answers as the original does"
    return (
        made.source + f"\ntest {quoted(name)} {{\n" + "\n".join(lines[:most]) + "\n}\n"
    )


def read_file(
    path: Path, names: list[str] | None = None, seed: int = 1
) -> tuple[str, list[Reading]]:
    """One Kosika program made of what was proved in a .py or .go file."""

    if path.suffix == ".py":
        from .reading_python import read_source

        made = read_source(path.read_text(encoding="utf-8"), names, seed)
    elif path.suffix == ".go":
        from .reading_go import read_files

        made = read_files([path], names, seed)
    else:
        raise ValueError("only .py and .go files can be read into Kosika")
    parts: dict[str, str] = {}
    for one in made:
        if not one.proved:
            continue
        # A function and its helpers may be needed by several of them.
        own = {}
        for part in re.split(
            r"\n\n(?=//|fn |record |test )", with_examples(one).strip()
        ):
            head = re.search(r"^(fn \w+|record \w+|test .*)", part, re.M)
            own[head[1] if head else part] = part
        if any(parts.get(name, part) != part for name, part in own.items()):
            one.proved = False
            one.reason = "it needs another version of something already written"
            continue
        parts.update(own)
    code = "\n\n".join(parts.values()) + "\n" if parts else ""
    if code:
        with tempfile.TemporaryDirectory(prefix="kosika-reading-") as folder:
            whole = Path(folder) / "read.kos"
            whole.write_text(code, encoding="utf-8")
            open_program(whole)
    return code, made
