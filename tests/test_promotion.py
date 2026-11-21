"""Promoting a finished run: the answers it was given become answers the
program must keep getting right, cold and warm."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from kosika.checker import check
from kosika.learning_evaluation import evaluate_learning
from kosika.lessons import Lessons
from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.modules import load_program
from kosika.promotion import PromotionError, promote, promote_to_text
from kosika.runtime import run

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "benchmarks" / "learning" / "assistant.kos"
INPUTS = {"ticket": {"text": "How do I change my card?"}}
ANSWER = {"text": "Open Settings, then Billing."}


def scripted(*values: dict) -> ScriptedModelProvider:
    return ScriptedModelProvider(
        [ModelResponse(content=json.dumps(value)) for value in values]
    )


def one_run(
    folder: Path,
    *,
    answer: dict = ANSWER,
    trace: str = "run.jsonl",
    ask: bool = True,
) -> Path:
    """One run of the benchmark program, keeping its lessons in `folder`."""

    program = load_program(SOURCE)
    check(program)
    path = folder / trace
    run(
        program,
        "reply",
        path,
        inputs=INPUTS,
        model_bindings={"writer": scripted(answer)} if ask else {},
        lessons=Lessons(folder / "memory"),
    )
    return path


def test_a_finished_run_becomes_a_task_that_passes_cold_and_warm(
    tmp_path: Path,
) -> None:
    trace = one_run(tmp_path)
    tasks = tmp_path / "tasks.json"

    written = promote([trace], INPUTS, tasks)

    assert written["workflow"] == "reply"
    assert written["task"]["id"] == "reply"
    assert written["task"]["expected"] == ANSWER
    assert written["task"]["responses"] == {"writer": [ANSWER]}
    assert written["learned"] == 0
    assert "reply" in promote_to_text(written)
    report = evaluate_learning(SOURCE, tasks, tmp_path / "out")
    assert report["cold_passed"] == report["warm_passed"] == 1
    assert report["warm"]["from_lessons"] == 1
    assert report["calls_saved"] == 1


def test_what_a_warm_run_learned_is_what_gets_pinned(tmp_path: Path) -> None:
    one_run(tmp_path)
    warm = one_run(tmp_path, trace="warm.jsonl", ask=False)

    written = promote([warm], INPUTS, tmp_path / "tasks.json")

    assert written["task"]["responses"] == {"writer": [ANSWER]}
    assert written["learned"] == 1
    assert (
        evaluate_learning(SOURCE, tmp_path / "tasks.json", tmp_path / "out")[
            "cold_passed"
        ]
        == 1
    )


def test_a_run_that_did_not_finish_is_refused(tmp_path: Path) -> None:
    trace = tmp_path / "bad.jsonl"
    trace.write_text(
        json.dumps({"event": "run_failed", "workflow": "reply", "code": "error"})
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(PromotionError, match="did not finish"):
        promote([trace], INPUTS, tmp_path / "tasks.json")

    assert not (tmp_path / "tasks.json").exists()


def test_runs_of_the_same_request_that_disagree_are_refused(
    tmp_path: Path,
) -> None:
    first = one_run(tmp_path / "a")
    second = one_run(tmp_path / "b", answer={"text": "Ask the billing team."})

    with pytest.raises(PromotionError, match="different results"):
        promote([first, second], INPUTS, tmp_path / "tasks.json")


def test_a_trace_with_no_model_answer_is_refused(tmp_path: Path) -> None:
    trace = tmp_path / "empty.jsonl"
    trace.write_text(
        json.dumps({"event": "run_complete", "workflow": "reply", "result": ANSWER})
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(PromotionError, match="asked no model"):
        promote([trace], INPUTS, tmp_path / "tasks.json")


def test_the_command_writes_the_task(tmp_path: Path, monkeypatch) -> None:
    trace = one_run(tmp_path)
    inputs = tmp_path / "inputs.json"
    inputs.write_text(json.dumps(INPUTS), encoding="utf-8")
    out = tmp_path / "task.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "kosika",
            "learn-promote",
            "--trace",
            str(trace),
            "--inputs",
            str(inputs),
            "--out",
            str(out),
        ],
    )
    from kosika.cli import main

    assert main() == 0
    assert json.loads(out.read_text(encoding="utf-8"))["tasks"][0]["id"] == "reply"
