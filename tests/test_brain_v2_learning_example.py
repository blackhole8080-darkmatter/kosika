"""Independent answer key, warm/cold evidence and storage isolation for Brain Learning."""
import json
from pathlib import Path
from random import Random

from kosika.lessons import Lessons
from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.modules import load_program
from kosika.runtime import replay, run

ROOT = Path(__file__).resolve().parents[1] / "examples" / "brain_v2.kos"


def fixture(*values):
    return ScriptedModelProvider([ModelResponse(content=json.dumps({"total": x})) for x in values])


def invoke(program, directory, problem, trace=None, model=None, skill="kosika.brain.learning/v1"):
    return run(program, "use_learning", trace, inputs={"a": {"id": skill, "problem": problem}},
               lessons=Lessons(directory), model_bindings={"study_writer": model} if model is not None else None)


def nested(rows):
    for row in rows:
        yield row
        yield from nested(row.get("events", []))


def answer_event(trace):
    rows = nested(json.loads(x) for x in trace.read_text().splitlines())
    events = [r for r in rows if r.get("event") == "model_return" and r.get("model") == "study_writer"]
    returned, = events
    return returned


def test_learning_keeps_only_correct_answers_and_rechecks_private_exact_recall(tmp_path):
    p = load_program(ROOT)
    a, b = tmp_path / "project-a", tmp_path / "project-b"
    cold, warm = tmp_path / "cold.trace", tmp_path / "warm.trace"
    problem = {"subject": "folded maps", "groups": 13, "per_group": 9}
    expected = sum([problem["per_group"]] * problem["groups"])
    model = fixture(expected - 1, expected)
    first = invoke(p, a, problem, cold, model)
    assert first["outcome"]["state"] == "checked" and first["outcome"]["total"] == expected
    assert len(model.requests) == 2 and len(answer_event(cold)["rejected"]) == 1
    assert invoke(p, a, problem, warm) == first and replay(warm) == first
    assert answer_event(warm)["learned"]["how"] == "same"
    assert invoke(p, b, problem)["outcome"]["state"] == "unavailable"
    assert invoke(p, a, {**problem, "groups": 9, "per_group": 13})["outcome"]["state"] == "unavailable"
    assert not list(b.glob("lessons/*.json"))
    path, = a.glob("lessons/*.json")
    records = json.loads(path.read_text())
    assert len(records) == 1 and records[0]["answer"] == {"total": expected}
    records[0]["answer"]["total"] = expected - 1
    path.write_text(json.dumps(records))
    assert invoke(p, a, problem)["outcome"]["state"] == "unavailable"


def test_bounded_oracle_checks_cold_and_warm_over_32_new_problems(tmp_path):
    rng = Random(515)
    p = load_program(ROOT)
    for i in range(32):
        problem = {"subject": f"case {i}", "groups": rng.randint(1, 20), "per_group": rng.randint(1, 20)}
        expected = sum([problem["per_group"]] * problem["groups"])
        path = tmp_path / f"case-{i}"
        model = fixture(expected + 1, expected)
        result = invoke(p, path, problem, model=model)
        assert result["outcome"]["state"] == "checked" and result["outcome"]["total"] == expected, i
        assert len(model.requests) == 2 and invoke(p, path, problem) == result


def test_no_lesson_and_no_unapproved_model_calls_on_refusal(tmp_path):
    p = load_program(ROOT)
    problem = {"subject": "notebooks", "groups": 6, "per_group": 7}
    bad = fixture(40, 41)
    assert invoke(p, tmp_path, problem, model=bad)["outcome"]["state"] == "unavailable"
    assert len(bad.requests) == 2 and not list(tmp_path.glob("lessons/*.json"))
    never = fixture(42)
    assert invoke(p, tmp_path, problem, model=never, skill="kosika.brain.learning/v2")["source"] == "not_run"
    assert invoke(p, tmp_path, {**problem, "groups": 0}, model=never)["outcome"]["state"] == "invalid_input"
    assert not never.requests
