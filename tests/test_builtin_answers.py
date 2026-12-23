"""Every built-in method and operator, on inputs chosen to be awkward.

`conformance/builtin_answers.jsonl` holds one call a line: the method, what
it was given, and the answer or the failure. This test holds the Python
engine to that file and `native/builtin_answers_test.go` holds the Go engine
to the same one, so the two cannot drift apart unseen.

After adding a method, or meaning to change an answer, write the file again
with `python -m tests.test_builtin_answers --write` and read the difference.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

from kosika.builtin_methods import METHODS, Method, call, format_number

ANSWERS = Path(__file__).resolve().parents[1] / "conformance" / "builtin_answers.jsonl"
CALLS_EACH = 12
NUMBERS: list[Any] = [
    0, 1, 2, 3, 7, 10, 100, -1, -3, 0.0, -0.0, 1.0, 2.0, 3.0, -2.0, 0.5, 1.5,
    2.5, -0.5, -2.5, 0.1, 0.1 + 0.2, 1 / 3, 0.49999999999999994, 1e-9, 1.5e-7,
    0.00012, 123456789.125, 1e15, 1e16, 1e17, 2**53, 2**53 + 1, 10**20, 1e22,
    45, 90, 180, -90, 270, 360, 22.0, 27.38461049048739, 93.71135486758044,
]  # fmt: skip
TEXTS = [
    "", "a", "A", "Z", "é", "🙂", "ß", "İ", "ΑΣ", "ﬁ", "kosika", "Kosika runs",
    "a,b,,c", "  two  spaces ", "one\ntwo\n", "a\r\nb", "x\ty", "Ünïcode çase",
    "007", "-3.5", "1e3", " 12 ", "+5", "1.", "\u00a0x\u00a0", "\x1c", "\x85z",
    "#fff", "#A1b2C3", "2026-12-23", "2024-02-29", "2026-02-30", "0001-01-01",
    "9999-12-31", "don't stop", "x-y z", ",", " ", "ab",
]  # fmt: skip
OPERATORS = ("+", "-", "*", "/", "%", "<", "==")
#: These build something as large as the number they are given.
SIZED = {
    "to", "until", "repeat", "pad_left", "pad_right", "identity", "zeros",
    "noise", "one_hot", "adjacency", "directed_adjacency",
}  # fmt: skip


class Inputs:
    def __init__(self, seed: int) -> None:
        self.pick = random.Random(seed)

    def number(self) -> Any:
        chance = self.pick.random()
        if chance < 0.4:
            return self.pick.randrange(8)
        if chance < 0.8:
            return self.pick.choice(NUMBERS)
        return round(self.pick.uniform(-50, 50), self.pick.randrange(6))

    def matrix(self) -> list[list[Any]]:
        rows = columns = self.pick.randrange(1, 4)
        if self.pick.random() < 0.3:
            columns = self.pick.randrange(1, 4)
        chance = self.pick.random()

        def cell() -> Any:
            if chance < 0.4:
                return self.pick.randrange(2)
            return self.pick.randrange(-3, 6) if chance < 0.7 else self.number()

        return [[cell() for _ in range(columns)] for _ in range(rows)]

    def value(self, kind: str) -> Any:
        if kind == "Number":
            return self.number()
        if kind == "Text":
            return self.pick.choice(TEXTS)
        if kind == "Bool":
            return self.pick.random() < 0.5
        if kind == "Record":
            return {"n": self.number(), "t": self.value("Text")}
        if kind == "Number[][]":
            return self.matrix()
        if kind.endswith("?"):
            return None if self.pick.random() < 0.3 else self.value(kind[:-1])
        if kind.endswith("{}"):
            size = self.pick.randrange(4)
            return {self.value("Text"): self.value(kind[:-2]) for _ in range(size)}
        if kind.endswith("[]"):
            return [self.value(kind[:-2]) for _ in range(self.pick.randrange(5))]
        raise ValueError(f"no input for a parameter of type {kind}")

    def given(self, method: Method) -> list[Any]:
        """A receiver, then the arguments, of the types the method takes."""

        element = self.pick.choice(["Number", "Text", "Bool"])
        if any("$field" in kind for _, kind in method.parameters):
            element = "Record"
        shapes = {"$array": "[]", "$map": "{}", "$optional": "?"}
        kind = method.receiver
        if kind in shapes:
            kind = element + shapes[kind]
        receiver = self.value(kind)
        given = [receiver]
        for _, wanted in method.parameters:
            if "$field" in wanted:
                given.append("n" if "Number" in wanted else "t")
                continue
            wanted = wanted.replace("$element", element).replace("$receiver", kind)
            alike = self.pick.random() < 0.6
            if alike and wanted == "Number" and isinstance(receiver, (str, list)):
                # A position in the text or list; sometimes written as 2.0.
                place = self.pick.randrange(len(receiver) + 2)
                given.append(float(place) if self.pick.random() < 0.3 else place)
            elif alike and wanted == "Text" and isinstance(receiver, str) and receiver:
                start = self.pick.randrange(len(receiver))
                given.append(receiver[start : start + 2])
            elif alike and wanted == "Number[]" and isinstance(receiver, list):
                given.append([self.number() for _ in receiver])
            elif alike and wanted == "Number[][]" and isinstance(receiver, list):
                given.append([[self.number() for _ in row] for row in receiver])
            else:
                given.append(self.value(wanted))
        return given


def too_large(method: Method, given: list[Any]) -> bool:
    sizes = [abs(v) for v in given if isinstance(v, (int, float))]
    if method.name in SIZED:
        return any(size > 40 for size in sizes)
    return method.name == "power" and abs(given[1]) > 12


def operated(sign: str, a: Any, b: Any) -> Any:
    if sign == "+":
        return a + b
    if sign == "-":
        return a - b
    if sign == "*":
        return a * b
    if sign == "/":
        return a / b
    if sign == "%":
        return a % b
    return a < b if sign == "<" else a == b


def answer(line: dict[str, Any]) -> dict[str, Any]:
    given = line["given"]
    if "operator" in line:
        return {"value": operated(line["operator"], *given)}
    if "text_of" in line:
        return {"value": format_number(line["text_of"])}
    method = next(
        m
        for m in METHODS
        if m.name == line["method"] and m.receiver == line["receiver"]
    )
    names = [name for name, _ in method.parameters]
    try:
        return {"value": call(method, given[0], dict(zip(names, given[1:])))}
    except RuntimeError as failure:
        return {"fails": str(failure)}


def questions() -> list[dict[str, Any]]:
    asked: list[dict[str, Any]] = []
    for method in METHODS:
        # Seeded by name, so that a new method moves no other method's lines.
        inputs = Inputs(sum(map(ord, method.receiver + method.name)))
        for _ in range(CALLS_EACH):
            given = inputs.given(method)
            if not too_large(method, given):
                asked.append(
                    {"method": method.name, "receiver": method.receiver, "given": given}
                )
    inputs = Inputs(1)
    for sign in OPERATORS:
        for _ in range(CALLS_EACH * 3):
            pair = [inputs.number(), inputs.number()]
            if pair[1] == 0 and sign in "/%":
                continue
            asked.append({"operator": sign, "given": pair})
    asked.extend({"text_of": number, "given": []} for number in NUMBERS)
    return asked


def test_the_python_engine_gives_the_written_answers() -> None:
    wrong = []
    for text in ANSWERS.read_text(encoding="utf-8").splitlines():
        line = json.loads(text)
        expected = {key: line[key] for key in ("value", "fails") if key in line}
        # Compared as text: 3 and 3.0, and 0.0 and -0.0, are different answers.
        if json.dumps(answer(line)) != json.dumps(expected):
            wrong.append(f"{text}\n  gave {json.dumps(answer(line))}")
    assert not wrong, "\n".join(wrong[:10])


def test_every_built_in_method_is_asked() -> None:
    asked = set()
    for text in ANSWERS.read_text(encoding="utf-8").splitlines():
        line = json.loads(text)
        asked.add((line.get("receiver"), line.get("method")))
    missing = [m.name for m in METHODS if (m.receiver, m.name) not in asked]
    assert not missing, f"write the answers again: {missing} are not in them"


if __name__ == "__main__" and "--write" in sys.argv:
    lines = [json.dumps({**line, **answer(line)}) for line in questions()]
    ANSWERS.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(lines)} answers to {ANSWERS.name}")
