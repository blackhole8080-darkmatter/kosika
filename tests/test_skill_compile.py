"""Compiling the promotions of one workflow into a skill it can be called by."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from kosika.learning_evaluation import TASKS_SCHEMA
from kosika.skill_compile import (
    SKILL_SCHEMA,
    SkillError,
    compiled_skill,
    learn_skill,
    read_skill,
    skill_to_text,
)

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "benchmarks" / "learning" / "assistant.kos"
INPUTS = {"ticket": {"text": "How do I change my card?"}}
ANSWER = {"text": "Open Settings, then Billing."}


def task_file(
    folder: Path,
    *,
    name: str = "tasks.json",
    workflow: str = "reply",
    ids: tuple[str, ...] = ("reply",),
    inputs: dict | None = None,
) -> Path:
    """A learning task file of one workflow, as `learn-promote` writes it."""

    tasks = [
        {
            "id": task_id,
            "inputs": INPUTS if inputs is None else inputs,
            "expected": ANSWER,
            "responses": {"writer": [ANSWER]},
        }
        for task_id in ids
    ]
    path = folder / name
    path.write_text(
        json.dumps({"schema": TASKS_SCHEMA, "workflow": workflow, "tasks": tasks}),
        encoding="utf-8",
    )
    return path


def test_two_promotions_of_one_workflow_become_one_skill(tmp_path: Path) -> None:
    first = task_file(tmp_path, name="one.json", ids=("one",))
    second = task_file(tmp_path, name="two.json", ids=("two",))

    skill = compiled_skill(SOURCE, [first, second])

    assert skill["schema"] == SKILL_SCHEMA
    assert skill["id"] == "reply"
    assert skill["workflow"] == "reply"
    assert skill["parameters"] == [{"name": "ticket", "type": "Ticket"}]
    assert skill["output"] == "Said"
    assert skill["tasks"] == 2
    assert [fixture["tasks"] for fixture in skill["fixtures"]] == [["one"], ["two"]]
    assert len(skill["program"]["sha256"]) == 64
    assert SOURCE.as_posix() in skill["program"]["path"]


def test_the_skill_is_written_and_reads_back(tmp_path: Path) -> None:
    tasks = task_file(tmp_path)
    out = tmp_path / "reply.skill.json"

    written = learn_skill(SOURCE, [tasks], out)

    assert json.loads(out.read_text(encoding="utf-8")) == written["skill"]
    assert read_skill(out) == written["skill"]
    text = skill_to_text(written)
    assert "reply" in text
    assert "ticket: Ticket" in text
    assert "Said" in text


def test_task_files_of_different_workflows_are_refused(tmp_path: Path) -> None:
    first = task_file(tmp_path, name="one.json", ids=("one",))
    second = task_file(tmp_path, name="two.json", workflow="other", ids=("two",))

    with pytest.raises(SkillError, match="different workflows"):
        compiled_skill(SOURCE, [first, second])


def test_a_workflow_the_program_does_not_declare_is_refused(tmp_path: Path) -> None:
    tasks = task_file(tmp_path, workflow="missing")

    with pytest.raises(SkillError, match="declares no workflow"):
        compiled_skill(SOURCE, [tasks], skill_id="missing")


def test_tasks_asked_with_other_inputs_than_the_workflow_takes_are_refused(
    tmp_path: Path,
) -> None:
    tasks = task_file(tmp_path, inputs={"note": {"text": "Say hello."}})

    with pytest.raises(SkillError, match="is asked with"):
        compiled_skill(SOURCE, [tasks])


def test_the_same_task_id_in_two_files_is_refused(tmp_path: Path) -> None:
    first = task_file(tmp_path, name="one.json", ids=("same",))
    second = task_file(tmp_path, name="two.json", ids=("same",))

    with pytest.raises(SkillError, match="more than one file"):
        compiled_skill(SOURCE, [first, second])


def test_a_file_that_is_not_a_skill_does_not_read(tmp_path: Path) -> None:
    broken = tmp_path / "not-a-skill.json"
    broken.write_text(json.dumps({"schema": "something/else"}), encoding="utf-8")

    with pytest.raises(SkillError, match="needs exactly"):
        read_skill(broken)


def test_the_command_writes_the_skill(tmp_path: Path, monkeypatch) -> None:
    tasks = task_file(tmp_path)
    out = tmp_path / "reply.skill.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "kosika",
            "learn-skill",
            "--source",
            str(SOURCE),
            "--tasks",
            str(tasks),
            "--out",
            str(out),
        ],
    )
    from kosika.cli import main

    assert main() == 0
    assert json.loads(out.read_text(encoding="utf-8"))["workflow"] == "reply"
