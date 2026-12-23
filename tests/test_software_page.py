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

    def test_a_face_and_a_lantern_save_and_kosika_checks_the_face(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        scene["tracks"].append({"part": "head", "axis": "smile", "keys": [{"t": 1, "v": 0.8}, {"t": 2, "v": -0.4}]})
        scene["props"].append({"kind": "lantern", "at": [0.3, 0, 0.4], "size": 0.1, "t0": 0, "t1": 3})
        saved = sp.save_shot("smiling", scene)
        self.assertEqual(saved["problems"], [])
        smile = [t for t in saved["scene"]["tracks"] if t["part"] == "head" and t["axis"] == "smile"]
        self.assertEqual([(k["t"], k["v"]) for k in smile[0]["keys"]], [(1, 0.8), (2, -0.4)])
        self.assertIn("lantern", [p["kind"] for p in saved["scene"]["props"]])
        scene["tracks"].append({"part": "chest", "axis": "blink", "keys": [{"t": 1, "v": 2}]})
        said = sp.save_shot("odd face", scene)["problems"]
        self.assertIn("chest has a face track blink; only the head has a face", said)
        self.assertIn("the face's blink goes to 2; keep it from -1 to 1", said)

    def test_a_painted_shot_saves_and_the_player_carries_its_renderer(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        scene["look"] = "painted"
        saved = sp.save_shot("painted", scene)
        self.assertEqual(saved["problems"], [])
        self.assertEqual(saved["scene"]["look"], "painted")
        page = sp.player().decode("utf-8")
        self.assertNotIn('<script src="painted.js">', page)
        self.assertIn("window.KosikaPainted=function(gl)", page)
        self.assertIn('<option value="painted">Painted</option>', page)

    def test_a_scene_that_does_not_build_is_not_kept(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        del scene["camera"]
        with self.assertRaises(sp.SoftwareError):
            sp.save_shot("broken", scene)
        self.assertFalse(any(self.home.glob("broken*")))

    def test_the_critic_asks_free_vision_models_in_turn_and_keeps_their_notes(self) -> None:
        frame = "data:image/jpeg;base64,AAAA"
        asked: list[str] = []

        def model(url, body, key, timeout):
            asked.append(body["model"])
            if len(asked) == 1:
                raise OSError("busy")
            return "Notes:\n- The rival's weight is on his back foot, so the cut has no drive.\n- Kiran's sword reads clearly against the sky."

        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test"}), mock.patch.object(sp, "_local_vision_models", return_value=[]):
            got = sp.critic(frame, model)
        self.assertEqual(asked, list(sp.CRITIC_MODELS[:2]))
        self.assertEqual(got["model"], sp.CRITIC_MODELS[1])
        self.assertEqual(len(got["notes"]), 2)
        self.assertTrue(got["notes"][0].startswith("The rival's weight"))
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}), mock.patch.object(sp, "_local_vision_models", return_value=[]):
            with self.assertRaises(sp.SoftwareError):
                sp.critic(frame, model)
        with self.assertRaises(sp.SoftwareError):
            sp.critic("not a picture", model)

    def test_saving_checks_each_sword_and_a_hit_needs_an_impact(self) -> None:
        scene = sp.open_shot("exchange")["scene"]
        self.assertEqual(sp.save_shot("planned", scene)["problems"], [])
        scene["props"] = [p for p in scene["props"] if p["kind"] != "impact"]
        found = sp.save_shot("unplanned", scene)["problems"]
        self.assertTrue(any("blade passes through" in f for f in found), found)

    def test_the_crew_writes_with_free_models_in_turn_and_kosika_keys_the_beats(self) -> None:
        scene = sp.open_shot("standoff")["scene"]
        tried: list[str] = []

        def run(workflow, ask, model=None, timeout=420):
            tried.append(workflow + ":" + (model[1] if model else ""))
            if workflow == "writer" and len(tried) == 1:
                return None, "busy"
            if workflow == "writer":
                return {"beats": [{"text": "the rival thrusts, Kiran ducks", "moves": 2, "seconds": 0.8, "unknown": []}], "dropped": [], "problems": []}, ""
            return {"beats": [], "scene": ask["ask"]["scene"], "problems": []}, ""

        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test", "OPENROUTER_API_KEY": "test"}), mock.patch.object(sp, "_crew_run", side_effect=run):
            got = sp.crew("writer", {"idea": "Kiran is ambushed and wins", "scene": scene, "at": 1})
            self.assertEqual(got["model"], sp.WRITER_MODELS[1][1])
            self.assertEqual(tried, ["writer:" + sp.WRITER_MODELS[0][1], "writer:" + sp.WRITER_MODELS[1][1]])
            self.assertEqual(sp.crew("animator", {"beats": ["the rival thrusts"], "at": 1, "scene": scene})["problems"], [])
            with self.assertRaises(sp.SoftwareError):
                sp.crew("writer", {"idea": "", "scene": scene})
            with self.assertRaises(sp.SoftwareError):
                sp.crew("animator", {"beats": [], "scene": scene})
            with self.assertRaises(sp.SoftwareError):
                sp.crew("director", {"scene": scene})

    def test_the_rigger_runs_in_kosika_on_a_real_shot(self) -> None:
        got = sp.crew("rigger", {"scene": sp.open_shot("standoff")["scene"]})
        self.assertEqual(len(got["figures"]), 2 + 16)

    def test_a_crowd_shot_saves_and_kosika_checks_every_member(self) -> None:
        scene = sp.open_shot("standoff")["scene"]
        for tr in scene["tracks"]:
            if tr["part"].startswith("crowd") and tr["part"].endswith(".root") and tr["axis"] == "pz":
                tr["keys"] = [{"t": k["t"], "v": k["v"] - 0.5} for k in tr["keys"]]
        saved = sp.save_shot("crowd_moved", scene)
        self.assertEqual(saved["problems"], [])
        self.assertEqual(sum(1 for p in saved["scene"]["parts"] if p["name"].endswith(".root")), 17)

    def test_the_kosi_bar_keys_a_beat_in_words_and_hands_back_what_it_cannot_read(self) -> None:
        scene = sp.open_shot("exchange")["scene"]
        made = sp.beat("Kiran kneels, and the moon rises", 6.0, scene)
        steps = made["plan"]["steps"]
        self.assertEqual([(s["who"], s["name"]) for s in steps], [("", "kneel")])
        self.assertEqual(made["plan"]["unknown"], ["the moon rises"])
        self.assertEqual(made["problems"], [])
        self.assertNotEqual(made["scene"]["tracks"], scene["tracks"])
        with self.assertRaises(sp.SoftwareError):
            sp.beat("   ", 0, scene)


if __name__ == "__main__":
    unittest.main()
