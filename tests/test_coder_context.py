"""The coder's context engine: what it reads, what it chooses, what it cuts."""

from __future__ import annotations

from pathlib import Path

from kosika.coder_context import Brief, brief, build, compact


def writing(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def project(root: Path) -> None:
    writing(
        root,
        "calc.py",
        "import math\n\n\ndef add(a, b):\n    return a + b\n\n\n"
        "class Shape:\n    def area(self):\n        return 0\n",
    )
    writing(
        root,
        "tests/test_calc.py",
        "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
    )
    writing(
        root,
        "words.py",
        "def count_words(text):\n    return len(text.split())\n",
    )
    writing(root, "README.md", "# Calculator\n\nA small calculator.\n")


def test_the_index_names_what_each_file_declares(tmp_path: Path) -> None:
    project(tmp_path)
    index = build(tmp_path)
    calc = index.files["calc.py"]
    assert [symbol.name for symbol in calc.symbols] == ["add", "Shape", "area"]
    assert calc.symbols[0].line == 4
    assert calc.symbols[1].line == 8
    # A method is a symbol too: a task may name one and nothing else.
    assert calc.symbols[2].line == 9
    assert "math" in calc.imports
    assert index.files["tests/test_calc.py"].is_test
    assert not index.files["calc.py"].is_test
    assert index.declared("add") == ["calc.py"]


def test_a_store_is_not_the_project(tmp_path: Path) -> None:
    project(tmp_path)
    writing(tmp_path, ".venv/lib/thing.py", "def hidden():\n    return 1\n")
    writing(tmp_path, "__pycache__/calc.py", "def cached():\n    return 1\n")
    index = build(tmp_path)
    assert not any(name.startswith(".venv/") for name in index.files)
    assert not any("__pycache__" in name for name in index.files)


def test_a_kosika_file_is_read_for_its_own_shape(tmp_path: Path) -> None:
    writing(
        tmp_path,
        "std/text.kos",
        '// Words.\nexport [words_of]\n\nfn words_of(text: Text) -> Text[] {\n'
        "  return text.words()\n}\n\n"
        'test "a sentence gives its words" {\n  expect words_of("a b") == ["a", "b"]\n}\n',
    )
    index = build(tmp_path)
    info = index.files["std/text.kos"]
    assert [symbol.name for symbol in info.symbols] == [
        "words_of",
        'test "a sentence gives its words"',
    ]
    assert info.symbols[0].kind == "fn"
    assert info.symbols[1].kind == "test"


def test_the_brief_puts_the_file_the_task_names_first(tmp_path: Path) -> None:
    project(tmp_path)
    plan = brief(build(tmp_path), "add a function subtract to calc.py, with a test")
    assert isinstance(plan, Brief)
    assert plan.files[0] == "calc.py"
    assert "calc.py" in plan.text
    assert "read first" in plan.text
    assert plan.missing == ()


def test_the_brief_says_when_a_named_file_is_absent(tmp_path: Path) -> None:
    project(tmp_path)
    plan = brief(build(tmp_path), "add a function is_even to greet.py")
    assert "greet.py" in plan.missing
    assert "not in this folder" in plan.text


def test_the_brief_fits_the_budget_it_is_given(tmp_path: Path) -> None:
    project(tmp_path)
    for number in range(40):
        writing(tmp_path, f"module_{number}.py", f"def thing_{number}():\n    return {number}\n")
    index = build(tmp_path)
    for budget in (200, 400, 1200, 4000):
        plan = brief(index, "change thing_3 in module_3.py", budget=budget)
        assert len(plan.text) <= budget


def test_the_same_folder_and_task_give_the_same_brief(tmp_path: Path) -> None:
    project(tmp_path)
    task = "add a function subtract to calc.py, with a test"
    first = brief(build(tmp_path), task)
    second = brief(build(tmp_path), task)
    assert first.text == second.text
    assert first.files == second.files


def test_compacting_keeps_the_beginning_the_end_and_says_what_went() -> None:
    messages = [("system", "You are a careful programmer."), ("user", "Add subtract.")]
    messages += [("assistant", f"step {number} " + "x" * 900) for number in range(12)]
    kept = compact(messages, 3000)
    assert kept[0] == messages[0]
    assert kept[1] == messages[1]
    assert any(role == "system" and "left out" in text for role, text in kept)
    assert kept[-1][1].startswith("step 11")
    assert sum(len(text) for _, text in kept) <= 3000


def test_a_short_transcript_is_returned_unchanged() -> None:
    messages = [("system", "Hello."), ("user", "A task.")]
    assert compact(messages, 1000) == messages
