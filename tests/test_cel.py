"""Kosika's quiet school film: two drawn students and a solid classroom, planned and checked by Kosika, painted by software/cel.mjs."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CEL = str(ROOT / "software" / "cel.mjs")


def _has_playwright() -> bool:
    if not shutil.which("node"):
        return False
    look = "require('module').createRequire(process.argv[1])('playwright')"
    return subprocess.run(["node", "-e", look, CEL], cwd=ROOT, capture_output=True).returncode == 0


_ENGINE = os.environ.get("KOSIKA_NATIVE") or shutil.which("kosika-native")


@unittest.skipUnless(_ENGINE and shutil.which("node"), "needs node and the Go engine")
class CelCheck(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["node", CEL, *args], cwd=ROOT, capture_output=True, text=True, timeout=600)

    def test_the_school_scene_is_planned_without_a_problem(self) -> None:
        out = self._run("--check")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("cel ok: 5 shots, 19.0 s", out.stdout)

    def test_the_scene_of_turning_heads_is_planned_without_a_problem(self) -> None:
        out = self._run("--check", "--scene", "turn")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("cel ok: 3 shots, 12.6 s", out.stdout)

    def test_the_scene_acted_with_hands_is_planned_without_a_problem(self) -> None:
        out = self._run("--check", "--scene", "hands")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("cel ok: 3 shots, 13.6 s", out.stdout)

    @unittest.skipUnless(_has_playwright(), "needs Playwright")
    def test_a_frame_of_each_kind_is_painted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = self._run(folder, "--at", "1.5,5.5,17", "--size", "480x270")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            for name in ("t1.50.png", "t5.50.png", "t17.00.png"):
                # an empty or one-colour picture of this size packs down to a few kilobytes
                self.assertGreater((Path(folder) / name).stat().st_size, 60_000, name)


if __name__ == "__main__":
    unittest.main()
