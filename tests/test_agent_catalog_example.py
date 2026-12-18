"""The installed catalog's Python host bindings, not an app installation."""
from __future__ import annotations

import json
from pathlib import Path

from kosika.lessons import Lessons
from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.modules import load_program
from kosika.runtime import run

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_catalog_only_uses_explicit_installations():
    program = load_program(EXAMPLES / "agent_catalog.kos")
    out = run(program, "discover_agents", None, inputs={"q": {"id": "", "topic": "film"}})
    cards = {row["capability"]["id"]: row for row in out["cards"]}
    assert set(cards) == {"example.shot-cues/v1", "example.cue-window/v1"}
    assert cards["example.cue-window/v1"]["entry"] == "use_cue_window"
    assert cards["example.shot-cues/v1"]["input"] == "InstalledCueAsk"
    assert run(program, "discover_agents", None,
               inputs={"q": {"id": "example.shot-cues/v2", "topic": ""}}) == {"cards": []}


def test_shot_cues_exact_lesson_does_not_cross_project_stores(tmp_path):
    raw = json.loads((EXAMPLES / "superagent_cues" / "input.json").read_text())
    fixtures = json.loads((EXAMPLES / "superagent_cues" / "responses.json").read_text())
    replies = [ModelResponse(content=json.dumps(r)) for r in fixtures["cue_writer"]]
    provider = ScriptedModelProvider(replies)
    program = load_program(EXAMPLES / "agent_catalog.kos")
    task = raw["task"]
    inputs = {"a": {"id": "example.shot-cues/v1", "brief": task["brief"], "duration_ms": task["duration_ms"]}}
    first, second = (tmp_path / project / "shot-cues-v1" for project in ("film-a", "film-b"))

    def invoke(store, model=None, request=inputs):
        return run(program, "use_shot_cues", None, inputs=request, lessons=Lessons(store),
                   model_bindings={"cue_writer": model} if model is not None else None)

    assert invoke(first, provider, {"a": {**inputs["a"], "id": "example.shot-cues/v2"}})["state"] == "unavailable"
    assert not provider.requests
    cold = invoke(first, provider)
    assert cold == {"state": "proposed", "contact": 3900, "cut": 7500, "answer": 9300}
    assert len(provider.requests) == 2 and list(first.glob("lessons/*.json"))
    assert invoke(first) == cold
    assert invoke(second)["state"] == "unavailable"
    assert not list(second.glob("lessons/*.json"))
