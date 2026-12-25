"""The compiler written in Kosika (compiler/), held to the engines.

The programs it builds are run on Linux on a 64-bit Intel or AMD processor
only, since that is what it writes. What it reads and refuses is held
everywhere.
"""

import json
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


def alone(source: str) -> tuple[int, str]:
    """What a built program writes, run with nothing around it."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "program")
        file.write_bytes(build(source))
        file.chmod(0o755)
        ran = subprocess.run([str(file)], capture_output=True, text=True, env={}, timeout=20)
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
            (main_giving("f([1])", "fn f(xs: Number[]) -> Number { return 1 }"), "not Number["),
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
    def test_random_programs_answer_as_the_engine_does(self) -> None:
        import random_programs

        for seed in range(12):
            how, text = random_programs.one(seed)
            with self.subTest(seed=seed):
                self.assertNotIn(how, ("DIFFERENT", "not built"), text)


if __name__ == "__main__":
    unittest.main()
