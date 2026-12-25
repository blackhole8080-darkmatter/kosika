"""Random programs, built by the compiler and run beside the engines.

    python compiler/random_programs.py COUNT SEED

Each program is made of the parts the compiler can build. The program that
stands alone has to write what the engines write, or fail with the same
words. A number past its 64 bits is the one thing it may refuse alone.
KOSIKA_NATIVE names the Go engine; the Python engine is always asked too.
"""

import collections
import os
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make import HERE, Refused, build  # noqa: E402

TOO_LARGE = "too large"


class Writer:
    """Writes one program that both engines accept."""

    def __init__(self, seed: int) -> None:
        self.r = random.Random(seed)
        self.count = 0
        self.functions: list[tuple[str, list[str], str]] = []

    def new(self, start: str) -> str:
        self.count += 1
        return f"{start}{self.count}"

    def number(self, names: dict[str, str], deep: int) -> str:
        r = self.r
        known = [n for n, kind in names.items() if kind in ("Number", "var")]
        if deep <= 0 or r.random() < 0.2:
            if known and r.random() < 0.7:
                return r.choice(known)
            return str(r.choice([0, 1, 2, 3, 7, 10, 60, 1000, 4294967296, r.randrange(10**6), r.randrange(2**63)]))
        a, b = self.number(names, deep - 1), self.number(names, deep - 1)
        kind = r.randrange(11)
        if kind in (5, 6) and r.random() < 0.9:
            b = str(r.choice([1, 2, 3, 7, -3, -1, 1000]))  # seldom a division by zero
        if kind < 5:
            return f"({a} {r.choice(['+', '-', '*', '-', '+'])} {b})"
        if kind == 5:
            return f"({a} % {b})"
        if kind == 6:
            return f"({a} / {b}).floor()"
        if kind == 7:
            return f"({a}).{r.choice(['min', 'max'])}({b})"
        if kind == 8:
            return f"({a}).abs()" if r.random() < 0.6 else f"(-{a})"
        if self.functions:
            name, inputs, gives = r.choice(self.functions)
            if gives == "Number":
                given = [
                    self.number(names, deep - 2) if one == "Number" else self.truth(names, deep - 2)
                    for one in inputs
                ]
                if r.random() < 0.3:
                    named = [f"i{at}: {text}" for at, text in enumerate(given)]
                    r.shuffle(named)
                    given = named
                return f"{name}({', '.join(given)})"
        return a

    def truth(self, names: dict[str, str], deep: int) -> str:
        r = self.r
        known = [n for n, kind in names.items() if kind == "Bool"]
        if deep <= 0:
            return r.choice([*known, "true", "false"])
        kind = r.randrange(6)
        if kind < 3:
            sign = r.choice(["<", "<=", ">", ">=", "==", "!="])
            return f"({self.number(names, deep - 1)} {sign} {self.number(names, deep - 1)})"
        if kind == 3:
            return f"(not {self.truth(names, deep - 1)})"
        sign = r.choice(["and", "or"])
        return f"({self.truth(names, deep - 1)} {sign} {self.truth(names, deep - 1)})"

    def lines(self, names: dict[str, str], deep: int, loop: bool, back: str, pad: str) -> list[str]:
        r, out, names = self.r, [], dict(names)
        for _ in range(r.randint(1, 4)):
            changing = [n for n, kind in names.items() if kind == "var"]
            kind = r.randrange(11)
            if kind < 2 or not changing:
                name = self.new("v")
                out.append(f"{pad}var {name} = {self.number(names, 2)}")
                names[name] = "var"
            elif kind == 2:
                name = self.new("b")
                out.append(f"{pad}let {name}: Bool = {self.truth(names, 2)}")
                names[name] = "Bool"
            elif kind == 3:
                name, test = self.new("n"), self.truth(names, 2)
                a, b = self.number(names, 2), self.number(names, 2)
                out.append(f"{pad}let {name} = if {test} {{ {a} }} else {{ {b} }}")
                names[name] = "Number"
            elif kind < 6 or deep <= 0:
                name = r.choice(changing)
                sign = r.choice(["=", "+=", "-=", "*=", "+="])
                out.append(f"{pad}{name} {sign} {self.number(names, 2)}")
            elif kind < 8:
                out.append(f"{pad}if {self.truth(names, 2)} {{")
                out += self.lines(names, deep - 1, loop, back, pad + "  ")
                if loop and r.random() < 0.4:
                    out.append(f"{pad}  {r.choice(['break', 'continue'])}")
                elif r.random() < 0.2:
                    out.append(f"{pad}  return {back.format(self.number(names, 1))}")
                elif r.random() < 0.05:
                    out.append(f'{pad}  fail "stopped here"')
                if r.random() < 0.5:
                    out.append(f"{pad}}} else {{")
                    out += self.lines(names, deep - 1, loop, back, pad + "  ")
                out.append(f"{pad}}}")
            elif kind == 8:
                name, way = self.new("k"), r.choice(["to", "until"])
                out.append(f"{pad}for {name} in {r.randint(-3, 3)} {way} {r.randint(-2, 9)} {{")
                out += self.lines({**names, name: "Number"}, deep - 1, True, back, pad + "  ")
                out.append(f"{pad}}}")
            elif kind == 9:
                out.append(f"{pad}repeat {r.randint(1, 6)} times {{")
                out += self.lines(names, deep - 1, True, back, pad + "  ")
                out.append(f"{pad}}}")
            else:
                name = self.new("w")
                out.append(f"{pad}var {name} = {r.randint(0, 8)}")
                out.append(f"{pad}while {name} > 0 {{")
                out.append(f"{pad}  {name} -= {r.randint(1, 3)}")
                out += self.lines(names, deep - 1, True, back, pad + "  ")
                out.append(f"{pad}}}")
        return out

    def program(self) -> str:
        out = ["record Answer { a: Number b: Number c: Bool }"]
        for _ in range(self.r.randint(1, 4)):
            name, inputs = self.new("f"), self.r.choices(["Number", "Number", "Bool"], k=self.r.randint(0, 3))
            names = {f"i{at}": kind for at, kind in enumerate(inputs)}
            heads = ", ".join(f"i{at}: {kind}" for at, kind in enumerate(inputs))
            out.append(f"fn {name}({heads}) -> Number {{")
            out += self.lines(names, 2, False, "{}", "  ")
            out += [f"  return {self.number(names, 3)}", "}"]
            self.functions.append((name, inputs, "Number"))
        limit, step = self.r.randint(3, 128), self.r.randint(1, 3)
        name = self.new("f")
        out.append(f"fn {name}(i0: Number) -> Number recurse {limit} {{")
        out.append(f"  if i0 <= 0 {{ return {self.number({'i0': 'Number'}, 1)} }}")
        out += [f"  return {name}(i0 - {step}) + {self.number({'i0': 'Number'}, 1)}", "}"]
        self.functions.append((name, ["Number"], "Number"))
        out.append("fn main() -> Answer {")
        out += self.lines({}, 2, False, "{{a: {}, b: 0, c: true}}", "  ")
        a, b = self.number({}, 3), f"{name}({self.r.randint(0, min(limit, 124) * step + 2)})"
        out += [f"  return {{a: {a}, b: {b}, c: {self.truth({}, 2)}}}", "}"]
        return "\n".join(out) + "\n"


TYPES = ["Number", "Bool", "Text", "Number[]", "Text[]", "Pet", "Pet[]", "Number?", "Text?", "Pet?"]
PET = {"age": "Number", "name": "Text", "toys": "Text[]", "best": "Number?"}


class WordWriter:
    """Writes one program about texts, lists, records and optionals."""

    def __init__(self, seed: int) -> None:
        self.r = random.Random(seed)
        self.count = 0
        self.functions: list[tuple[str, list[str], str]] = []

    def new(self, start: str) -> str:
        self.count += 1
        return f"{start}{self.count}"

    def value(self, kind: str, names: dict[str, str], deep: int) -> str:
        """An expression of a type. Names map to types, a var's with a `!`."""
        r = self.r
        known = [n for n, of in names.items() if of.rstrip("!") == kind]
        if known and r.random() < (0.35 if deep > 0 else 0.8):
            return r.choice(known)
        if kind.endswith("?"):
            if r.random() < 0.25 and deep < 2:
                return "null"
            return self.value(kind[:-1], names, deep)
        if deep > 0 and r.random() < 0.12:
            test = self.value("Bool", names, deep - 1)
            return f"(if {test} {{ {self.value(kind, names, deep - 1)} }} else {{ {self.value(kind, names, deep - 1)} }})"
        if deep > 0 and r.random() < 0.06:
            cases = [f'case "{word}" {{ {self.value(kind, names, 0)} }}' for word in r.sample(["", "a", "ab", "cat"], 2)]
            last = f"case _ {{ {self.value(kind, names, deep - 1)} }}"
            return f"(match {self.value('Text', names, deep - 1)} {{ {' '.join(cases)} {last} }})"
        calls = [one for one in self.functions if one[2] == kind]
        if deep > 1 and calls and r.random() < 0.3:
            name, inputs, _ = r.choice(calls)
            return f"{name}({', '.join(self.value(one, names, deep - 2) for one in inputs)})"
        made = {
            "Number": self.number, "Bool": self.truth, "Text": self.text, "Pet": self.pet,
            "Number[]": self.items, "Text[]": self.items, "Pet[]": self.items,
        }[kind]
        return made(kind, names, deep)

    def present(self, kind: str, names: dict[str, str], deep: int) -> str:
        """An optional that is not a plain value, so it can be asked."""
        known = [n for n, of in names.items() if of.rstrip("!") == kind + "?"]
        if known and self.r.random() < 0.6:
            return self.r.choice(known)
        if kind == "Number" and self.r.random() < 0.5:
            wanted = self.r.choice(["a", "ab", "t", "z"])
            return f'{self.value("Text", names, deep - 1)}.index_of("{wanted}")'
        return f"{self.value(kind + '[]', names, deep - 1)}.{self.r.choice(['first', 'last'])}()"

    def number(self, kind: str, names: dict[str, str], deep: int) -> str:
        r = self.r
        if deep <= 0:
            return str(r.choice([0, 1, 2, 3, 5, 10, 255]))
        a = lambda kind: self.value(kind, names, deep - 1)  # noqa: E731
        return r.choice([
            lambda: f"({a('Number')} {r.choice('+-*')} {a('Number')})",
            lambda: f"({a('Number')} % {r.choice([2, 3, 7, -3])})",
            lambda: f"({a('Number')} / {r.choice([2, 3, 7, -3])}).floor()",
            lambda: f"{a('Text')}.length()",
            lambda: f"{a(r.choice(['Text[]', 'Number[]', 'Pet[]']))}.length()",
            lambda: f"{a('Number[]')}.sum()",
            lambda: f"{a('Number[]')}.{r.choice(['min', 'max'])}().or({a('Number')})",
            lambda: f"{a('Number[]')}[{r.choice([0, 0, 0, -1, 1])}]",
            lambda: f"{a('Pet')}.age",
            lambda: f"{self.present('Number', names, deep)}.or({a('Number')})",
            lambda: f"{self.present('Number', names, deep)}.value()",
            lambda: f"{a('Text')}.to_number().or({a('Number')})",
        ])()

    def truth(self, kind: str, names: dict[str, str], deep: int) -> str:
        r = self.r
        if deep <= 0:
            return r.choice(["true", "false"])
        a = lambda kind: self.value(kind, names, deep - 1)  # noqa: E731
        same = r.choice(["Number", "Text", "Text[]", "Pet", "Bool", "Pet[]"])
        return r.choice([
            lambda: f"({a('Number')} {r.choice(['<', '<=', '>', '>='])} {a('Number')})",
            lambda: f"({self.known(same, names, deep)} {r.choice(['==', '!='])} {a(same)})",
            lambda: f"{a('Text')}.{r.choice(['contains', 'starts_with', 'ends_with'])}({a('Text')})",
            lambda: f"{a('Text[]')}.contains({a('Text')})",
            lambda: f"{a('Text')}.is_empty()",
            lambda: f"{self.present(r.choice(['Number', 'Text', 'Pet']), names, deep)}.exists()",
            lambda: f"(not {a('Bool')})",
            lambda: f"({a('Bool')} {r.choice(['and', 'or'])} {a('Bool')})",
        ])()

    def known(self, kind: str, names: dict[str, str], deep: int) -> str:
        """A value whose type shows without anything around it."""
        found = [n for n, of in names.items() if of.rstrip("!") == kind]
        if kind in ("Number", "Bool", "Text"):
            return self.value(kind, names, deep - 1)
        return self.r.choice(found) if found else {"Pet": "pet(1)", "Pet[]": "[pet(2)]", "Text[]": '["a"]'}[kind]

    def text(self, kind: str, names: dict[str, str], deep: int) -> str:
        r = self.r
        if deep <= 0:
            return r.choice(['"a"', '""', '"cat"', '"ab ab"', '"it\'s"', '" 12 "', '"-7"', '"b,\\n\\"c"', '"\u00e9t\u00e9"', '"\\\\\\x01"'])
        a = lambda kind: self.value(kind, names, deep - 1)  # noqa: E731
        return r.choice([
            lambda: f"({a('Text')} + {a('Text')})",
            lambda: f"({a('Text')} + {a('Number')})",
            lambda: 'f"<{' + r.choice([n for n, of in names.items() if of.rstrip('!') in ('Text', 'Number')] or ['1']) + '}> {{}}"',
            lambda: f"{a('Text')}.{r.choice(['trim', 'trim_start', 'trim_end', 'reverse'])}()",
            lambda: f'"Mixed Case".{r.choice(["upper", "lower"])}()',
            lambda: f"{a('Text')}.{r.choice(['take', 'drop'])}({r.randint(0, 4)})",
            lambda: f"{a('Text')}.slice(0, {r.choice([0, 0, 1, 2])})",
            lambda: f"{a('Text')}.repeat({r.randint(0, 3)})",
            lambda: f'{a("Text")}.replace("{r.choice(["a", "ab", " "])}", {a("Text")})',
            lambda: f"{a('Text[]')}.join({r.choice([a('Text'), chr(34) + ', ' + chr(34)])})",
            lambda: f"({a('Number')}).to_text()",
            lambda: f"{a('Pet')}.name",
            lambda: f"{self.present('Text', names, deep)}.or({a('Text')})",
        ])()

    def pet(self, kind: str, names: dict[str, str], deep: int) -> str:
        r = self.r
        if deep <= 0:
            return f"pet({r.randint(0, 3)})"
        if r.random() < 0.4:
            some = r.sample(sorted(PET), r.randint(1, 2))
            return f"{{..{self.known('Pet', names, deep)}, {', '.join(f'{one}: {self.value(PET[one], names, deep - 1)}' for one in some)}}}"
        order = r.sample(sorted(PET), len(PET))
        return f"{{{', '.join(f'{one}: {self.value(PET[one], names, deep - 1)}' for one in order)}}}"

    def items(self, kind: str, names: dict[str, str], deep: int) -> str:
        r, item = self.r, kind[:-2]
        if deep <= 0:
            return f"some_{item.lower()}s({r.randint(0, 3)})"
        a = lambda kind: self.value(kind, names, deep - 1)  # noqa: E731
        name = self.new("x")
        ways = [
            lambda: f"[{', '.join(a(item) for _ in range(r.randint(1, 3)))}]",
            lambda: f"{self.known_list(kind, names)}.append({a(item)})",
            lambda: f"{self.known_list(kind, names)}.concat({a(kind)})",
            lambda: f"{self.known_list(kind, names)}.{r.choice(['reverse()', 'take(1)', 'drop(1)', 'slice(0, 0)'])}",
            lambda: f"{self.known_list(kind, names)}.set(0, {a(item)})",
            lambda: f"(for {name} in {self.known_list(kind, names)} where {self.value('Bool', {**names, name: item}, deep - 1)} {{ {name} }})",
        ]
        if item != "Pet":
            ways += [lambda: f"{self.known_list(kind, names)}.{r.choice(['sort', 'unique'])}()"]
            ways += [lambda: f"(for {name} in {r.randint(0, 2)} {r.choice(['to', 'until'])} {r.randint(0, 5)} {{ {self.value(item, {**names, name: 'Number'}, deep - 1)} }})"]
        if item == "Text":
            ways += [lambda: f"{a('Text')}.chars()", lambda: f"{a('Text')}.split(\"{r.choice(['a', ' ', ', '])}\")", lambda: f"{a('Pet')}.toys"]
        return r.choice(ways)()

    def known_list(self, kind: str, names: dict[str, str]) -> str:
        found = [n for n, of in names.items() if of.rstrip("!") == kind]
        return self.r.choice(found) if found else f"some_{kind[:-2].lower()}s({self.r.randint(0, 3)})"

    def lines(self, names: dict[str, str], deep: int, loop: bool, back: str, pad: str) -> list[str]:
        r, out, names = self.r, [], dict(names)
        for _ in range(r.randint(1, 4)):
            changing = [n for n, of in names.items() if of.endswith("!")]
            way = r.randrange(9)
            if way < 3 or not changing:
                kind, word, name = r.choice(TYPES), r.choice(["let", "var"]), self.new("v")
                out.append(f"{pad}{word} {name}: {kind} = {self.value(kind, names, 2)}")
                names[name] = kind + ("!" if word == "var" else "")
            elif way < 5 or deep <= 0:
                name = r.choice(changing)
                kind = names[name][:-1]
                if kind in ("Text", "Number") and r.random() < 0.4:
                    out.append(f"{pad}{name} += {self.value(kind, names, 1)}")
                else:
                    out.append(f"{pad}{name} = {self.value(kind, names, 2)}")
            elif way == 5:
                there = [n for n, of in names.items() if of.endswith("?")]
                inside = names
                test = self.value("Bool", names, 2)
                if there and r.random() < 0.7:
                    name = r.choice(there)
                    test = f"{name}.exists()"
                    if r.random() < 0.3:
                        test = f"{test} and {self.value('Bool', {**names, name: names[name][:-1]}, 1)}"
                    inside = {**names, name: names[name][:-1]}
                out += [f"{pad}if {test} {{", *self.lines(inside, deep - 1, loop, back, pad + "  ")]
                if r.random() < 0.15:
                    out.append(f"{pad}  return {self.value(back, inside, 1)}")
                elif loop and r.random() < 0.3:
                    out.append(f"{pad}  {r.choice(['break', 'continue'])}")
                elif r.random() < 0.05:
                    out.append(f"{pad}  fail {self.value('Text', inside, 1)}")
                if r.random() < 0.5:
                    out += [f"{pad}}} else {{", *self.lines(names, deep - 1, loop, back, pad + "  ")]
                out.append(f"{pad}}}")
            elif way == 6:
                there = [n for n, of in names.items() if of.endswith("?")]
                if there:
                    name = r.choice(there)
                    out.append(f"{pad}if not {name}.exists() {{ return {self.value(back, names, 1)} }}")
                    names[name] = names[name][:-1]
            else:
                kind, name = r.choice(["Text", "Number", "Pet"]), self.new("x")
                only = f" where {self.value('Bool', {**names, name: kind}, 1)}" if r.random() < 0.3 else ""
                out.append(f"{pad}for {name} in {self.known_list(kind + '[]', names)}{only} {{")
                out += self.lines({**names, name: kind}, deep - 1, True, back, pad + "  ")
                out.append(f"{pad}}}")
        return out

    def program(self) -> str:
        out = [
            f"record Pet {{ {' '.join(f'{name}: {kind}' for name, kind in PET.items())} }}",
            "record Answer { a: Number b: Text c: Pet d: Pet[] e: Text? f: Number[] g: Bool }",
            'fn pet(n: Number) -> Pet { return {name: f"pet {n}", best: if n > 1 { n } else { null }, age: n, toys: some_texts(n)} }',
            "fn some_numbers(n: Number) -> Number[] { return for i in 0 until n { 7 - i * 3 } }",
            'fn some_texts(n: Number) -> Text[] { return for i in 0 until n { "ball,a".slice(i, 6) } }',
            "fn some_pets(n: Number) -> Pet[] { return for i in 0 until n { pet(i) } }",
        ]
        for _ in range(self.r.randint(1, 3)):
            name, back = self.new("f"), self.r.choice(TYPES)
            inputs = self.r.choices(TYPES, k=self.r.randint(0, 3))
            names = {f"i{at}": kind for at, kind in enumerate(inputs)}
            out.append(f"fn {name}({', '.join(f'{n}: {kind}' for n, kind in names.items())}) -> {back} {{")
            out += [*self.lines(names, 2, False, back, "  "), f"  return {self.value(back, names, 2)}", "}"]
            self.functions.append((name, inputs, back))
        out.append("fn main() -> Answer {")
        fields = {"a": "Number", "b": "Text", "c": "Pet", "d": "Pet[]", "e": "Text?", "f": "Number[]", "g": "Bool"}
        out += [f"  return {{{', '.join(f'{name}: {self.value(kind, {}, 3)}' for name, kind in fields.items())}}}", "}"]
        return "\n".join(out) + "\n"


def said(ran: subprocess.CompletedProcess[str]) -> str:
    text = (ran.stdout + ran.stderr).split("Trace:")[0].strip()
    return text.removeprefix("Workflow failed: ")


def one(seed: int) -> tuple[str, str]:
    """How a program went, and the program with what was said about it.

    Even seeds make programs of numbers, odd ones of texts and lists."""
    source = (WordWriter if seed % 2 else Writer)(seed).program()
    engines = [[sys.executable, "-m", "kosika.cli"]]
    if os.environ.get("KOSIKA_NATIVE"):
        engines.append([os.environ["KOSIKA_NATIVE"]])
    with tempfile.TemporaryDirectory() as folder:
        file, made = Path(folder, "p.kos"), Path(folder, "p")
        file.write_text(source, encoding="utf-8")
        answers = []
        for engine in engines:
            line = [*engine, "run", str(file), "--trace", str(Path(folder, "t")), "--max-function-calls", "1000000"]
            try:
                ran = subprocess.run(line, capture_output=True, text=True, cwd=HERE.parent, timeout=10)
            except subprocess.TimeoutExpired:
                return "too slow for the engines", source
            answers.append(said(ran))
        if any("Check failed" in one or "Execution exceeded" in one for one in answers):
            return "not a fair program", source + "\n".join(answers)
        if len(set(answers)) > 1:
            return "the engines differ", source + "\n".join(answers)
        try:
            made.write_bytes(build(source))
        except Refused as why:
            return "not built", f"{source}\n{why}"
        made.chmod(0o755)
        # An empty environment: nothing to find Python, Go or a library with.
        ran = subprocess.run([str(made)], capture_output=True, text=True, env={}, timeout=20)
    alone = said(ran)
    if alone == answers[0]:
        return ("same answer" if ran.returncode == 0 else "same failure"), source
    if TOO_LARGE in alone:
        return "past 64 bits, refused", source
    return "DIFFERENT", f"{source}\nengines: {answers[0]}\nalone: {alone} ({ran.returncode})"


if __name__ == "__main__":
    count, seed = int(sys.argv[1]), int(sys.argv[2])
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        went = list(pool.map(one, range(seed, seed + count)))
    print(dict(collections.Counter(how for how, _ in went)))
    for how, text in went:
        if how in ("DIFFERENT", "not built", "the engines differ"):
            print(f"\n== {how}\n{text}")
            break
    sys.exit(any(how in ("DIFFERENT", "not built") for how, _ in went))
