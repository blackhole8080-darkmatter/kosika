"""The chalkboard fidelity sheet (tools/chalk-fidelity.py, phase C0).

Each check is tried on a hand-made SVG whose answer is known in advance,
then once on a real drawing in each engine.

    py -3.12 -m pytest -q tests -k chalkfidelity
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("chalk_fidelity", ROOT / "tools" / "chalk-fidelity.py")
cf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cf)

# The frozen unseen structures, as data (line endings do not matter).
FROZEN = "407eda97"


def structure(shape="flow", parts=None, links=None, steps=None, **more):
    parts = parts if parts is not None else [{"id": "a", "label": "Alpha", "note": ""}, {"id": "b", "label": "Beta", "note": ""}]
    return {"title": "t", "summary": "s", "shape": shape, "figure": "", "photo": "", "parts": parts,
            "links": links if links is not None else [{"from": "a", "to": "b", "label": "go"}],
            "steps": steps if steps is not None else [], **more}


def box(pid, x, y, w=120, h=60, words=None):
    words = words if words is not None else pid.title()
    return (f'<g data-node="{pid}"><rect x="{x}" y="{y}" width="{w}" height="{h}"/>'
            f'<text x="{x + w / 2}" y="{y + h / 2}" font-size="17" text-anchor="middle">{words}</text></g>')


def picture(inner, w=800, h=400):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{inner}</svg>'


GOOD = picture(box("a", 100, 100, words="Alpha") + box("b", 400, 100, words="Beta")
               + '<line x1="224" y1="130" x2="393" y2="130" marker-end="url(#m)"/>'
               + '<text x="308" y="121" font-size="12.5" text-anchor="middle">go</text>')


def test_a_faithful_flow_scores_full_marks():
    got = cf.check(structure(), GOOD, "flow")
    assert got["scores"] == {"words": 1.0, "apart": 1.0, "frame": 1.0, "form": 1.0}
    assert got["passes"] and got["fidelity"] == 100.0


def test_a_sentence_that_is_not_written_is_missing():
    s = structure(steps=[{"text": "Alpha hands over to Beta.", "parts": ["a"]}])
    got = cf.check(s, GOOD, "flow")
    assert got["missing"] == ["sentence 'Alpha hands over to Beta.'"]
    assert got["scores"]["words"] == pytest.approx(4 / 5, abs=1e-3)


def test_a_link_with_no_arrow_between_its_boxes_is_missing():
    no_arrow = GOOD.replace('marker-end="url(#m)"', "")
    got = cf.check(structure(), no_arrow, "flow")
    assert "link a -> b" in got["missing"]


def test_boxes_on_top_of_each_other_are_not_apart():
    stacked = picture(box("a", 100, 100, words="Alpha") + box("b", 150, 120, words="Beta"))
    got = cf.check(structure(links=[]), stacked, "flow")
    assert got["overlapping"] and got["scores"]["apart"] < 1


def test_words_hidden_under_a_box_are_not_apart():
    hidden = GOOD.replace('<text x="308" y="121"', '<text x="160" y="125"')
    got = cf.check(structure(), hidden, "flow")
    assert any("under box a" in o for o in got["overlapping"])


def test_an_arrow_through_another_box_is_not_apart():
    three = picture(box("a", 20, 100, words="Alpha") + box("m", 300, 100, words="Mid") + box("b", 600, 100, words="Beta")
                    + '<line x1="144" y1="130" x2="593" y2="130" marker-end="url(#m)"/>')
    s = structure(parts=[{"id": "a", "label": "Alpha"}, {"id": "m", "label": "Mid"}, {"id": "b", "label": "Beta"}],
                  links=[{"from": "a", "to": "b", "label": ""}])
    got = cf.check(s, three, "flow")
    assert "an arrow runs through m" in got["overlapping"]


def test_words_wider_than_their_box_leave_the_frame():
    wide = GOOD.replace(">Alpha<", ">Alpha and a great many more words<")
    s = structure(parts=[{"id": "a", "label": "Alpha and a great many more words"}, {"id": "b", "label": "Beta"}])
    got = cf.check(s, wide, "flow")
    assert any("wider than its box" in o for o in got["outside"])
    assert got["scores"]["frame"] < 1


def test_a_shape_drawn_in_another_form_fails_form():
    assert cf.check(structure(shape="timeline"), GOOD, "flow")["scores"]["form"] == 0.0
    assert cf.check(structure(shape="cycle"), GOOD, "loop")["scores"]["form"] == 1.0
    assert cf.check(structure(shape="hub"), GOOD, "loop")["scores"]["form"] == 0.0


def test_path_arrows_are_read_from_their_ends():
    assert cf.path_points("M10,20 V80 H200 V30") == [(10, 20), (10, 80), (200, 80), (200, 30)]


# ---------------------------------------------------------------- the data files


def test_the_smoke_set_is_every_kind_designs_draws():
    smoke = json.loads((ROOT / "designs" / "sheets" / "chalk-smoke.json").read_text(encoding="utf-8"))["asks"]
    assert [a["structure"]["shape"] for a in smoke] == ["flow", "cycle", "layers", "hub", "nested", "tree", "mindmap", "graph",
                                                       "timeline", "compare", "sketch", "sequence", "orbit", "containers"]


def test_the_unseen_set_is_frozen():
    data = json.loads((ROOT / "designs" / "sheets" / "chalk-unseen.json").read_text(encoding="utf-8"))
    assert len(data["asks"]) == 6
    digest = hashlib.sha256(json.dumps(data["asks"], sort_keys=True).encode()).hexdigest()
    assert digest.startswith(FROZEN), "chalk-unseen.json is frozen: never edit it"


# ---------------------------------------------------------------- real drawings


# One engine run draws all 20 structures: a process each would be slow on
# Windows, where every new process and temp file is scanned.
def test_every_structure_is_a_valid_diagram():
    asks = cf.load(cf.FILES)
    for ask, drawn in zip(asks, cf.lines_of([a["structure"] for a in asks])):
        assert drawn["problems"] == [] or ask["structure"]["shape"] == "sketch", (ask["id"], drawn["problems"])


def test_one_run_draws_what_a_run_each_draws():
    ask = cf.load(cf.FILES)[-1]
    assert cf.lines_of([ask["structure"]]) == [cf.line_of(ask["structure"])]


def test_both_engines_draw_the_same_lines(tmp_path):
    from kosika.engines import native_binary

    go = native_binary()
    if go is None:
        pytest.skip("the Go engine is not built and cannot be built here")
    structures = [a["structure"] for a in cf.load(cf.FILES)]
    assert cf.lines_of(structures, "python") == cf.lines_of(structures, str(go))


def test_results_are_never_overwritten(tmp_path, capsys):
    (tmp_path / "chalk-x.json").write_text("{}", encoding="utf-8")
    assert cf.main(["--label", "x", "--no-shots", "--out", str(tmp_path)]) == 2
    assert (tmp_path / "chalk-x.json").read_text(encoding="utf-8") == "{}"
