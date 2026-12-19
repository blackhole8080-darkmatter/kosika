"""Oracle: compare every wrapped receipt to the existing direct skill entry."""
import importlib.util
import json
from fractions import Fraction
from itertools import product
from pathlib import Path

from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples"
CORE = ROOT / "brain_core_door.kos"
DEMO = ROOT / "brain_core_door"
EXISTING = [
    ("logic", "use_logic", "plan.json", "problem"),
    ("vision", "use_vision", "vision/overlap.json", "pair"),
    ("creativity", "use_creativity", "creativity/held-out.json", "brief"),
    ("learning", "use_learning", "learning/question.json", "problem"),
    ("medic", "use_test_medic", "medic/held-out.json", "report"),
    ("maths", "use_maths", "maths/held-out.json", "equation"),
    ("portfolio", "use_portfolio", "portfolio/held-out.json", "task"),
    ("language", "use_language", "language/held-out.json", "task"),
]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_core_preserves_every_direct_typed_receipt():
    direct, door = load_program(ROOT / "brain_v2.kos"), load_program(CORE)
    for role, name, filename, key in EXISTING:
        inputs = read(ROOT / "brain_v2" / filename)
        ask = inputs["a"]
        request = {**dict.fromkeys(r[0] for r in EXISTING), role: ask[key], "ids": [ask["id"]]}
        def binding():
            if role != "learning":
                return None
            return {"study_writer": ScriptedModelProvider([ModelResponse(content='{"total":41}'),
                                                             ModelResponse(content='{"total":42}')])}
        expected = run(direct, name, None, inputs=inputs, model_bindings=binding())
        envelope = run(door, "brain_core", None, inputs={"q": {"single": request, "plan": None}}, model_bindings=binding())
        assert envelope["route"] == "single"
        got, = envelope["steps"]
        assert got["selected"] == ask["id"] and got["why"] == "Exact installed ID and matching typed payload."
        assert got["result"] == {"$case": f"core_{role}_result", "receipt": expected}
        assert got["check_status"] == ("evidence_only" if role == "medic" else "checked")
        assert got["source"] == expected["source"] and got["state"] == expected["outcome"]["state"]


def test_core_refuses_ambiguous_missing_and_unsupported_before_dispatch():
    program = load_program(CORE)
    for name, expected in [("ambiguous", "ambiguous"), ("ambiguous-payload", "ambiguous"),
                           ("mismatch", "payload_mismatch"), ("stale", "unsupported"), ("missing", "missing_selection")]:
        events = []
        out = run(program, "brain_core", None, inputs=read(DEMO / f"{name}.json"),
                  on_event=lambda event, _depth: events.append(event))
        got, = out["steps"]
        assert got["state"] == expected and not got["selected"] and got["source"] == "not_run"
        assert got["result"] == {"$case": "core_no_result"}
        assert not any(e["event"] == "model_call" for e in events)
        assert not any(e.get("workflow", "").startswith("core_call_") for e in events)


def test_host_provenance_and_lesson_store_are_not_set_by_the_request(tmp_path):
    spec = importlib.util.spec_from_file_location("core_demo", DEMO / "run_core.py")
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    request = read(DEMO / "learning.json")
    assert host.run_core(request, demo_fixture=True)["steps"][0]["source"] == "fixture"
    assert host.run_core(request)["steps"][0]["source"] == "no_checked_answer"
    a, b = tmp_path / "project-a", tmp_path / "project-b"
    first, = host.run_core(request, project_root=a, demo_fixture=True)["steps"]
    repeat, = host.run_core(request, project_root=a)["steps"]
    other, = host.run_core(request, project_root=b)["steps"]
    assert first["source"] == "fixture" and repeat["source"] == "verified_recall"
    assert first["result"] == repeat["result"] and first["check_status"] == repeat["check_status"] == "checked"
    assert other["source"] == "no_checked_answer" and not list(b.glob("**/lessons/*.json"))



def test_two_skill_handoff_matches_an_independent_cell_count_and_fraction():
    program = load_program(CORE)
    for offset, width in product(range(0, 9), (2, 3, 7)):
        a = {"left": 0, "top": 0, "right": 8, "bottom": 8}
        b = {"left": offset, "top": 1, "right": offset + 6, "bottom": 5}
        cells = lambda box: set(product(range(box["left"], box["right"]), range(box["top"], box["bottom"])))
        overlap = len(cells(a) & cells(b))
        plan = {"intent": "area_to_strip_height", "ids": [], "boxes": {"a": a, "b": b}, "strip_width": width}
        result = run(program, "brain_core", None, inputs={"q": {"single": None, "plan": plan}})
        vision = result["steps"][0]
        assert vision["selected"] == "kosika.brain.vision/v1"
        assert vision["result"]["receipt"]["outcome"]["overlap_area"] == overlap
        if not overlap:
            assert result["state"] == "stopped" and len(result["steps"]) == 1 and "Maths did not run" in result["summary"]
        else:
            assert result["state"] == "completed" and len(result["steps"]) == 2
            maths = result["steps"][1]
            solution = maths["result"]["receipt"]["outcome"]["solution"]
            assert maths["selected"] == "kosika.brain.maths/v1" and maths["check_status"] == "checked"
            assert Fraction(solution["numerator"], solution["denominator"]) == Fraction(overlap, width)


def test_out_of_range_handoff_and_wrong_plan_order_do_not_run_maths():
    program = load_program(CORE)
    large = read(DEMO / "compose.json")
    large["q"]["plan"]["boxes"]["a"] = large["q"]["plan"]["boxes"]["b"] = {
        "left": 0, "top": 0, "right": 150, "bottom": 150}
    stopped = run(program, "brain_core", None, inputs=large)
    assert stopped["state"] == "stopped" and len(stopped["steps"]) == 1
    wrong = run(program, "brain_core", None, inputs=read(DEMO / "wrong-order.json"))
    assert wrong["state"] == "unsupported_sequence" and not wrong["steps"]
