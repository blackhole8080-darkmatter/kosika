"""The light that says an agent is working: its colour, its blend, its breathing."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from kosika import glow


def heartbeat(folder: Path, name: str, ago: float = 0.0) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{glow.name_of(name)}.json").write_text(
        json.dumps({"name": name, "at": time.time() - ago}), encoding="utf-8"
    )


def test_kosika_lights_in_kosikas_orange() -> None:
    assert glow.colour_for("Kosika") == (255, 122, 0)


def test_each_agent_has_its_own_colour_and_keeps_it() -> None:
    names = ["coder", "reviewer", "planner", "writer"]
    colours = [glow.colour_for(name) for name in names]

    assert len(set(colours)) == len(names)
    assert [glow.colour_for(name) for name in names] == colours


def test_two_working_agents_make_one_blended_colour_between_theirs() -> None:
    one, two = (255, 0, 0), (0, 0, 255)

    blended = glow.mix([one, two])

    assert blended == (128, 0, 128)


def test_the_agents_that_are_busiest_colour_the_edges_most(tmp_path: Path) -> None:
    heartbeat(tmp_path, "fresh", ago=0.0)
    heartbeat(tmp_path, "stale", ago=glow.FRESH - 0.2)

    agents = glow.working(where=tmp_path)

    assert [agent.name for agent in agents] == ["fresh", "stale"]
    assert agents[0].weight > agents[1].weight
    edges = glow.glow_colour(agents)
    fresh_colour = glow.colour_for("fresh")
    assert edges is not None
    assert glow.mix([fresh_colour], [1.0]) == fresh_colour
    assert edges != glow.mix([fresh_colour, glow.colour_for("stale")], [1, 1])


def test_an_agent_that_stopped_stops_lighting_the_screen(tmp_path: Path) -> None:
    heartbeat(tmp_path, "gone", ago=glow.FRESH + 1)

    assert glow.working(where=tmp_path) == []
    assert glow.glow_colour([]) is None


def test_a_crash_still_fades_out_because_nothing_says_goodbye(tmp_path: Path) -> None:
    heartbeat(tmp_path, "crashed", ago=glow.FRESH + 0.5)

    assert glow.working(where=tmp_path) == []


def test_one_bulb_for_each_agent_and_its_own_colour(tmp_path: Path) -> None:
    for name in ("coder", "reviewer", "planner"):
        heartbeat(tmp_path, name)

    agents = glow.working(where=tmp_path)

    assert len(glow.bulbs(agents)) == 3
    assert set(glow.bulbs(agents)) == {
        glow.colour_for(name) for name in ("coder", "reviewer", "planner")
    }


def test_the_light_breathes_between_dim_and_bright() -> None:
    seen = [glow.breath(step / 20) for step in range(200)]

    assert min(seen) == pytest.approx(glow.LOW, abs=0.02)
    assert max(seen) == pytest.approx(glow.HIGH, abs=0.02)
    assert max(seen) - min(seen) > 0.4
    assert glow.breath(0) == pytest.approx(glow.breath(glow.BREATH), abs=1e-6)


def test_a_new_agent_arriving_is_seen_as_a_change_not_a_flicker() -> None:
    one, two = (255, 122, 0), (0, 200, 255)

    assert glow.ease(one, two, 0.0) == one
    assert glow.ease(one, two, 1.0) == two
    middle = glow.ease(one, two, 0.5)
    assert middle[0] < 255 and middle[2] > 0
    assert glow.ease(one, two, 2.0) == two


def test_the_band_is_strongest_at_the_edge_and_gone_in_the_middle() -> None:
    assert glow.edge_alpha(0, 500, 1920, 1080) == 1.0
    assert glow.edge_alpha(1919, 500, 1920, 1080) == 1.0
    assert glow.edge_alpha(960, 540, 1920, 1080) == 0.0
    inside = glow.edge_alpha(glow.EDGE // 2, 500, 1920, 1080)
    assert 0.0 < inside < 1.0
    assert glow.edge_alpha(glow.EDGE, 500, 1920, 1080) == 0.0


def test_the_bitmap_is_see_through_in_the_middle_and_lit_at_the_edges() -> None:
    pixels, width, height = glow.paint(160, 120, (255, 122, 0), edge=20)

    def alpha(x: int, y: int) -> int:
        return pixels[(y * width + x) * 4 + 3]

    assert alpha(0, 60) == 255
    assert alpha(80, 60) == 0
    # Windows wants each colour already multiplied by its alpha.
    corner = pixels[0:4]
    assert corner[3] == 255
    assert corner[2] == 255  # red, full alpha
    assert corner[0] < corner[2]  # blue is the darkest of Kosika's orange


def test_every_pixel_is_premultiplied_so_nothing_fringes() -> None:
    pixels, width, height = glow.paint(120, 90, (0, 0, 255), edge=15)

    for spot in range(0, len(pixels), 4):
        alpha = pixels[spot + 3]
        assert pixels[spot] <= alpha
        assert pixels[spot + 1] <= alpha
        assert pixels[spot + 2] <= alpha
    assert width == 120 and height == 90


def test_each_agent_gets_a_bulb_at_the_far_end() -> None:
    one = glow.paint(200, 140, (255, 122, 0), [(0, 0, 255)], edge=10)[0]
    two = glow.paint(200, 140, (255, 122, 0), [(0, 0, 255), (0, 255, 0)], edge=10)[0]

    assert len(one) == len(two)
    assert one != two
    # The bulbs sit at the bottom right, away from the middle.
    middle = (70 * 200 + 100) * 4
    assert one[middle + 3] == 0


def test_heartbeats_are_written_and_cleared(tmp_path: Path) -> None:
    where = tmp_path / "glow"

    path = glow.heartbeat("Coder One", where=where)
    assert path.is_file()
    assert glow.working(where=where)[0].colour == glow.colour_for("Coder One")

    glow.stopped("Coder One", where=where)
    assert not path.exists()


def test_a_name_with_awkward_characters_still_makes_one_file() -> None:
    assert glow.name_of("coder / one") == "coder-one"
    assert glow.name_of("  ") == "Kosika"
    assert glow.name_of("coder-1") == "coder-1"


def test_a_pointer_stays_on_the_screen_and_moves() -> None:
    width, height = 1920, 1080

    spots = [
        glow.pointer_spot("worker-1", moment, width, height)
        for moment in (100.0, 103.0, 112.0)
    ]

    assert len(set(spots)) == 3, "a working pointer is not a still one"
    for x, y in spots:
        assert 0 <= x <= width and 0 <= y <= height


def test_each_agent_has_its_own_place() -> None:
    first = glow.pointer_spot("worker-1", 500.0, 1920, 1080)
    second = glow.pointer_spot("worker-2", 500.0, 1920, 1080)

    assert first != second, "three pointers in one spot would look like one"


def test_a_heartbeat_can_say_what_the_agent_is_doing(tmp_path: Path) -> None:
    glow.heartbeat("worker-2", where=tmp_path, doing="unimplemented: add_fact")

    working = glow.working(where=tmp_path)

    assert [agent.doing for agent in working] == ["unimplemented: add_fact"]
