"""The Software editor's Pose and Move menus key the same poses and moves as
Kosika's own std/software_anime.kos and std/software_fight.kos.

The editor carries them as a table of data (the moveTable script in
software/player.html). This runs Kosika for the real ones and checks the
table against them, so the two cannot drift apart."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from kosika import software_page as sp

ROOT = Path(__file__).resolve().parents[1]

PROGRAM = """
import "std/software.kos"
import "std/software_anime.kos"
import "std/software_fight.kos"

record Named { name: Text joints: SwJoint[] }
record Move { name: Text tracks: SwTrack[] }
record Out { poses: Named[] moves: Move[] }

fn poses() -> Named[] {
  return [{name: "rest", joints: sw_neutral()}, {name: "ready", joints: sw_ready()}, {name: "tuck", joints: sw_tuck()},
    {name: "landing", joints: sw_hero_landing()}, {name: "stance", joints: sw_hero_stance()},
    {name: "guard", joints: sw_guard()}, {name: "windup", joints: sw_windup()}, {name: "strike", joints: sw_strike()}, {name: "follow", joints: sw_follow_through()},
    {name: "knocked", joints: sw_knocked()}, {name: "airborne", joints: sw_airborne()}, {name: "back_land", joints: sw_on_back(0.16, -88)},
    {name: "back_bounce", joints: sw_on_back(0.24, -80)}, {name: "on_back", joints: sw_on_back(0.15, -90)}, {name: "sitting", joints: sw_sitting()}, {name: "squat", joints: sw_squat()},
    {name: "parry", joints: sw_parry()}, {name: "low_draw", joints: sw_low_draw()}, {name: "leap_strike", joints: sw_leap_strike()}, {name: "kneel", joints: sw_kneel()}, {name: "sky_raise", joints: sw_sky_raise()},
    {name: "backhand", joints: sw_backhand()}, {name: "thrust", joints: sw_thrust()}, {name: "duck", joints: sw_duck()}, {name: "lean_back", joints: sw_lean_back()},
    {name: "side_lean", joints: sw_side_lean(1)}, {name: "side_lean_other", joints: sw_side_lean(-1)}]
}

fn moves() -> Move[] {
  let none: SwTrack[] = []
  return [{name: "swing", tracks: sw_swing(none, 0)}, {name: "hop", tracks: sw_hop(none, 0, 0, 0, 1.6)},
    {name: "knockdown", tracks: sw_knockdown(none, 0, 0, 0, 1.2)}, {name: "getup", tracks: sw_get_up(none, 0)},
    {name: "combo", tracks: sw_combo(none, 0)}]
}

workflow main() -> Out {
  step make {
    let out: Out = {poses: poses(), moves: moves()}
    return out
  }
}
"""


def run_kosika(source: str) -> dict:
    engine = sp._engine()
    json_flag = ["--json"] if "kosika-native" in Path(engine[0]).name else []
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "moves.kos"
        path.write_text(source, encoding="utf-8")
        done = subprocess.run(  # noqa: S603 - our own engine and our own program
            engine + ["run", str(path)] + json_flag,
            cwd=work,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
    printed = done.stdout.split("\nTrace:")[0].strip()
    start = printed.find("{")
    if done.returncode or start < 0:
        raise AssertionError("Kosika could not run the moves program: " + (done.stdout + done.stderr)[-800:])
    return json.loads(printed[start:]) if json_flag else ast.literal_eval(printed[start:])


def editor_table() -> dict:
    page = (ROOT / "software" / "player.html").read_text(encoding="utf-8")
    found = re.search(r'<script type="application/json" id="moveTable">(.*?)</script>', page, re.S)
    assert found, "the editor has no moveTable"
    return json.loads(found.group(1))


def expand(move: dict, poses: dict) -> dict:
    """The editor's moveLayers and overLayer, for a figure at (0, 0) facing +z, from t0 = 0."""

    layers = []
    for a, b, name in move["holds"]:
        layers.append({k: [[a, v], [b, v]] for k, v in poses[name].items()})
    layers += move.get("layers", [])
    if "travel" in move:
        d = move["travel"]["dist"]
        along = move["travel"]["along"]
        layers.append({"root.px": [[t, 0 + 0 * d * f] for t, f in along], "root.pz": [[t, 0 + 1 * d * f] for t, f in along]})
    tracks: dict[str, list] = {}
    for layer in layers:
        for key, ks in layer.items():
            a, b = ks[0][0], ks[-1][0]
            kept = [k for k in tracks.get(key, []) if k[0] < a or k[0] > b]
            tracks[key] = sorted(kept + [list(k) for k in ks], key=lambda k: k[0])
    return tracks


def joined(tracks: list) -> dict:
    """Kosika's sw_join: one track per part and axis, keys in time order."""

    out: dict[str, list] = {}
    for tr in tracks:
        out.setdefault(tr["part"] + "." + tr["axis"], []).extend([k["t"], k["v"]] for k in tr["keys"])
    return {k: sorted(v, key=lambda k: k[0]) for k, v in out.items()}


class SoftwareMovesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kosika = run_kosika(PROGRAM)
        cls.table = editor_table()

    def test_the_editors_poses_are_kosikas(self) -> None:
        made = {n["name"]: {j["part"] + "." + j["axis"]: j["v"] for j in n["joints"]} for n in self.kosika["poses"]}
        self.assertEqual(self.table["poses"], made)

    def test_the_editors_moves_key_what_kosikas_do(self) -> None:
        for move in self.kosika["moves"]:
            name = move["name"]
            want = joined(move["tracks"])
            got = expand(self.table["moves"][name], self.table["poses"])
            self.assertEqual(sorted(got), sorted(want), name)
            for key, ks in want.items():
                mine = got[key]
                if len(mine) != len(ks):
                    # the editor keys a travel on both axes at every step; where Kosika keys an
                    # axis that does not move at its ends only, the values must still all agree
                    self.assertEqual({round(v, 9) for _, v in mine}, {round(v, 9) for _, v in ks}, f"{name} {key}")
                    continue
                for (t1, v1), (t2, v2) in zip(mine, ks):
                    self.assertAlmostEqual(t1, t2, places=9, msg=f"{name} {key}")
                    self.assertAlmostEqual(v1, v2, places=9, msg=f"{name} {key} at {t1}")


if __name__ == "__main__":
    unittest.main()
