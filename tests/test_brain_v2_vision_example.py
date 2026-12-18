"""Compare edge arithmetic to sets of unit squares, not another interval formula."""
from itertools import product
from pathlib import Path
from random import Random

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples" / "brain_v2.kos"


def _grid(box, closed=False):
    return set(product(range(box["left"], box["right"] + closed),
                       range(box["top"], box["bottom"] + closed)))


def test_box_reports_agree_with_independent_grid_sets():
    rng = Random(948)
    program = load_program(ROOT)

    def sample():
        left, right = sorted(rng.sample(range(10), 2))
        top, bottom = sorted(rng.sample(range(10), 2))
        return {"left": left, "top": top, "right": right, "bottom": bottom}

    states = set()
    for i in range(90):
        a, b = sample(), sample()
        shared = _grid(a) & _grid(b)
        shared_boundary = _grid(a, closed=True) & _grid(b, closed=True)
        expected = "overlap" if shared else "touching" if shared_boundary else "separate"
        for first, second in ((a, b), (b, a)):
            result = run(program, "use_vision", None, inputs={"a": {
                "id": "kosika.brain.vision/v1", "pair": {"a": first, "b": second}}})
            report = result["outcome"]
            assert result["source"] == "computed"
            assert report["state"] == expected, (i, a, b)
            assert report["overlap_area"] == len(shared)
            assert report["union_area"] == len(_grid(a) | _grid(b))
            for axis, key in enumerate(("overlap_width", "overlap_height")):
                extent = max(0, len({p[axis] for p in shared_boundary}) - 1)
                assert report[key] == extent
            states.add(expected)
    assert states == {"overlap", "touching", "separate"}
