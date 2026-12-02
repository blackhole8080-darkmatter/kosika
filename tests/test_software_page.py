"""Kosika Software in Studio: shots open by running their Kosika file, and an
edited shot is saved as a new Kosika file that builds to the same scene."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kosika import software_page as sp


class SoftwarePageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict(os.environ, {"KOSIKA_SOFTWARE_HOME": str(self.home)})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        shutil.rmtree(self.home, ignore_errors=True)

    def test_examples_are_listed_and_the_benchmark_is_not(self) -> None:
        names = [s["name"] for s in sp.shots()["shots"]]
        self.assertIn("first_short", names)
        self.assertNotIn("rig", names)

    def test_names_are_made_safe(self) -> None:
        self.assertEqual(sp._clean_name("My Spark!"), "my_spark")
        self.assertEqual(sp._clean_name("../../etc"), "etc")
        with self.assertRaises(sp.SoftwareError):
            sp._clean_name("  ")

    def test_numbers_are_written_as_kosika_numbers(self) -> None:
        self.assertEqual(sp._num(0.95), "0.95")
        self.assertEqual(sp._num(-0.0), "0")
        self.assertEqual(sp._num(30), "30")
        self.assertEqual(sp._num(1 / 3), "0.3333")
        self.assertEqual(sp._text('say "hi"'), '"say \\"hi\\""')

    def test_an_edited_shot_saves_as_kosika_and_builds_to_the_same_scene(self) -> None:
        opened = sp.open_shot("first_short")
        self.assertEqual(opened["problems"], [])
        scene = opened["scene"]
        scene["tracks"].append({"part": "head", "axis": "z", "keys": [{"t": 1, "v": 12}]})
        saved = sp.save_shot("Kiran tilts", scene)
        self.assertTrue((self.home / "kiran_tilts.kos").is_file())
        self.assertEqual(saved["problems"], [])
        again = saved["scene"]
        self.assertEqual(again["title"], scene["title"])
        self.assertEqual(again["look"], scene["look"])
        self.assertEqual(len(again["tracks"]), len(scene["tracks"]))
        tilt = [t for t in again["tracks"] if t["part"] == "head" and t["axis"] == "z"]
        self.assertEqual([(k["t"], k["v"]) for k in tilt[0]["keys"]], [(1, 12)])
        names = [s["name"] for s in sp.shots()["shots"] if not s["example"]]
        self.assertEqual(names, ["kiran_tilts"])

    def test_kosika_finds_the_problems_not_the_page(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        scene["tracks"].append({"part": "root", "axis": "py", "keys": [{"t": 2, "v": 0.5}]})
        saved = sp.save_shot("sinking", scene)
        self.assertIn("a foot goes through the floor", saved["problems"])

    def test_a_scene_that_does_not_build_is_not_kept(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        del scene["camera"]
        with self.assertRaises(sp.SoftwareError):
            sp.save_shot("broken", scene)
        self.assertFalse(any(self.home.glob("broken*")))


if __name__ == "__main__":
    unittest.main()
