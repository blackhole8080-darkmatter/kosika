"""Kosika Face: every sample face keeps the canon, measured on the head as drawn."""
from __future__ import annotations

import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("node") and (os.environ.get("KOSIKA_NATIVE") or shutil.which("kosika-native")), "needs node and the Go engine")
class FaceCheck(unittest.TestCase):
    def test_faces_keep_the_canon_as_drawn(self) -> None:
        out = subprocess.run(["node", str(ROOT / "software" / "faces.mjs"), "--check"], cwd=ROOT, capture_output=True, text=True, timeout=600)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("all faces keep the canon", out.stdout)


if __name__ == "__main__":
    unittest.main()
