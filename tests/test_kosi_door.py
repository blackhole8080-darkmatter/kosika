"""Kosi as Kosika Studio's home (kosika/kosi_door.py): the page Studio
serves at /, the ask and teach routes, and the live list of what exists."""

from __future__ import annotations

import json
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

    def test_what_kosi_can_help_with_today_is_answered_in_words(self) -> None:
        with mock.patch.object(kosi_door, "research_program", return_value=Path("/nowhere/main.kos")):
            answer = kosi_door.ask("What can I do for today? What can you help me with?")
        self.assertEqual(answer["tool"], "Capabilities")
        say = answer["caps"]["say"]
        self.assertTrue(say.startswith("Here is what I can help with today"))
        self.assertIn("draw a mind map", say)
        self.assertIn("Not connected yet: Research", say)
        self.assertNotIn("find out how", say)

    def test_the_orb_fills_the_window_and_every_fit_still_applies(self) -> None:
        _, missed = kosi_door.fit(kosi_door.PAGE.read_text(encoding="utf-8"))
        self.assertEqual(missed, [])
        page = kosi_door.page().decode("utf-8")
        self.assertIn("KOSI_FIT.m(W, H", page)
        self.assertIn("ctx.clearRect(0, 0, W, H);", page)
        self.assertNotIn("ctx.fillStyle = GROUND; ctx.fillRect(0, 0, W, H);", page)
        self.assertIn("height:100vh!important", page)

    def test_asking_for_a_form_is_not_research(self) -> None:
        for asked, form in (("become a ship", "ship"), ("Fly!", "ship"), ("turn into a torus", "torus"), ("seed", "seed")):
            got = kosi_door.ask(asked)
            self.assertEqual((got["tool"], got["form"]["name"]), ("Kosi", form), asked)
            self.assertNotIn("research", got)
        for asked in ("what is a ship", "build me a ship engine", "become"):
            self.assertEqual(kosi_door.form_wanted(asked), "", asked)

    def test_a_free_model_picks_when_no_word_gives_a_sign(self) -> None:
        from kosika.model import ModelResponse, ScriptedModelProvider

        think = ScriptedModelProvider([ModelResponse(content=json.dumps({"tool": "designs", "why": "it wants a picture"}))])
        told = kosi_door.ask("my little brother's birthday is on friday", think=think)
        self.assertEqual(told["plan"]["tools"], ["Designs"])
        self.assertEqual(told["plan"]["by"], "a free model, checked")
        self.assertIn("design", told)
        self.assertTrue(any("free model which tool fits: Designs" in s["label"] for s in told["steps"]))

        # a tool Kosi does not have is not used: the plan stays Research
        think = ScriptedModelProvider([ModelResponse(content=json.dumps({"tool": "Photoshop", "why": "x"}))])
        told = kosi_door.ask("my little brother's birthday is on friday", think=think)
        self.assertEqual(told["plan"]["tools"], ["Research"])
        self.assertTrue(any("did not use its answer" in s["label"] for s in told["steps"]))

        # words that give a sign never wait for a model
        think = ScriptedModelProvider([])
        self.assertEqual(kosi_door.ask("draw a water cycle", think=think)["plan"]["tools"], ["Designs"])
        self.assertEqual(think.requests, [])

    def test_research_without_kosika_agents_says_so(self) -> None:
        with mock.patch.object(kosi_door, "research_program", return_value=Path("/nowhere/main.kos")):
            self.assertIn("not connected", kosi_door.research("why is the sky blue")["error"])

    def test_a_lesson_is_kept(self) -> None:
        self.assertEqual(kosi_door.teach("draw me a cat", "Designs")["entries"], 1)

    def test_an_ask_it_has_no_program_for_gets_a_plain_no(self) -> None:
        for text in ("write a program that adds up a list", "write a function that adds two numbers"):
            got = kosi_door.ask(text)
            self.assertEqual((got["tool"], got["code"]["code"]), ("Code helper", ""))
            self.assertIn("can't write that program", got["code"]["told"])
            self.assertIn("wrote none", got["steps"][-1]["label"])
        got = kosi_door.ask("write a program that reverses a text")
        self.assertIn("fn rev(", got["code"]["code"])

    def test_each_tool_of_a_split_ask_gets_its_own_part(self) -> None:
        plan = {"tools": ["Designs", "Code helper"], "steps": ["1. Designs: draw a flower", "2. Code helper: write a factorial program"]}
        self.assertEqual(kosi_door._share(plan, "Code helper", "all of it"), "write a factorial program")
        self.assertEqual(kosi_door._share({"tools": ["Code helper"], "steps": ["1. Code helper: a"]}, "Code helper", "all of it"), "all of it")

    def test_the_page_carries_studios_key_and_no_outside_script(self) -> None:
        page = kosi_door.page().decode("utf-8")
        self.assertIn("X-Kosika-Token", page)
        self.assertIn("/api/kosi/ask", page)
        self.assertIn("All pages", page)
        self.assertNotIn("<script src=", page)
        self.assertIn("globalThis.Go = class", page)


DIVE_SOURCE = """
record In { n: Number }
record Out { n: Number }
fn double(x: In) -> Out { return {n: x.n * 2} }
fn more(x: Out) -> Out { return {n: x.n + 1} }
workflow main(i: In) -> Out {
  a = double(i)
  out = more(a)
}
"""


class KosiDiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)

    def record(self, name: str) -> Path:
        from kosika.parser import parse
        from kosika.checker import check
        from kosika.runtime import run

        program = parse(DIVE_SOURCE)
        check(program)
        trace = self.root / name
        run(program, "main", trace, inputs={"i": {"n": 3}})
        return trace

    def test_the_dive_replays_the_newest_real_run(self) -> None:
        old = self.record("old.jsonl")
        new = self.record("new.jsonl")
        os.utime(old, (1, 1))
        told = kosi_door.ask("dive into the last run", runs=lambda: [{"path": old, "agent": "a"}, {"path": new, "agent": "helper"}])
        self.assertEqual(told["tool"], "Dive")
        dive = told["dive"]
        self.assertNotIn("error", dive)
        self.assertEqual(dive["agent"], "helper")
        self.assertIn("run new.jsonl", dive["text"])
        self.assertEqual([s["label"].split(":")[0] for s in dive["steps"]], ["1. a", "2. out"])
        self.assertEqual(dive["failed"], 0)
        self.assertTrue(any(s["label"].startswith("1. a") for s in told["steps"]))

    def test_no_run_yet_says_so(self) -> None:
        told = kosi_door.ask("what did the agents do in the last run?", runs=lambda: [])
        self.assertIn("no run has been recorded", told["dive"]["error"])

    def test_opening_a_page_is_not_a_dive(self) -> None:
        self.assertNotEqual(kosi_door.ask("open the coders page")["tool"], "Dive")


class KosiWasmTests(unittest.TestCase):
    def test_the_installed_copy_is_used_when_the_app_has_none(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            installed = Path(folder) / "kosika.wasm"
            installed.write_bytes(b"\0asm-installed")
            with mock.patch.object(kosi_door, "WASM", Path(folder) / "missing.wasm"), \
                    mock.patch.object(kosi_door, "WASM_INSTALLED", installed):
                self.assertEqual(kosi_door.wasm(), b"\0asm-installed")
            with mock.patch.object(kosi_door, "WASM", Path(folder) / "missing.wasm"), \
                    mock.patch.object(kosi_door, "WASM_INSTALLED", Path(folder) / "gone.wasm"):
                self.assertIsNone(kosi_door.wasm())


class KosiWasmBuildTests(unittest.TestCase):
    """Studio builds the in-page engine itself when its copy has none."""

    def test_a_missing_engine_is_built_once_and_stamped(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            wasm = Path(folder) / "kosika.wasm"
            calls = []

            def fake_build(command, **kw):
                calls.append((command, kw["env"]["GOOS"], kw["env"]["GOARCH"]))
                Path(command[command.index("-o") + 1]).write_bytes(b"\0asm")
                return mock.Mock(returncode=0)

            with mock.patch.object(kosi_door, "WASM", wasm), \
                    mock.patch.object(kosi_door, "_version", return_value="v2"), \
                    mock.patch.object(kosi_door, "_go", return_value="go"), \
                    mock.patch.object(kosi_door.subprocess, "run", side_effect=fake_build):
                self.assertTrue(kosi_door._wasm_wanted())
                self.assertTrue(kosi_door.build_wasm())
                self.assertEqual(wasm.read_bytes(), b"\0asm")
                self.assertFalse(kosi_door._wasm_wanted())
                self.assertTrue(kosi_door.build_wasm())  # nothing to do
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0][1:], ("js", "wasm"))
            with mock.patch.object(kosi_door, "WASM", wasm), \
                    mock.patch.object(kosi_door, "_version", return_value="v3"):
                self.assertTrue(kosi_door._wasm_wanted())  # an update came

    def test_without_go_nothing_is_built(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            wasm = Path(folder) / "kosika.wasm"
            with mock.patch.object(kosi_door, "WASM", wasm), mock.patch.object(kosi_door, "_go", return_value=None):
                self.assertFalse(kosi_door.build_wasm())
                self.assertFalse(wasm.exists())

    def test_a_failed_build_leaves_nothing_half_built(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            wasm = Path(folder) / "kosika.wasm"

            def broken(command, **kw):
                Path(command[command.index("-o") + 1]).write_bytes(b"half")
                return mock.Mock(returncode=1)

            with mock.patch.object(kosi_door, "WASM", wasm), mock.patch.object(kosi_door, "_go", return_value="go"), \
                    mock.patch.object(kosi_door.subprocess, "run", side_effect=broken):
                self.assertFalse(kosi_door.build_wasm())
                self.assertEqual(list(Path(folder).iterdir()), [])


class KosiServerTests(ServerTests):
    def setUp(self) -> None:
        # Asks are kept on the Brain's timeline: keep it in a folder of its own.
        brain = tempfile.TemporaryDirectory()
        self.addCleanup(brain.cleanup)
        patcher = mock.patch.dict(os.environ, {"KOSIKA_BRAIN_MEMORY": brain.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()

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

    def test_hello_from_the_front_page_is_talk_not_research(self) -> None:
        self.assertIn("talk: true", kosi_door.page().decode("utf-8"))
        with mock.patch.object(kosi_door, "research", side_effect=AssertionError("searched the web")):
            for text in ("hello", "thanks!"):
                status, got = self.ask("/api/kosi/ask", body={"text": text, "talk": True})
                self.assertEqual((status, got["tool"], got["chat"]["by"]), (200, "Chat", "words"))

    def test_asking_live_tells_the_plan_then_each_step_then_the_answer(self) -> None:
        status, raw = self.ask("/api/kosi/ask/live", body={"text": "draw a water cycle"})
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in raw.splitlines() if line.strip()]
        kinds = [next(iter(e)) for e in events]
        self.assertEqual(kinds[-1], "answer")
        self.assertIn("plan", kinds)
        # the Brain's recall, the planning step, then the plan, then the tools' own steps
        self.assertEqual(kinds[:4], ["step", "step", "plan", "step"])
        self.assertTrue(events[0]["step"]["label"].startswith("brain_core.kos: the Brain recalled"))
        told = [e["step"] for e in events if "step" in e]
        self.assertEqual(told, events[-1]["answer"]["steps"])
        self.assertEqual(self.ask("/api/kosi/ask/live", token="wrong", body={"text": "hi"})[0], 403)
        self.assertEqual(self.ask("/api/kosi/ask/live", body={"text": " "})[0], 400)

    def test_nexus_link_runs_a_real_verified_task_without_workbench(self) -> None:
        status, got = self.ask("/api/kosi/ask", body={"text": "nexus demo"})
        self.assertEqual((status, got["tool"]), (200, "Nexus"))
        receipt = got["nexus"]
        self.assertEqual((receipt["origin"], receipt["state"]), ("Kosi", "verified"))
        self.assertEqual((receipt["track"]["angles"][0], receipt["track"]["angles"][-1], receipt["track"]["intervals"]), (17, 82, 24))
        self.assertFalse(got.get("actions"))

    def test_nexus_link_streams_a_refusal_and_does_not_round(self) -> None:
        status, raw = self.ask("/api/kosi/ask/live", body={"text":"nexus motion courier place 2 left_elbow 17 82 101 3"})
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in raw.splitlines() if line.strip()]
        receipt = events[-1]["answer"]["nexus"]
        self.assertEqual(receipt["state"], "stopped")
        self.assertIsNone(receipt["track"])
        self.assertEqual(receipt["workers"][-1]["state"], "not run")
        self.assertTrue(any(e.get("plan", {}).get("tools") == ["Nexus"] for e in events))

    def test_malformed_nexus_chat_does_not_fall_through(self) -> None:
        with mock.patch.object(kosi_door, "research", side_effect=AssertionError("wrong route")):
            result = kosi_door.ask("nexus motion courier place 2 left_elbow 17 82 100 3 extra")
        self.assertEqual(result["nexus"]["state"], "not_run")
        self.assertNotIn("track", result["nexus"])


del ServerTests  # its own tests run in test_app.py, not twice here


if __name__ == "__main__":
    unittest.main()
