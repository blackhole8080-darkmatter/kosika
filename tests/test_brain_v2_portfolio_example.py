"""Independent ranking oracle: sample a shot in each millisecond slot, then score it."""
import json
from pathlib import Path
from random import Random

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples"


def test_portfolios_and_reported_tradeoffs_agree_with_the_rasterized_timeline():
    engine = load_program(ROOT / "brain_v2.kos")
    rng = Random(664)
    metrics = {"early_place": "wide", "early_person": "close", "early_outcome": "reveal", "few_cuts": None}
    samples = [(4500, "urgent"), (18000, "quiet")]
    samples += [(rng.randint(4500, 18000), rng.choice(("quiet", "urgent"))) for _ in range(14)]
    for duration, mood in samples:
        prior = None
        for criterion, view in metrics.items():
            result = run(engine, "use_portfolio", None, inputs={"a": {"id": "kosika.brain.portfolio/v1",
                "task": {"brief": {"subject": "a runner", "goal": "open the studio", "mood": mood,
                                   "duration_ms": duration}, "criterion": criterion}}})["outcome"]
            assert result["state"] == "ranked" and result["criterion"] == criterion
            plans = result["ranked"]
            assert len(plans) == 3
            shapes, expected, unchanged = set(), {}, {}
            for plan in plans:
                cells = [None] * duration
                for beat in plan["beats"]:
                    first, last = beat["start_ms"], beat["end_ms"]
                    assert 0 <= first < last <= duration and last - first >= 750
                    assert not any(cells[first:last])
                    cells[first:last] = [beat["view"]] * (last - first)
                assert None not in cells
                order = tuple(name for i, name in enumerate(cells) if i == 0 or name != cells[i-1])
                assert len(order) == 3 and set(order) == {"wide", "close", "reveal"}
                shapes.add(order)
                assert plan["signature"] == ">".join(order)
                assert (plan["place_ms"], plan["person_ms"], plan["outcome_ms"], plan["cuts"]) == (
                    cells.index("wide"), cells.index("close"), cells.index("reveal"), len(order)-1)
                expected[plan["approach"]] = cells.index(view) if view else len(order)-1
                unchanged[plan["approach"]] = plan["beats"]
                assert plan["score"] == expected[plan["approach"]]
            assert len(shapes) == 3
            assert [row["score"] for row in plans] == sorted(expected.values())
            assert set(result["top"]) == {name for name, value in expected.items() if value == min(expected.values())}
            if prior is not None:
                assert prior == unchanged  # the score never regenerates a better-looking candidate
            prior = unchanged


def test_bad_criterion_and_uninstalled_version_leave_no_plans():
    engine = load_program(ROOT / "brain_v2.kos")
    for name, expected in [("invalid", "invalid_input"), ("stale", "unavailable")]:
        inputs = json.loads((ROOT / "brain_v2" / "portfolio" / f"{name}.json").read_text())
        result = run(engine, "use_portfolio", None, inputs=inputs)
        assert result["source"] == "not_run" and result["outcome"]["state"] == expected
        assert result["outcome"]["ranked"] == [] and result["outcome"]["top"] == []
