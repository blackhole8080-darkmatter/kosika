"""The ladder a change climbs: what passes, what fails, and what it says."""

from __future__ import annotations

from pathlib import Path

import pytest

from kosika.coder_gate import changed_paths, gate


@pytest.fixture(autouse=True)
def engine_importable(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gate starts `kosika` in the folder it checks. A temporary folder
    holds no checkout, so the one being tested goes on the path, as a run's
    own copy of Kosika does."""

    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parent.parent))


def writing(root: Path, name: str, text: str) -> None:

    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_a_clean_change_passes_compile_and_its_tests(tmp_path: Path) -> None:
    writing(tmp_path, "calc.py", "def add(a, b):\n    return a + b\n")
    writing(
        tmp_path,
        "tests/test_calc.py",
        "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
    )
    verdict = gate(tmp_path, ["calc.py"], tests=["tests/test_calc.py"])
    names = [stage.name for stage in verdict.stages]
    assert "compile" in names
    assert any(name.startswith("tests (") for name in names)
    assert verdict.ok, verdict.text()
    assert verdict.text().startswith("All ")


def test_python_that_does_not_parse_fails_at_compile(tmp_path: Path) -> None:
    writing(tmp_path, "broken.py", "def f(:\n    return 1\n")
    verdict = gate(tmp_path, ["broken.py"])
    assert not verdict.ok
    assert verdict.failures()[0].name == "compile"
    assert "broken.py" in verdict.text()


def test_a_failing_test_is_reported_with_what_it_said(tmp_path: Path) -> None:
    writing(tmp_path, "calc.py", "def add(a, b):\n    return a + b\n")
    writing(
        tmp_path,
        "tests/test_calc.py",
        "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 4\n",
    )
    verdict = gate(tmp_path, ["calc.py"], tests=["tests/test_calc.py"])
    assert not verdict.ok
    failed = verdict.failures()[-1]
    assert "tests (" in failed.name
    assert "assert" in verdict.text()


def test_a_test_file_that_is_not_there_is_not_run(tmp_path: Path) -> None:
    writing(tmp_path, "calc.py", "def add(a, b):\n    return a + b\n")
    verdict = gate(tmp_path, ["calc.py"], tests=["tests/test_missing.py"])
    assert not any("test_missing" in stage.name for stage in verdict.stages)
    assert verdict.ok


def test_a_project_that_is_not_a_git_project_has_no_changed_files(
    tmp_path: Path,
) -> None:
    assert changed_paths(tmp_path) == []


@pytest.mark.slow
def test_a_kosika_file_is_held_to_its_own_tests(tmp_path: Path) -> None:
    writing(
        tmp_path,
        "main.kos",
        "record Out { value: Number }\n\n"
        "fn add(a: Number, b: Number) -> Number {\n  return a + b\n}\n\n"
        'test "it adds" {\n  expect add(1, 2) == 3\n}\n\n'
        "workflow main() -> Out {\n  out = {value: add(1, 2)}\n}\n",
    )
    verdict = gate(tmp_path, ["main.kos"])
    assert any(stage.name.startswith("kosika test") for stage in verdict.stages)
    assert verdict.ok, verdict.text()


@pytest.mark.slow
def test_the_kosika_files_of_a_change_are_tested_in_one_start(
    tmp_path: Path,
) -> None:
    program = (
        "record Out { value: Number }\n\n"
        "fn add(a: Number, b: Number) -> Number {\n  return a + b\n}\n\n"
        'test "it adds" {\n  expect add(1, 2) == 3\n}\n\n'
        "workflow main() -> Out {\n  out = {value: add(1, 2)}\n}\n"
    )
    writing(tmp_path, "one.kos", program)
    writing(tmp_path, "two.kos", program)
    verdict = gate(tmp_path, ["one.kos", "two.kos"])
    # One start for the engine, however many files the change wrote.
    kosika = [stage for stage in verdict.stages if stage.name.startswith("kosika test")]
    assert len(kosika) == 1, verdict.text()
    assert "one.kos" in kosika[0].name and "two.kos" in kosika[0].name
    assert verdict.ok, verdict.text()
