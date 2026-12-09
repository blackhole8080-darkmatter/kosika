"""Kosika mends the shape mistakes small models make, and only keeps a fix
that its own checker likes better."""

from __future__ import annotations

import json
from pathlib import Path

from kosika.shape_fix import mend
from kosika.spec_benchmark import judge, load_tasks, run_task

ROOT = Path(__file__).resolve().parents[1]
TASKS = {t.id: t for t in load_tasks(ROOT / "benchmarks" / "spec" / "tasks.json")}

RETURN_AT_END = """record Request { n: Number }
record Result { value: Number }

fn factorial(n: Number) -> Number recurse 16 {
  return if n <= 1 { 1 } else { n * factorial(n: n - 1) }
}

workflow main(request: Request) -> Result {
  result = factorial(request.n)
  return {value: result}
}
"""

LETS_IN_WORKFLOW = """record Command { name: Text }
record Reply { text: Text }

workflow main(command: Command) -> Reply {
  let text: Text = if command.name == "start" { "Starting" } else { if command.name == "stop" { "Stopping" } else { "Unknown command" } }
  return {text: text}
}
"""


def test_a_return_at_the_end_of_a_workflow_becomes_a_step():
    mended = mend(RETURN_AT_END)
    assert mended.fixes == ("return-step:main",)
    assert "answer = {value: result}" in mended.source
    assert judge(TASKS["05_factorial"], RETURN_AT_END).passed is False
    assert judge(TASKS["05_factorial"], mended.source).passed is True


def test_plain_computing_in_a_workflow_moves_into_a_fn():
    mended = mend(LETS_IN_WORKFLOW)
    assert mended.fixes == ("lift-to-fn:main",)
    assert "fn main_work(command: Command) -> Reply {" in mended.source
    assert judge(TASKS["07_command"], mended.source).passed is True


def test_a_workflow_that_asks_a_model_is_never_lifted():
    source = """record Q { text: Text }
model helper { input: Q output: Q }
workflow main(q: Q) -> Q {
  let x = 1
  answer = ask helper with q
}
"""
    assert not any(f.startswith("lift") for f in mend(source).fixes)


def test_every_reference_answer_is_left_passing():
    for task_id, task in TASKS.items():
        source = (ROOT / "benchmarks" / "spec" / "reference" / f"{task_id}.kos").read_text(
            encoding="utf-8"
        )
        mended = mend(source)
        if mended.fixes:
            assert judge(task, mended.source).passed, task_id


def test_a_mended_program_is_kept_only_when_it_gets_further():
    answers = iter([RETURN_AT_END, RETURN_AT_END])
    result = run_task(
        TASKS["05_factorial"], lambda task, history: (next(answers), {}), mend=True
    )
    assert result.passed and result.first_try
    assert result.attempts[0].mended == ("return-step:main",)
    plain = run_task(
        TASKS["05_factorial"],
        lambda task, history: (RETURN_AT_END, {}),
        max_attempts=1,
    )
    assert not plain.passed and plain.attempts[0].mended == ()


def test_replaying_a_real_3b_run_mended_passes_far_more():
    """The Dec 3 qwen2.5-coder:3b answers, judged again, as written and mended."""

    run = json.loads(
        (ROOT / "benchmarks" / "spec" / "results" / "qwen2.5-coder-3b.json").read_text(
            encoding="utf-8"
        )
    )
    as_written = mended = 0
    for row in run["results"]:
        task = TASKS[row["id"]]
        sources = [a["source"] for a in row["attempts"]]
        as_written += any(judge(task, s).passed for s in sources)
        mended += any(
            judge(task, s).passed or judge(task, mend(s).source).passed for s in sources
        )
    assert as_written == 6
    assert mended >= 14
