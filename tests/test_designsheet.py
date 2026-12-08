"""The Designs test sheet (tools/design-sheet.py) and its scores (tools/design_scores.py).

Each score is tried on a hand-made SVG whose answer is known in advance.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import importlib.util  # noqa: E402

import design_scores as ds  # noqa: E402

_spec = importlib.util.spec_from_file_location("design_sheet", ROOT / "tools" / "design-sheet.py")
sheet = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sheet)


def svg(inner: str, w: int = 960, h: int = 600) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="#000000"/>{inner}</svg>'


# ---------------------------------------------------------------- colour


def test_contrast_is_the_wcag_ratio():
    assert ds.contrast((0, 0, 0, 1), (1, 1, 1, 1)) == pytest.approx(21.0)
    assert ds.contrast((1, 1, 1, 1), (1, 1, 1, 1)) == pytest.approx(1.0)
    # #777777 on white is the well-known 4.48:1
    grey = ds.parse_colour("#777777")
    assert ds.contrast(grey, (1, 1, 1, 1)) == pytest.approx(4.48, abs=0.01)


def test_colours_read_vars_and_colour_mix():
    vars_ = {"--ink": "#ffffff", "--bg": "#000000"}
    assert ds.parse_colour("var(--ink)", vars_) == (1, 1, 1, 1)
    half = ds.parse_colour("color-mix(in srgb, var(--ink) 50%, var(--bg))", vars_)
    assert half[0] == pytest.approx(0.5)
    assert ds.parse_colour("color-mix(in srgb,#ffffff 25%,transparent)")[3] == pytest.approx(0.25)
    assert ds.parse_colour("none") is None


def test_layer_contrast_of_white_on_black_and_faint_grey():
    clear = ds.score_contrast(ds.lay_out(svg('<circle cx="480" cy="300" r="100" fill="#ffffff"/>')))
    assert clear["layer_median"] == pytest.approx(21.0, abs=0.01)
    faint = ds.score_contrast(ds.lay_out(svg('<circle cx="480" cy="300" r="100" fill="#111111"/>')))
    assert faint["layer_median"] < 1.5 and faint["layer_faint_share"] == 1.0


def test_text_contrast_is_measured_against_what_is_behind_it():
    s = ds.score_contrast(ds.lay_out(svg('<text x="100" y="100" font-size="40" fill="#777777">Kosika</text>')))
    # #777777 on black: (0.184+0.05)/(0+0.05)
    assert s["text_min"] == pytest.approx(4.69, abs=0.02)


# ---------------------------------------------------------------- hues


def test_hues_count_families_of_colour():
    two = ds.score_hues(ds.lay_out(svg('<rect x="0" y="0" width="480" height="300" fill="#ff0000"/><rect x="480" y="300" width="480" height="300" fill="#0000ff"/>')))
    assert two["distinct"] == 2
    one = ds.score_hues(ds.lay_out(svg('<rect x="0" y="0" width="480" height="300" fill="#ff0000"/><rect x="480" y="300" width="480" height="300" fill="#ee1010"/>')))
    assert one["distinct"] == 1
    # black, white and grey marks are one family between them
    grey = ds.score_hues(ds.lay_out(svg('<rect x="0" y="0" width="480" height="300" fill="#ffffff"/><rect x="480" y="300" width="480" height="300" fill="#888888"/>')))
    assert grey["distinct"] == 1


def test_a_hue_too_small_to_see_is_not_counted():
    s = ds.score_hues(ds.lay_out(svg('<rect x="0" y="0" width="960" height="500" fill="#ff0000"/><circle cx="30" cy="560" r="5" fill="#0000ff"/>')))
    assert s["distinct"] == 1


# ---------------------------------------------------------------- empty space


def test_empty_share_of_half_a_frame():
    s = ds.score_empty(ds.lay_out(svg('<rect x="0" y="0" width="480" height="600" fill="#ffffff"/>')))
    assert s["empty_share"] == pytest.approx(0.5)
    nothing = ds.score_empty(ds.lay_out(svg("")))
    assert nothing["empty_share"] == 1.0


def test_a_full_frame_rect_is_the_ground_not_a_mark():
    laid = ds.lay_out(svg('<rect width="960" height="600" fill="#203040"/>'))
    assert laid.marks == [] and ds.score_empty(laid)["empty_share"] == 1.0
    assert laid.bg[2] == pytest.approx(0x40 / 255)


# ---------------------------------------------------------------- focal point


def test_focal_point_on_a_thirds_crossing():
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="3" fill="#333333"/>' for x in (100, 500, 860) for y in (80, 520))
    s = ds.score_focal(ds.lay_out(svg(f'<circle cx="320" cy="200" r="60" fill="#ffffff"/>{dots}')))
    assert s["exists"]
    assert s["centre"] == pytest.approx([1 / 3, 1 / 3], abs=0.03)
    assert s["to_thirds"] < 0.02


def test_no_focal_point_in_an_even_field():
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="12" fill="#ffffff"/>' for x in range(40, 960, 80) for y in range(50, 600, 100))
    assert not ds.score_focal(ds.lay_out(svg(dots)))["exists"]


def test_guides_are_thirds_and_golden_lines():
    g = ds.guide_points()
    assert (1 / 3, 1 / 3) in g["thirds"]
    assert g["golden"][0][0] == pytest.approx(0.382, abs=0.001)


# ---------------------------------------------------------------- balance


def test_balance_left_against_right():
    lop = ds.score_balance(ds.lay_out(svg('<circle cx="200" cy="300" r="80" fill="#ffffff"/>')))
    assert lop["left_right"] == pytest.approx(0.0)
    assert lop["top_bottom"] == pytest.approx(1.0, abs=0.05)
    even = ds.score_balance(ds.lay_out(svg('<circle cx="240" cy="300" r="80" fill="#ffffff"/><circle cx="720" cy="300" r="80" fill="#ffffff"/>')))
    assert even["left_right"] == pytest.approx(1.0, abs=0.02)


# ---------------------------------------------------------------- geometry


def test_transforms_move_marks():
    s = ds.score_balance(ds.lay_out(svg('<g transform="translate(600 0)"><circle cx="100" cy="300" r="60" fill="#fff"/></g>')))
    assert s["left_right"] == pytest.approx(0.0)


def test_paths_with_curves_and_arcs_are_read():
    subs = ds.path_points("M0 0 L10 0 C10 10 20 10 20 0 Q30 10 40 0 A5 5 0 0 1 50 0 Z")
    pts, closed = subs[0]
    assert closed and pts[-1] == (0, 0)
    assert any(abs(x - 50) < 1e-6 for x, _ in pts)


# ---------------------------------------------------------------- repetition and total


def test_the_same_piece_twice_is_a_repeat_and_different_ones_are_not():
    a = ds.score_svg(svg('<circle cx="320" cy="200" r="60" fill="#ff8800"/>'))
    b = ds.score_svg(svg('<circle cx="320" cy="200" r="60" fill="#ff8800"/>'))
    c = ds.score_svg(svg('<path d="M0 500 L960 100" stroke="#2266ff" stroke-width="6" fill="none"/>'))
    assert ds.similarity(a["fingerprint"], b["fingerprint"]) == 1.0
    assert ds.similarity(a["fingerprint"], c["fingerprint"]) < ds.REPEAT_AT
    sheet_ = ds.score_sheet({"a": a, "b": b, "c": c})
    assert sheet_["a"]["repeat"]["is_repeat"] and not sheet_["c"]["repeat"]["is_repeat"]
    assert 0 <= sheet_["c"]["total"]["points"] <= 100


# ---------------------------------------------------------------- the sheet


def test_every_ask_has_a_recipe_and_ids_are_unique():
    asks = sheet.load_asks(sheet.DEFAULT_SHEETS)
    assert len(asks) == 12
    assert len({a["id"] for a in asks}) == 12
    for a in asks:
        assert a["maker"] in sheet.MAKERS and a["recipe"]


def _two_asks(tmp_path: Path) -> Path:
    asks = json.loads((sheet.SHEETS / "phase0-seen.json").read_text(encoding="utf-8"))["asks"]
    f = tmp_path / "asks.json"
    f.write_text(json.dumps({"asks": [asks[0], asks[5]]}), encoding="utf-8")
    return f


def test_the_same_recipe_gives_the_same_svg_twice(tmp_path):
    ask = sheet.load_asks(sheet.DEFAULT_SHEETS)[1]
    one = sheet.svg_of(sheet.render(ask, tmp_path)["page"])
    two = sheet.svg_of(sheet.render(ask, tmp_path)["page"])
    assert one == two


def test_both_engines_draw_the_same_svg(tmp_path):
    native = ROOT / ("kosika-native.exe" if os.name == "nt" else "kosika-native")
    if not native.exists():
        pytest.skip("kosika-native is not built here")
    for ask in sheet.load_asks(sheet.DEFAULT_SHEETS)[:6]:
        py = sheet.svg_of(sheet.render(ask, tmp_path)["page"])
        go = sheet.svg_of(sheet.render(ask, tmp_path, str(native))["page"])
        assert py == go, ask["id"]


def test_the_sheet_script_runs_with_only_the_repository(tmp_path):
    """Run as a person would, from the repository, with nothing but the
    standard library and the repository on the path; no pictures."""
    out = tmp_path / "out"
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(ROOT), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
    p = subprocess.run(
        [sys.executable, "-I", str(ROOT / "tools" / "design-sheet.py"), "--label", "t", "--no-shots", "--out", str(out), "--sheet", str(_two_asks(tmp_path))],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=300,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    scores = json.loads((out / "scores-t.json").read_text(encoding="utf-8"))
    assert set(scores["pieces"]) == {"b1-bloom", "b6-forms"}
    for piece in scores["pieces"].values():
        assert piece["problems"] == []
        assert 0 <= piece["scores"]["total"]["points"] <= 100
    ratings = json.loads((out / "ratings-t.json").read_text(encoding="utf-8"))
    assert set(ratings["ratings"].values()) == {None}
    assert (out / "t" / "b1-bloom.svg").exists() and (out / "t" / "blind-key.json").exists()


def test_ratings_are_never_overwritten(tmp_path):
    f = _two_asks(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "ratings-t.json").write_text('{"ratings": {"A": 4}}', encoding="utf-8")
    sheet.make_sheet("t", [f], "python", False, out)
    assert json.loads((out / "ratings-t.json").read_text(encoding="utf-8")) == {"ratings": {"A": 4}}


@pytest.mark.skipif(sheet.find_chrome() is None or shutil.which("git") is None, reason="needs Chrome or Edge")
def test_pictures_are_made_when_a_browser_is_here(tmp_path):
    out = tmp_path / "out"
    sheet.make_sheet("t", [_two_asks(tmp_path)], "python", True, out)
    assert (out / "t" / "b1-bloom.png").stat().st_size > 10_000
    assert (out / "t" / "contact.png").exists() and (out / "t" / "blind.png").exists()
