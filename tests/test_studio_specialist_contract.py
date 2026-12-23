"""In-process Studio host contract, without launching or modifying the app."""
from __future__ import annotations

import json
from pathlib import Path

from kosika.lessons import Lessons
from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.modules import load_program
from kosika.runtime import replay, run

ROOT = Path(__file__).resolve().parents[1] / "examples" / "superagent_cues"


def _fixture():
    replies = json.loads((ROOT / "responses.json").read_text(encoding="utf-8"))
    return ScriptedModelProvider([ModelResponse(content=json.dumps(item)) for item in replies["cue_writer"]])


def _input():
    return json.loads((ROOT / "input.json").read_text(encoding="utf-8"))


def _records(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _records(item)
    elif isinstance(value, list):
        for item in value:
            yield from _records(item)


def test_studio_card_and_host_preview_survive_restart(tmp_path):
    program = load_program(ROOT / "studio_bridge.kos")
    card = run(program, "studio_specialists", tmp_path / "catalog.trace")
    assert card["capability"]["id"] == "shot-cues/v1"
    assert card["preview_only"] and card["capability"]["access"] == "none"
    route = run(program, "studio_route_specialist", tmp_path / "route.trace",
                inputs={"a": {"text": card["example"]}})
    assert route["state"] == "ready" and {"task": route["task"]} == _input()
    model = _fixture()
    cold = run(program, "studio_preview_specialist", tmp_path / "cold.trace",
               inputs={"task": route["task"]}, lessons=Lessons(tmp_path / "book"),
               model_bindings={"cue_writer": model})
    assert len(model.requests) == 2
    assert cold["preview_only"] and cold["plan"] == {"state": "proposed", "contact": 3900, "cut": 7500, "answer": 9300}
    warm_trace = tmp_path / "warm.trace"
    warm = run(program, "studio_preview_specialist", warm_trace,
               inputs=_input(), lessons=Lessons(tmp_path / "book"))
    assert warm == cold and replay(warm_trace) == cold
    events = [json.loads(line) for line in warm_trace.read_text().splitlines()]
    model_returns = [r for r in _records(events) if r.get("event") == "model_return"]
    assert len(model_returns) == 1 and model_returns[0]["learned"]["how"] == "same"


def test_studio_rejects_unknown_workers_without_a_model_call(tmp_path):
    program = load_program(ROOT / "studio_bridge.kos")
    model = _fixture()
    inputs = _input()
    inputs["task"]["specialist"] = "not-registered"
    out = run(program, "studio_preview_specialist", tmp_path / "refused.trace",
              inputs=inputs, model_bindings={"cue_writer": model}, lessons=Lessons(tmp_path / "book"))
    assert out["plan"]["state"] == "unavailable" and out["preview_only"]
    assert not model.requests and not list(tmp_path.glob("book/lessons/*.json"))


def test_studio_rechecks_the_stored_answer_before_showing_it(tmp_path):
    program = load_program(ROOT / "studio_bridge.kos")
    book = tmp_path / "book"
    run(program, "studio_preview_specialist", tmp_path / "cold.trace", inputs=_input(),
        lessons=Lessons(book), model_bindings={"cue_writer": _fixture()})
    path, = book.glob("lessons/*.json")
    records = json.loads(path.read_text())
    records[0]["answer"]["answer"] = 99999
    path.write_text(json.dumps(records))
    out = run(program, "studio_preview_specialist", tmp_path / "refused.trace",
              inputs=_input(), lessons=Lessons(book))
    assert out["plan"]["state"] == "unavailable" and out["preview_only"]
