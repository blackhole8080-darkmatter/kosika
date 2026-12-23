"""Outside timing checks: count occupied millisecond slots, not the generator's formulas."""
from pathlib import Path
from random import Random

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples" / "brain_v2.kos"


def test_generated_scene_pairs_obey_independent_timeline_occupancy_check():
    engine = load_program(ROOT)
    rng = Random(8080)
    cases = [(4500, "quiet"), (4500, "urgent"), (18000, "quiet"), (18000, "urgent")]
    cases += [(rng.randint(4500, 18000), rng.choice(("quiet", "urgent"))) for _ in range(44)]
    for i, (duration, mood) in enumerate(cases):
        who, goal = f"subject {i}", f"find token {i}"
        response = run(engine, "use_creativity", None, inputs={"a": {
            "id": "kosika.brain.creativity/v1", "brief": {
                "subject": who, "goal": goal, "mood": mood, "duration_ms": duration}}})
        assert response["source"] == "computed"
        plans = response["outcome"]["plans"]
        assert response["outcome"]["state"] == "ready" and len(plans) == 2
        assert {tuple(beat["view"] for beat in plan["beats"]) for plan in plans} == {
            ("wide", "close", "reveal"), ("close", "wide", "reveal")}
        for plan in plans:
            claimed = set()
            for beat in plan["beats"]:
                slots = set(range(beat["start_ms"], beat["end_ms"]))
                assert len(slots) >= 750 and claimed.isdisjoint(slots)
                assert who in beat["direction"]
                claimed |= slots
            assert claimed == set(range(duration)), (i, mood, duration)
            assert any(goal in beat["direction"] for beat in plan["beats"])
