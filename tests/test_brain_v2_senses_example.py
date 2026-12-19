"""Independent reference: sorted samples, statistics.mean, exact Fraction."""
import json
from fractions import Fraction
from itertools import product
from pathlib import Path
from statistics import mean

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples"
DEMO = ROOT / "brain_v2/senses"


def read(path):
    return json.loads(path.read_text())


def test_exact_senses_thresholds_and_extrema_against_reference():
    brain = load_program(ROOT / "brain_v2.kos")
    base = read(DEMO / "held-out.json")
    task = base["a"]["task"]
    cases = product((0, 39, 40, 41, 59, 60, 61, 800), repeat=3)
    counts = {"below": 0, "within": 0, "above": 0}
    for values in cases:
        task["samples"] = [{"offset_ms": i * task["period_ms"], "lux": lux} for i, lux in enumerate(values)]
        got = run(brain, "use_senses", None, inputs=base)
        assert got["source"] == "computed" and got["outcome"]["state"] == "checked"
        r = got["outcome"]["reading"]
        sorted_values = sorted(values)
        m = mean(map(Fraction, sorted_values))
        band = "within" if task["low"] <= m <= task["high"] else ("below" if m < task["low"] else "above")
        counts[band] += 1
        assert r["band"] == band
        assert r["mean_denominator"] == len(values)
        assert Fraction(r["mean_numerator"], r["mean_denominator"]) == m
        assert (r["min_lux"], r["max_lux"]) == (sorted_values[0], sorted_values[-1])
    assert sum(counts.values()) == 512 and all(counts.values())


def test_whole_window_is_rejected_without_partial_output():
    brain = load_program(ROOT / "brain_v2.kos")
    ask = read(DEMO / "held-out.json")["a"]
    task = ask["task"]
    for edits, state in (
        ({"period_ms": 0}, "invalid_input"), ({"period_ms": 2.5}, "invalid_input"),
        ({"calibration_min": 800}, "invalid_input"), ({"low": 61}, "invalid_input"),
        ({"samples": []}, "invalid_input"), ({"samples": task["samples"] * 17}, "invalid_input"),
        ({"samples": [{"offset_ms": 0, "lux": -1}, task["samples"][1]]}, "out_of_calibration"),
        ({"samples": [task["samples"][0], {"offset_ms": 100, "lux": 42.5}]}, "out_of_calibration"),
        ({"samples": [task["samples"][0], task["samples"][0]]}, "irregular_timing"),
        ({"samples": list(reversed(task["samples"]))}, "irregular_timing"),
    ):
        got = run(brain, "use_senses", None, inputs={"a": {**ask, "task": {**task, **edits}}})
        assert got["source"] == "not_run" and got["outcome"]["state"] == state and got["outcome"]["reading"] is None


def test_core_wraps_direct_senses_receipts_and_refuses_wrong_typed_skill():
    brain = load_program(ROOT / "brain_v2.kos")
    core = load_program(ROOT / "brain_core_door.kos")
    for name, state in {"held-out": "checked", "out-of-calibration": "out_of_calibration", "irregular": "irregular_timing", "wrong-unit": "invalid_input"}.items():
        direct = run(brain, "use_senses", None, inputs=read(DEMO / f"{name}.json"))
        envelope = read(DEMO / f"core-{name}.json")
        wrapped = run(core, "brain_core_v2", None, inputs=envelope)
        assert wrapped["state"] == direct["outcome"]["state"] == state
        step, = wrapped["steps"]
        assert step["result"]["receipt"] == direct
        assert step["check_status"] == ("checked" if state == "checked" else "no_checked_answer")
        envelope["q"]["extension"]["request"]["id"] = "kosika.brain.movement/v1"
        refused = run(core, "brain_core_v2", None, inputs=envelope)
        assert refused["state"] == "unsupported" and refused["steps"] == []
