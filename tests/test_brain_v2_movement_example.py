"""Movement oracle: enumerate a small reachable-state graph, don't trust the planner."""
import json
from itertools import pairwise, product
from pathlib import Path

from kosika.runtime import run
from kosika.modules import load_program

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "examples/brain_v2.kos"
CORE = ROOT / "examples/brain_core_door.kos"
DEMO = ROOT / "examples/brain_v2/movement"
ID = "kosika.brain.movement/v1"


def test_oracle_checks_reachability_and_every_frame():
    brain = load_program(SKILL)
    for start, end, ticks, cap in product(range(-3, 5), range(-3, 5), (1, 2, 3), (1, 2, 3)):
        a = {"joint": "left_elbow", "start_deg": start, "end_deg": end,
             "min_deg": -3, "max_deg": 4, "max_deg_per_frame": cap, "intervals": ticks}
        direction = 1 if end >= start else -1
        allowed = range(min(start, end), max(start, end) + 1)
        # Propagate all reachable integer poses rather than applying a closed form.
        reachable = {start}
        for _ in range(ticks):
            reachable = {q for p in reachable for q in allowed if 0 <= (q - p) * direction <= cap}
        result = run(brain, "use_movement", None, inputs={"a": {"id": ID, "task": a}})
        out = result["outcome"]
        if end not in reachable:
            assert result["source"] == "not_run" and out["state"] == "impossible" and out["frames"] == []
            continue
        assert result["source"] == "computed" and out["state"] == "checked"
        angles = [frame["angle_deg"] for frame in out["frames"]]
        assert [f["index"] for f in out["frames"]] == list(range(ticks + 1))
        assert angles[0] == start and angles[-1] == end and all(p in allowed for p in angles)
        steps = [(q - p) * direction for p, q in pairwise(angles)]
        assert min(steps) >= 0 and max(steps) <= cap and max(steps) - min(steps) <= 1
        assert out["peak_deg_per_frame"] == max(steps)


def test_core_wraps_exact_movement_and_leaves_existing_inputs_alone():
    brain, core = map(load_program, (SKILL, CORE))
    for name in ("held-out", "impossible", "reverse", "out-of-range"):
        inputs = json.loads((DEMO / (name + ".json")).read_text())
        envelope = json.loads((DEMO / ("core-" + name + ".json")).read_text())
        direct = run(brain, "use_movement", None, inputs=inputs)
        wrapped = run(core, "brain_core_v2", None, inputs=envelope)
        assert direct["outcome"]["state"] == wrapped["state"]
        step, = wrapped["steps"]
        assert step["result"]["receipt"] == direct
        assert step["check_status"] == ("checked" if name in {"held-out", "reverse"} else "no_checked_answer")
    for name in ("held-out", "compose", "touching", "wrong-order", "ambiguous"):
        old = json.loads((CORE.with_suffix("") / (name + ".json")).read_text())
        wrapped = run(core, "brain_core_v2", None, inputs={"q": {"legacy": old["q"], "extension": None}})
        assert run(core, "brain_core", None, inputs=old) == wrapped
        two = {"q": {"legacy": old["q"], "extension": envelope["q"]["extension"]}}
        refused = run(core, "brain_core_v2", None, inputs=two)
        assert refused["state"] == "ambiguous" and refused["steps"] == []
