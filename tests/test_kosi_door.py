"""Kosi as Kosika Studio's home (kosika/kosi_door.py): the page Studio
serves at /, the ask and teach routes, and the live list of what exists."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kosika import kosi_door
from tests.test_app import ServerTests


class KosiDoorTests(unittest.TestCase):
    def setUp(self) -> None:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        patcher = mock.patch.dict(os.environ, {"KOSIKA_KOSI_HOME": home.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_ask_about_a_studio_part_opens_it(self) -> None:
        answer = kosi_door.ask("show me what is waiting for keep")
        self.assertEqual(answer["tool"], "Studio")
        self.assertEqual(answer["studio"]["view"], "coders")
        self.assertEqual(answer["plan"]["steps"], ["1. Studio: open Coders"])
        self.assertTrue(answer["steps"][0]["label"].startswith("kosi_studio.kos"))

    def test_a_drawing_is_planned_then_drawn(self) -> None:
        answer = kosi_door.ask("draw me a spiral galaxy")
        self.assertEqual(answer["plan"]["tools"], ["Designs"])
        self.assertIn("<svg", answer["design"]["svg"])
        self.assertEqual(len(answer["steps"]), 2)

    def test_what_can_you_do_is_read_from_this_computer(self) -> None:
        with mock.patch.object(kosi_door, "research_program", return_value=Path("/nowhere/main.kos")):
            caps = kosi_door.ask("what can you do")["caps"]
        self.assertIn("[not connected] Research", caps["caps_text"])
        self.assertEqual(caps["total"], len(kosi_door.live_caps()))
        self.assertIn("coders", [link["view"] for link in caps["links"]])

    def test_research_without_kosika_agents_says_so(self) -> None:
        with mock.patch.object(kosi_door, "research_program", return_value=Path("/nowhere/main.kos")):
            self.assertIn("not connected", kosi_door.research("why is the sky blue")["error"])

    def test_a_lesson_is_kept(self) -> None:
        self.assertEqual(kosi_door.teach("draw me a cat", "Designs")["entries"], 1)

    def test_the_page_carries_studios_key_and_no_outside_script(self) -> None:
        page = kosi_door.page().decode("utf-8")
        self.assertIn("X-Kosika-Token", page)
        self.assertIn("/api/kosi/ask", page)
        self.assertIn("All pages", page)
        self.assertNotIn("<script src=", page)
        self.assertIn("globalThis.Go = class", page)


class KosiServerTests(ServerTests):
    def test_kosi_is_home_and_studio_is_one_step_away(self) -> None:
        status, page = self.ask("/?token=" + self.studio.token, token=None)
        self.assertEqual(status, 200)
        self.assertIn("Kosi", page)
        self.assertIn("All pages", page)
        status, page = self.ask("/studio?token=" + self.studio.token, token=None)
        self.assertEqual(status, 200)
        self.assertIn("<title>Kosika Studio</title>", page)

    def test_kosi_routes_need_studios_key(self) -> None:
        self.assertEqual(self.ask("/api/kosi/ask", token="wrong", body={"text": "hi"})[0], 403)
        self.assertEqual(self.ask("/api/kosi/teach", token=None, body={"text": "a", "tool": "Designs"})[0], 403)
        self.assertEqual(self.ask("/api/kosi/body", token="wrong")[0], 403)

    def test_asking_over_http(self) -> None:
        status, answer = self.ask("/api/kosi/ask", body={"text": "open settings"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["studio"]["view"], "models")
        self.assertEqual(self.ask("/api/kosi/ask", body={"text": "  "})[0], 400)


del ServerTests  # its own tests run in test_app.py, not twice here


if __name__ == "__main__":
    unittest.main()
