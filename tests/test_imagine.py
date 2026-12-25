"""Kosika imagines, judges and paints (std/imagine.kos, software/imagine.js, software/imagine.mjs)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "software" / "imagine.mjs"
_ENGINE = os.environ.get("KOSIKA_NATIVE") or shutil.which("kosika-native")


def _node(code: str) -> str:
    out = subprocess.run(["node", "-e", code, str(ROOT / "software" / "imagine.js")], capture_output=True, text=True, timeout=120)
    if out.returncode:
        raise AssertionError(out.stderr)
    return out.stdout.strip()


#: A small scene by hand: one round body, a sheet beside it, an open sky.
_SCENE = """
const K = require(process.argv[1]);
const c = (l, s, h) => [l, s, h];
const scene = far => ({ kind: 'being', seed: 5, wide: 1,
  colours: { top: c(.2,.05,270), mid: c(.4,.08,300), low: c(.7,.1,50), sun: c(.9,.1,70), shade: c(.2,.05,280), ground: c(.4,.05,100), glow: c(.8,.1,200) },
  sun: { x: .8, y: .2, r: .05, glow: .5, kind: 'sun' }, light: [.6, .6, -.4],
  camera: { eye: [0, 1, -far], aim: [0, 1, 0], fov: 34, near: far },
  place: { front: 'earth', cloud: 0, stars: 0, haze: .02, veil: .3, ripple: .3, rows: [] },
  skins: [{ kind: 'gold', base: c(.8,.14,82), deep: c(.4,.1,55), glow: c(.9,.1,95), scale: 1 }],
  bones: [[-.3, 1, 0, .4, .3, 1, 0, .4, 0, .05], [.5, 1, 0, .02, 1, 1.5, 0, .02, 0, .02, 1.1, .8, 0]],
  weather: { kind: 'none', amount: 0, lean: 0 } });
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Painter(unittest.TestCase):
    def test_the_same_scene_is_the_same_picture(self) -> None:
        said = _node(_SCENE + """
const hand = { big: 14, small: 2, length: 8, bristle: .7, relief: 1, loose: .06, colour: 1, cover: .9, along: 'round', ground: c(.3,.05,60) };
const once = () => Buffer.from(K.paint(K.sketch(scene(6), 80, 80), hand, 120, 120, 3).data.buffer).toString('base64');
console.log(once() === once());""")
        self.assertEqual(said, "true")

    def test_a_nearer_being_fills_more_of_the_picture(self) -> None:
        near, far = json.loads(_node(_SCENE + "console.log(JSON.stringify([5, 10].map(d => K.look(K.sketch(scene(d), 90, 90)).area)))"))
        self.assertGreater(near, far * 2)
        self.assertGreater(far, 0.01)

    def test_a_sheet_between_three_points_is_painted(self) -> None:
        said = json.loads(_node(_SCENE + """
const a = scene(6), b = scene(6); b.bones = b.bones.slice(0, 1);
console.log(JSON.stringify([a, b].map(s => K.look(K.sketch(s, 90, 90)).area)))"""))
        self.assertGreater(said[0], said[1])


@unittest.skipUnless(_ENGINE and shutil.which("node"), "needs node and the Go engine")
class Imagining(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "KOSIKA_NATIVE": str(_ENGINE)}
        return subprocess.run(["node", str(TOOL), *args], cwd=ROOT, capture_output=True, text=True, timeout=300, env=env)

    def test_ideas_are_dreamed_sketched_and_judged(self) -> None:
        out = self._run("--check")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("imagine ok:", out.stdout)

    def test_a_remembered_picture_is_not_made_again(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            memory, pairs = Path(folder) / "memory.json", []
            for turn in ("one", "two"):
                out = self._run(str(Path(folder) / turn), "--seed", "4", "--ideas", "4", "--rounds", "0", "--keep", "2", "--height", "200", "--kind", "being", "--memory", str(memory))
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            pairs = [tuple(s["parts"][:2]) for s in json.loads(memory.read_text())["seen"]]
            self.assertEqual(len(pairs), 4)
            self.assertEqual(len(set(pairs)), 4)
            journal = json.loads((Path(folder) / "two" / "journal.json").read_text())
            self.assertTrue(all(idea["why"] for idea in journal["ideas"]))
            self.assertTrue(all((Path(folder) / "two" / p["file"]).stat().st_size > 1000 for p in journal["painted"]))

    def test_a_wrong_number_is_refused_in_words(self) -> None:
        out = self._run("nowhere", "--ideas", "many")
        self.assertEqual(out.returncode, 2)
        self.assertIn("--ideas is a whole number", out.stderr)


if __name__ == "__main__":
    unittest.main()
