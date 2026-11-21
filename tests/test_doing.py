"""Kosika learns a desktop task by doing it, and does it again by itself.

The hands are faked here: every test says what the desktop did, so the loop
above the hands — learn what worked, replay it, refuse what was never shown,
never repeat a broken habit — is provable without moving anyone's mouse.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, cast

import pytest

from kosika import doing


class FakeHands:
    """A desktop that answers the way the real one would."""

    def __init__(self, folder: Path | None = None, failing: str | None = None) -> None:
        self.done: list[str] = []
        self.folder = folder
        self.failing = failing
        self.agent = "Tester"
        self.script = Path("hands.py")

    def available(self) -> bool:
        return True

    def run(self, step: doing.Step) -> doing.Step:
        step.ok, step.said = self._do(step)
        self.done.append(step.text())
        return step

    def _do(self, step: doing.Step) -> tuple[bool, str]:
        if self.failing and self.failing in step.text():
            return False, "that did not work"
        if step.verb == "look":
            return True, "text edit: hello"
        if step.verb == "click-on":
            return True, f"clicked {step.arguments[1]!r}"
        return True, f"did {step.verb}"


def steps(*lines: str) -> list[doing.Step]:
    return [doing.parse(line) for line in lines]


def saved(tmp_path: Path) -> doing.Recipes:
    return doing.Recipes(tmp_path / "recipes.jsonl")


def test_a_task_shown_once_is_learned_and_kept(tmp_path: Path) -> None:
    hands: Any = FakeHands()
    recipes = saved(tmp_path)

    done = doing.teach(
        "say hello in notepad",
        steps("open notepad", "type-into notepad hello"),
        hands=hands,
        recipes=recipes,
        say=lambda _said: None,
    )

    assert done.learned and done.worked
    kept = recipes.all()
    assert [recipe.request for recipe in kept] == ["say hello in notepad"]
    assert [step.text() for step in kept[0].steps] == [
        "open notepad",
        "type-into notepad hello",
    ]


def test_a_learned_task_is_done_again_without_anyone_being_asked(
    tmp_path: Path,
) -> None:
    hands: Any = FakeHands()
    recipes = saved(tmp_path)
    doing.teach(
        "say hello in notepad",
        steps("open notepad", "type-into notepad hello"),
        hands=hands,
        recipes=recipes,
        say=lambda _said: None,
    )
    hands.done.clear()

    done = doing.do(
        "say hello in notepad", hands=hands, recipes=recipes, say=lambda _said: None
    )

    assert done.worked
    assert hands.done == ["open notepad", "type-into notepad hello"]
    assert recipes.all()[0].used == 2


def test_the_same_request_in_other_words_finds_the_same_recipe(tmp_path: Path) -> None:
    hands: Any = FakeHands()
    recipes = saved(tmp_path)
    doing.teach(
        "write hello in notepad",
        steps("open notepad", "type-into notepad hello"),
        hands=hands,
        recipes=recipes,
        say=lambda _said: None,
    )

    done = doing.do(
        "write hello into notepad", hands=hands, recipes=recipes, say=lambda _said: None
    )

    assert done.worked


def test_a_request_never_shown_is_refused_and_says_what_it_knows(
    tmp_path: Path,
) -> None:
    recipes = saved(tmp_path)

    with pytest.raises(doing.NotLearned) as refused:
        doing.do(
            "book me a flight",
            hands=cast(Any, FakeHands()),
            recipes=recipes,
            say=lambda _said: None,
        )

    said = str(refused.value)
    assert "has not done 'book me a flight'" in said
    assert "kosika teach" in said
    assert recipes.all() == []


def test_a_step_that_stops_is_not_learned(tmp_path: Path) -> None:
    recipes = saved(tmp_path)

    with pytest.raises(doing.Refused) as stopped:
        doing.teach(
            "open and type",
            steps("open notepad", "type-into notepad hello"),
            hands=cast(Any, FakeHands(failing="type-into")),
            recipes=recipes,
            say=lambda _said: None,
        )

    assert "was not learned" in str(stopped.value)
    assert recipes.all() == []


def test_a_broken_habit_is_not_repeated_forever(tmp_path: Path) -> None:
    hands: Any = FakeHands()
    recipes = saved(tmp_path)
    doing.teach(
        "open notepad",
        steps("open notepad"),
        hands=hands,
        recipes=recipes,
        say=lambda _said: None,
    )
    # It worked once; now the desktop changed under it.
    hands.failing = "open notepad"
    with pytest.raises(doing.Refused):
        doing.do("open notepad", hands=hands, recipes=recipes, say=lambda _said: None)

    with pytest.raises(doing.NotLearned) as refused:
        doing.do("open notepad", hands=hands, recipes=recipes, say=lambda _said: None)

    assert "stopped part way" in str(refused.value)


def test_every_attempt_is_written_down(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    doing.teach(
        "say hello",
        steps("open notepad"),
        hands=cast(Any, FakeHands()),
        recipes=saved(tmp_path),
        trace=trace,
        say=lambda _said: None,
    )
    doing.do(
        "say hello",
        hands=cast(Any, FakeHands()),
        recipes=saved(tmp_path),
        trace=trace,
        say=lambda _said: None,
    )

    lines = trace.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert '"taught": true' in lines[0]
    assert '"worked": true' in lines[1]


def test_a_step_cannot_open_a_program_the_hands_do_not_allow() -> None:
    with pytest.raises(doing.Refused) as refused:
        doing.parse("open powershell")

    assert "does not open 'powershell'" in str(refused.value)


def test_a_step_cannot_write_or_run_outside_its_folder() -> None:
    for line in ("write ../escape.txt hi", "run ../../evil.py"):
        with pytest.raises(doing.Refused):
            doing.parse(line)


def test_a_step_is_one_of_the_known_powers() -> None:
    with pytest.raises(doing.Refused) as refused:
        doing.parse("format the disk")

    assert "There is no 'format'" in str(refused.value)


def test_the_allowed_programs_are_the_ones_the_hands_know() -> None:
    """Two lists of programs that must not drift apart."""

    script = (
        Path(__file__).resolve().parents[1]
        / "examples"
        / "agents"
        / "hands"
        / "hands.py"
    )
    tree = ast.parse(script.read_text(encoding="utf-8"))
    known: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", "") == "OPENABLE" for target in node.targets
        ):
            known = [key.value for key in node.value.keys]  # type: ignore[attr-defined]
    assert sorted(known) == sorted(doing.ALLOWED)


def test_writing_stays_in_the_folder_and_running_says_what_it_did(
    tmp_path: Path,
) -> None:
    hands = doing.Hands(script=tmp_path / "hands.py", folder=tmp_path)
    (tmp_path / "hands.py").write_text("", encoding="utf-8")
    (tmp_path / "hello.py").write_text(
        "print('hello from a program')\n", encoding="utf-8"
    )

    wrote = hands.run(doing.parse("write notes.txt the agent wrote this"))
    ran = hands.run(doing.parse("run hello.py"))

    assert wrote.ok and (tmp_path / "notes.txt").read_text(encoding="utf-8") == (
        "the agent wrote this\n"
    )
    assert ran.ok and "hello from a program" in ran.said


def test_the_request_from_the_command_line_is_read_as_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    from kosika import cli

    seen: list[str] = []

    class Recorded(FakeHands):
        def run(self, step: doing.Step) -> doing.Step:
            seen.append(step.text())
            return super().run(step)

    monkeypatch.setenv("KOSIKA_DOING_HOME", str(tmp_path))
    monkeypatch.setattr(doing, "Hands", lambda **_options: Recorded())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "kosika",
            "teach",
            "say hello",
            "--step",
            "open notepad",
            "--step",
            "type-into notepad hi",
        ],
    )

    code = cli.main()

    assert code == 0
    assert seen == ["open notepad", "type-into notepad hi"]
    assert (tmp_path / "recipes.jsonl").is_file()
