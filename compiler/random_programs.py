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


def said(ran: subprocess.CompletedProcess[str]) -> str:
    text = (ran.stdout + ran.stderr).split("Trace:")[0].strip()
    return text.removeprefix("Workflow failed: ")


def one(seed: int) -> tuple[str, str]:
    """How a program went, and the program with what was said about it."""
    source = Writer(seed).program()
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
