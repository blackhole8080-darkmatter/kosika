"""Kosika hero shot: a face with effect layers behind and in front, checked by Kosika and by measuring the layers."""
from __future__ import annotations

import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _has_playwright() -> bool:
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "import('playwright').then(()=>process.exit(0),()=>process.exit(1))"], cwd=ROOT, capture_output=True).returncode == 0


@unittest.skipUnless((os.environ.get("KOSIKA_NATIVE") or shutil.which("kosika-native")) and _has_playwright(), "needs node, Playwright and the Go engine")
class HeroCheck(unittest.TestCase):
    def test_hero_shot_layers_show_and_leave_the_face_clear(self) -> None:
        out = subprocess.run(["node", str(ROOT / "software" / "hero.mjs"), "--check"], cwd=ROOT, capture_output=True, text=True, timeout=600)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("hero shot ok", out.stdout)

    def test_painted_worlds_keep_their_depth_in_every_mood(self) -> None:
        for mood in ("dusk", "night", "dawn"):
            out = subprocess.run(["node", str(ROOT / "software" / "world.mjs"), f"{mood} mountains fort banners", "--check"], cwd=ROOT, capture_output=True, text=True, timeout=600)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("world ok", out.stdout)

    def test_duel_stage_reads_as_backlit_silhouettes(self) -> None:
        out = subprocess.run(["node", str(ROOT / "software" / "stage.mjs"), "--check"], cwd=ROOT, capture_output=True, text=True, timeout=600)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("stage ok", out.stdout)

    def test_duel_film_checks_every_drawing(self) -> None:
        out = subprocess.run(["node", str(ROOT / "software" / "duel.mjs"), "--check"], cwd=ROOT, capture_output=True, text=True, timeout=900)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("duel ok", out.stdout)


if __name__ == "__main__":
    unittest.main()
