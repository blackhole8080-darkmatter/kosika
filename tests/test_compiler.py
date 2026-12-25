"""The compiler written in Kosika (compiler/), held to the engines.

The programs it builds are run on Linux on a 64-bit Intel or AMD processor
only, since that is what it writes. What it reads and refuses is held
everywhere.
"""

import json
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "compiler"))

from make import Refused, build  # noqa: E402

from kosika.lexer import lex  # noqa: E402

RUNS_HERE = sys.platform == "linux" and platform.machine() == "x86_64"

SAME_WORDS = """import "lexer.kos"
record Ask { source: Text expected: Token[] }
record Said { same: Bool }
fn main(ask: Ask) -> Said {
  return {same: tokens_of(ask.source) == ask.expected}
}
"""


# Texts, lists, records, optionals, f-texts, match and an input, in one program,
# since building one takes a while in the Python engine.
MANY = """record Item { name: Text price: Number tags: Text[] note: Text? }
record Ask { items: Item[] word: Text limit: Number? }
record Answer { said: Text[] numbers: Number[] best: Item? items: Item[] same: Bool }

fn kind(n: Number) -> Text {
  return match n { case 1 { "one" } case 2 { "two" } case _ { f"many ({n})" } }
}

fn main(ask: Ask) -> Answer {
  let w = ask.word
  var best: Item? = null
  for item in ask.items {
    if best == null or item.price > best.value().price { best = item }
  }
  let halves = ask.items.append({name: "new", price: -3, tags: [], note: null})
  return {
    said: [w.slice(1, 3), w.slice(4, 7), w.reverse(), w.replace("a", "--"), w.split("a").join("|"), w.trim() + ".",
      w.take(2) + w.drop(2), "ab".repeat(3), f"{{{w.length()}}} {ask.limit.or(7)}", kind(1), kind(ask.items.length()), "Ab".upper(), "Ab".lower(),
      (for c in w.chars() where c != "a" { c }).join("")],
    numbers: [w.index_of("n").or(-1), w.index_of("q").or(-1), "-12".to_number().or(0), "x".to_number().or(9),
      (for i in ask.items { i.price }).sum(), [3, 1, 2].sort()[0], [3, 1, 2].reverse().index_of(3).or(-1), [1, 1, 2].unique().length(), [5, 6, 7][-1]],
    best: best,
    items: halves.slice(1, 3).set(0, {name: "it's", price: 0, tags: ["a", "b"], note: w}),
    same: ask.items == halves.take(ask.items.length()) and w.starts_with(" b") and w.ends_with("a")
  }
}
"""
ASKED = {
    "ask": {
        "items": [
            {"name": "tea", "price": 3, "tags": ["hot", "\u00e9\U0001f600\n"], "note": None},
            {"note": "say \"hi\"", "tags": [], "price": 12, "name": "cake"},
        ],
        "word": " banana",
        "limit": None,
    }
}


def alone(source: str, given: object = None) -> tuple[int, str]:
    """What a built program writes, run with nothing around it."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "program")
        file.write_bytes(build(source))
        file.chmod(0o755)
        text = "" if given is None else given if isinstance(given, str) else json.dumps(given)
        ran = subprocess.run([str(file)], input=text, capture_output=True, text=True, env={}, encoding="utf-8", timeout=20)
    return ran.returncode, (ran.stdout + ran.stderr).strip()


def main_giving(value: str, before: str = "") -> str:
    return f"record Answer {{ n: Number }}\n{before}\nfn main() -> Answer {{ return {{n: {value}}} }}\n"


class CompilerTests(unittest.TestCase):
    def test_it_reads_kosika_into_the_same_words_as_the_engines(self) -> None:
        files = [ROOT / "compiler" / name for name in ("lexer.kos", "machine.kos")]
        files.append(ROOT / "kosika" / "std" / "text.kos")
        with tempfile.TemporaryDirectory() as folder:
            here = Path(folder)
            lexer = (ROOT / "compiler" / "lexer.kos").read_text(encoding="utf-8")
            (here / "lexer.kos").write_text(lexer, encoding="utf-8")
            (here / "main.kos").write_text(SAME_WORDS, encoding="utf-8")
            for file in files:
                source = file.read_text(encoding="utf-8")
                words = [
                    {"kind": t.kind, "value": t.value, "line": t.line, "column": t.column}
                    for t in lex(source)
                ]
                ask = {"ask": {"source": source, "expected": words}}
                (here / "ask.json").write_text(json.dumps(ask), encoding="utf-8")
                ran = subprocess.run(
                    [sys.executable, "-m", "kosika.cli", "run", str(here / "main.kos")]
                    + ["--input", str(here / "ask.json"), "--trace", str(here / "t")]
                    + ["--max-function-calls", "1000000"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                )
                with self.subTest(file.name):
                    self.assertIn("{'same': True}", ran.stdout, ran.stderr)

    def test_the_file_is_a_program_and_the_same_each_time(self) -> None:
        source = main_giving("6 * 7")
        made = build(source)
        self.assertEqual(made[:5], b"\x7fELF\x02")
        self.assertEqual(made, build(source))
        self.assertLess(len(made), 2000)

    def test_what_it_cannot_build_it_refuses_by_name_and_line(self) -> None:
        for source, reason in (
            (main_giving("1.5"), "only build whole numbers yet, not 1.5 (line 3)"),
            (main_giving("7 / 2"), "only divide as `(a / b).floor()` yet (line 3)"),
            (main_giving("other(1)"), "Unknown function 'other' (line 3)"),
            (main_giving("1 + true"), "'+' needs a Number, not Bool (line 3)"),
            (main_giving("9223372036854775808"), "too large for a program that stands alone"),
            (main_giving("1", "workflow w() -> Answer { }"), "cannot build 'workflow' yet (line 2)"),
            (main_giving('"a".words().length()'), "cannot build `.words(...)` on a Text yet (line 3)"),
            ("record A { n: Number }\nfn main(n: Number) -> A { return {n: n} }", "must be a record, not Number"),
            ("fn helper() -> Number { return 1 }", "needs a `fn main()`"),
        ):
            with self.subTest(reason), self.assertRaises(Refused) as refused:
                build(source)
            self.assertIn(reason, str(refused.exception))

    @unittest.skipUnless(RUNS_HERE, "it writes programs for 64-bit Linux")
    def test_a_program_runs_with_nothing_around_it(self) -> None:
        source = (ROOT / "examples" / "standalone" / "primes.kos").read_text(encoding="utf-8")
        self.assertEqual(alone(source), (0, "{'primes': 1117, 'last': 8999}"))

    @unittest.skipUnless(RUNS_HERE, "it writes programs for 64-bit Linux")
    def test_numbers_come_out_as_the_engines_give_them(self) -> None:
        for value, wanted in (
            ("-7 % 3", "2"),
            ("7 % -3", "-2"),
            ("7 % -1", "0"),
            ("(-7 / 2).floor()", "-4"),
            ("(6 / -3).floor()", "-2"),
            ("(9007199254740992 / 3).floor()", "3002399751580330"),
            ("-9223372036854775807 - 1", "-9223372036854775808"),
            ("(-9223372036854775807 - 1) % -1", "0"),
            ("(3).min(-4).abs().max(2)", "4"),
        ):
            with self.subTest(value):
                self.assertEqual(alone(main_giving(value)), (0, f"{{'n': {wanted}}}"))

    @unittest.skipUnless(RUNS_HERE, "it writes programs for 64-bit Linux")
    def test_a_failure_says_why_and_stops_with_1(self) -> None:
        deep = "fn f(n: Number) -> Number recurse {0} {{ if n == 0 {{ return 0 }} return f(n - 1) + 1 }}"
        for value, before, reason in (
            ("1 % 0", "", "Remainder by zero"),
            ("(1 / 0).floor()", "", "Division by zero"),
            ("f(5)", deep.format(5), "Recursion limit 5 exceeded for 'f'"),
            ("f(127)", deep.format(128), "Function call depth exceeds 128"),
            ("f()", 'fn f() -> Number { if true { fail "not today" } return 1 }', "not today"),
        ):
            with self.subTest(value):
                self.assertEqual(alone(main_giving(value, before)), (1, reason))
        self.assertEqual(alone(main_giving("f(126)", deep.format(128))), (0, "{'n': 126}"))
        # The engines go on past 64 bits. A program that stands alone stops:
        # it never gives a wrong number.
        code, said = alone(main_giving("9223372036854775807 + 1"))
        self.assertEqual(code, 1)
        self.assertIn("too large for a program that stands alone", said)

    @unittest.skipUnless(RUNS_HERE, "it writes programs for 64-bit Linux")
    def test_texts_lists_and_records_come_out_as_the_engine_gives_them(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            here = Path(folder)
            (here / "many.kos").write_text(MANY, encoding="utf-8")
            (here / "ask.json").write_text(json.dumps(ASKED), encoding="utf-8")
            ran = subprocess.run(
                [sys.executable, "-m", "kosika.cli", "run", str(here / "many.kos")]
                + ["--input", str(here / "ask.json"), "--trace", str(here / "t")],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
        wanted = ran.stdout.split("\nTrace: ")[0].strip()
        self.assertIn("'said'", wanted, ran.stderr)
        self.assertEqual(alone(MANY, ASKED), (0, wanted))

    @unittest.skipUnless(RUNS_HERE, "it writes programs for 64-bit Linux")
    def test_an_input_that_does_not_fit_is_refused(self) -> None:
        source = "record A { n: Number on: Bool }\nfn main(a: A) -> A { return a }"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "program")
            file.write_bytes(build(source))
            file.chmod(0o755)
            for given, code, said in (
                ('{"a": {"on": true, "n": -5}}', 0, "{'on': True, 'n': -5}"),
                ('{"a": {"n": 1}}', 1, "not written as this program needs it"),
                ('{"a": {"n": 1, "on": true, "n": 2}}', 1, "not written as this program needs it"),
                ('{"a": {"n": 1, "on": 1}}', 1, "not written as this program needs it"),
                ('{"a": {"n": 1, "on": true}} x', 1, "not written as this program needs it"),
                ('{"a": {"n": 1.5, "on": true}}', 1, "only read whole numbers"),
                ('{"a": {"n": 9223372036854775808, "on": true}}', 1, "too large"),
                ('{"a": {"n": -9223372036854775808, "on": false}}', 0, "{'n': -9223372036854775808, 'on': False}"),
                ("", 1, "not written as this program needs it"),
            ):
                ran = subprocess.run([str(file)], input=given, capture_output=True, text=True, env={}, timeout=20)
                with self.subTest(given):
                    self.assertEqual(ran.returncode, code)
                    self.assertIn(said, ran.stdout + ran.stderr)

    @unittest.skipUnless(RUNS_HERE and os.environ.get("KOSIKA_COMPILER"), "needs a compiler that itself.py made")
    def test_the_compiler_builds_itself(self) -> None:
        import itself

        made = itself.generations()
        self.assertEqual(made[-1], made[-2])

    @unittest.skipUnless(RUNS_HERE, "it writes programs for 64-bit Linux")
    def test_random_programs_answer_as_the_engine_does(self) -> None:
        import random_programs

        for seed in range(12):
            how, text = random_programs.one(seed)
            with self.subTest(seed=seed):
                self.assertNotIn(how, ("DIFFERENT", "not built"), text)


if __name__ == "__main__":
    unittest.main()
