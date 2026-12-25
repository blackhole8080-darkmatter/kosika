"""Python and Go functions read into Kosika, and proved against the original."""

import dataclasses
import shutil
import sys
from pathlib import Path

import pytest

from kosika import cli, reading, reading_go, reading_python

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "translate"
needs_go = pytest.mark.skipif(not shutil.which("go"), reason="needs Go")


@pytest.fixture
def kosika(monkeypatch):
    def run(*words):
        monkeypatch.setattr(sys, "argv", ["kosika", *map(str, words)])
        return cli.main()

    return run


def python(source, name):
    return reading_python.read_source(source, [name])[0]


def go(tmp_path, source, name):
    path = tmp_path / "given.go"
    path.write_text("package given\n\n" + source, encoding="utf-8")
    return reading_go.read_files([path], [name])[0]


def test_the_python_example(tmp_path, capsys, kosika):
    out = tmp_path / "grades.kos"
    given = str(EXAMPLES / "grades.py")
    assert kosika("translate", given, "--output", out) == 1
    said = capsys.readouterr().err
    assert said.count("proved ") == 3
    assert "left out surname: not yet" in said
    assert "surname" not in out.read_text(encoding="utf-8")
    assert kosika("test", out) == 0


@needs_go
def test_the_go_example(tmp_path, capsys, kosika):
    out = tmp_path / "words.kos"
    given = str(EXAMPLES / "words.go")
    assert kosika("translate", given, "--output", out) == 1
    said = capsys.readouterr().err
    assert "proved   Longest" in said and "only for plain English letters" in said
    assert "proved   Share" in said
    assert "left out Flags: not yet: the operator |" in said
    assert kosika("test", out) == 0


@pytest.mark.parametrize("given", ["grades.py", "shop.kos"])
def test_one_side_has_to_be_kosika(given, capsys, kosika):
    to = "go" if given.endswith(".py") else "kosika"
    assert kosika("translate", EXAMPLES / given, "--to", to) == 2
    assert "one side" in capsys.readouterr().err


def test_a_wrong_reading_is_refused():
    module = reading_python.Module("def twice(n: int) -> int:\n    return n * 2\n")
    right = reading_python.read(module, "twice")
    assert reading.prove(right, reading_python.run_original).proved
    wrong = dataclasses.replace(right, source=right.source.replace("* 2", "* 3"))
    made = reading.prove(wrong, reading_python.run_original)
    assert not made.proved and made.reason.startswith("not the same")


@pytest.mark.parametrize(
    "body",
    [
        "return n // 7 + n % 7",
        "return -n // 3",
        "return sum(i * i for i in range(n % 9))",
        "return int(str(abs(n))[::-1])",
    ],
)
def test_python_whole_numbers(body):
    made = python(f"def f(n: int) -> int:\n    {body}\n", "f")
    assert made.proved, made.reason


def test_what_is_not_understood_is_never_run(tmp_path):
    mark = tmp_path / "ran"
    source = f"def f(n: int) -> int:\n    open({str(mark)!r}, 'w')\n    return n\n"
    made = python(source, "f")
    assert not made.proved and made.reason.startswith("not yet")
    assert not mark.exists()


@needs_go
@pytest.mark.parametrize(
    "source",
    [
        "func F(a, b int) int { if b == 0 { return 0 }; return a/b*10 + a%b }",
        "func F(xs []int) int { t := 0; for i, x := range xs { t += i * x }; return t }",
        "func F(m map[string]int, k string) int { m2 := m[k]; return m2 + len(m) }",
        "type P struct { X, Y int }\nfunc F(p P) P { p.X += p.Y; return p }",
        "func F(n int) (int, bool) { if n < 0 { return 0, false }; return n, true }",
        "func F(n int) int { s := 0; for i := 0; i < n%20; i++ {"
        " if i%3 == 0 { continue }; s += i }; return s }",
    ],
)
def test_go_functions(tmp_path, source):
    made = go(tmp_path, source, "F")
    assert made.proved, made.reason


@needs_go
def test_go_order_of_a_map_is_refused(tmp_path):
    source = (
        'func F(m map[string]int) string { s := ""'
        "; for k := range m { s += k }; return s }"
    )
    assert "order" in go(tmp_path, source, "F").reason


@needs_go
def test_go_changing_the_callers_list_is_refused(tmp_path):
    source = "func F(xs []int) int { if len(xs) > 0 { xs[0] = 1 }; return len(xs) }"
    assert "belongs to the caller" in go(tmp_path, source, "F").reason


@needs_go
@pytest.mark.parametrize(
    ("body", "english"),
    [
        ("return len(s)", True),
        ("if len(s) == 0 { return 1 }; return 2", False),
        ("return len([]rune(s))", False),
        ('return strings.Index(s, "x")', True),
    ],
)
def test_go_counting_bytes_is_said(tmp_path, body, english):
    used = 'import "strings"\n' if "strings" in body else ""
    made = go(tmp_path, f"{used}func F(s string) int {{ {body} }}", "F")
    assert made.proved, made.reason
    assert made.plain_only == english
