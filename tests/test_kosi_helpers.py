"""Kosi hands an ask to a helper agent (kosika/kosi_helpers.py) through a
real Studio: which helper, what comes back, and that its questions run
nothing without your yes to that exact step."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from typing import Any
from unittest import mock

from kosika import kosi_door, kosi_gate, kosi_helpers, kosi_memory
from kosika.app import App, AppError, make_server
from kosika.kosi_gate import GateError

PLANNER = """
record Msg { text: Text }
record Said { text: Text }
fn say(m: Msg) -> Said { return {text: "planned: " + m.text} }
workflow main(msg: Msg) -> Said { out = say(msg) }
"""

# Two changes, one after the other, so a yes to the first can be tried on the second.
STEWARD = """
record Msg { text: Text }
record Said { text: Text }
record New { path: Text text: Text }
record Made { bytes: Number }
tool make_file {
  source system "files"
  operation: "create"
  access: execute
  input: New
  output: Made
}
agent hands {
  can: [make_file]
  max_steps: 2
}
fn first(m: Msg) -> New { return {path: "one.txt", text: m.text} }
fn second(m: Msg) -> New { return {path: "two.txt", text: m.text} }
fn told(a: Made, b: Made) -> Said { return {text: "made " + a.bytes.to_text() + " and " + b.bytes.to_text()} }
workflow main(msg: Msg) -> Said {
  a = first(msg)
  made = execute hands.make_file(a.path, a.text)
  b = second(msg)
  also = execute hands.make_file(b.path, b.text)
  out = told(made, also)
  require approval
}
"""


class HelpersTests(unittest.TestCase):
    def setUp(self) -> None:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        for name, source in (("planner", PLANNER), ("steward", STEWARD)):
            (self.home / "agents" / name).mkdir(parents=True)
            (self.home / "agents" / name / "main.kos").write_text(source, encoding="utf-8")
        self.work = self.home / "work"
        self.work.mkdir()
        patch = mock.patch.dict(os.environ, {"KOSIKA_KOSI_HOME": str(self.home / "kosi")})
        patch.start()
        self.addCleanup(patch.stop)
        brain = mock.patch.object(kosi_memory, "folder", return_value=self.home / "brain")
        brain.start()
        self.addCleanup(brain.stop)
        self.app = App(self.home / "agents", bind_models=lambda _p: {}, allow_folder=self.work)
        self.heard: list[dict[str, Any]] = []

    def test_the_lessons_are_read_once_and_kept_over_a_restart(self) -> None:
        kosi_helpers._known.clear()
        first = kosi_helpers.known(["planner"])
        kosi_helpers._known.clear()  # a restart
        with mock.patch.object(kosi_door, "run_kos", side_effect=AssertionError("read again")):
            self.assertEqual(kosi_helpers.known(["planner"]), first)
        kosi_helpers._known.clear()
        (self.home / "kosi" / "helper-lessons.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(kosi_helpers.known(["planner"]), first)
        taught = kosi_helpers.known(["planner"], [{"helper": "planner", "ask": "tidy the greenhouse"}])
        self.assertNotEqual(taught, first)  # other lessons are never answered from the kept ones

    def hand(self, text: str, on_card: Any = None) -> dict[str, Any]:
        def emit(event: dict[str, Any]) -> None:
            self.heard.append(event)
            if "card" in event and on_card is not None:
                on_card(event["card"])
        helpers = kosi_helpers.Helpers(self.app, emit=emit, cards=on_card is not None)
        return kosi_door.ask(text, helpers=helpers)

    def reply(self, card: dict[str, Any], yes: bool) -> dict[str, Any]:
        return self.app.kosi_gate().answer(card["id"], yes, card["action"], card["params"])

    def test_an_ask_goes_to_its_helper_and_its_words_come_back(self) -> None:
        got = self.hand("plan my afternoon, I have 3 hours")
        self.assertEqual(got["plan"]["tools"], ["Planner"])
        self.assertEqual((got["helpers"][0]["state"], got["helpers"][0]["text"]), ("done", "planned: plan 3h from 13:00"))
        self.assertEqual(kosi_memory.outcome(got), ("unchecked", "none"))  # nobody checked it

    def test_kosi_keeps_its_own_work_and_works_as_before_without_helpers(self) -> None:
        self.assertEqual(self.hand("draw me a spiral galaxy")["plan"]["tools"], ["Designs"])
        self.assertNotIn("helpers", kosi_door.ask("draw me a spiral galaxy"))

    def test_each_step_needs_its_own_yes(self) -> None:
        asks: list[str] = []

        def yes(card: dict[str, Any]) -> None:
            asks.append(card["ask"])
            self.assertEqual(sorted(p.name for p in self.work.iterdir()), ["one.txt"] if len(asks) == 2 else [])
            self.assertEqual(self.reply(card, True)["state"], "done")

        got = self.hand("pause the digest", yes)
        self.assertEqual(got["helpers"][0]["state"], "done")
        self.assertEqual(len(asks), 2)
        self.assertIn("one.txt", asks[0])
        self.assertIn("pause digest", asks[0])  # everything it would write is on the card
        self.assertIn("two.txt", asks[1])
        self.assertEqual(len([e for e in self.heard if "card_over" in e]), 2)

    def test_a_no_reaches_the_helper_and_nothing_is_written(self) -> None:
        got = self.hand("pause the digest", lambda card: self.reply(card, False))
        self.assertEqual(got["helpers"][0]["state"], "refused")
        self.assertEqual(list(self.work.iterdir()), [])
        self.assertEqual(kosi_memory.outcome(got), ("unchecked", "none"))
        self.assertIn("Steward stopped without your yes", kosi_memory.did(got))

    def test_without_a_window_for_cards_the_answer_is_no(self) -> None:
        got = self.hand("pause the digest")
        self.assertEqual(got["helpers"][0]["state"], "refused")
        self.assertIn("cannot show the question", got["helpers"][0]["text"])
        self.assertEqual(list(self.work.iterdir()), [])

    def test_a_yes_never_reaches_another_step(self) -> None:
        cards: list[dict[str, Any]] = []

        def once(card: dict[str, Any]) -> None:
            cards.append(card)
            if len(cards) == 1:
                self.reply(card, True)
                return
            with self.assertRaises(GateError):  # used already
                self.reply(cards[0], True)
            with self.assertRaises(GateError):  # the first step's name on a new card
                self.app.kosi_gate().propose("helper.step", cards[0]["params"])
            job = self.app.job(card["params"]["run"])
            with self.assertRaises(AppError):  # the first question's number
                self.app.decide(job.id, True, question=job.asked - 1)
            self.reply(card, False)

        self.hand("pause the digest", once)
        self.assertEqual([p.name for p in self.work.iterdir()], ["one.txt"])

    def test_a_later_job_waits_for_the_one_before_it(self) -> None:
        got = self.hand("pause the digest and then plan my afternoon", lambda card: self.reply(card, False))
        self.assertEqual([h["state"] for h in got["helpers"]], ["refused", "not started"])

    def test_a_run_that_breaks_unexpectedly_still_ends(self) -> None:
        with mock.patch.object(self.app, "_run_asking", side_effect=KeyError("odd")):
            got = self.hand("plan my afternoon")
        self.assertEqual(got["helpers"][0]["state"], "failed")
        self.assertEqual(kosi_memory.outcome(got), ("failed", "run"))

    def test_when_the_window_goes_away_every_question_gets_a_no(self) -> None:
        def gone(event: dict[str, Any]) -> None:
            if "card" in event:
                raise BrokenPipeError

        helpers = kosi_helpers.Helpers(self.app, emit=gone, cards=True)
        with self.assertRaises(BrokenPipeError):
            kosi_door.ask("pause the digest", helpers=helpers)
        job = next(iter(self.app._jobs.values()))
        ends = time.time() + 5
        while job.state in ("running", "waiting") and time.time() < ends:
            time.sleep(0.02)
        self.assertEqual(job.state, "refused")
        self.assertEqual(list(self.work.iterdir()), [])

    def test_a_program_that_may_not_start_is_not_asked_about(self) -> None:
        source = STEWARD.replace('system "files"', 'system "shell"').replace('"create"', '"git"').replace(
            "record New { path: Text text: Text }", "record New { args: Text[] }").replace(
            "record Made { bytes: Number }", "record Made { exit_code: Number stdout: Text stderr: Text }").replace(
            '{path: "one.txt", text: m.text}', '{args: ["status"]}').replace('{path: "two.txt", text: m.text}', '{args: ["log"]}').replace(
            "a.path, a.text", "a.args").replace("b.path, b.text", "b.args").replace(
            'a.bytes.to_text() + " and " + b.bytes.to_text()', "a.stdout + b.stdout")
        (self.home / "agents" / "steward" / "main.kos").write_text(source, encoding="utf-8")
        got = self.hand("pause the digest", lambda card: self.fail("asked for a yes that could not help"))
        self.assertIn("Let agents start programs", got["helpers"][0]["text"])

    def test_only_a_larger_model_settles_an_unsure_ask(self) -> None:
        class Model:
            def __init__(self, cloud: bool, spoke: str) -> None:
                self.cloud, self.spoke = cloud, spoke

        unsure = {"jobs": [], "unsure": True, "why": "thin"}
        sure = {"jobs": [{"helper": "steward", "title": "Steward", "ask": "x", "say": "pause the digest", "why": "it said so"}], "unsure": False, "why": "it said so"}
        groq = Model(True, "Groq's free cloud model")
        with mock.patch.object(kosi_helpers, "choose", return_value=unsure), \
             mock.patch.object(kosi_helpers, "sort_unsure", return_value=unsure) as asked:
            helpers = kosi_helpers.Helpers(self.app)
            for model, calls in ((None, 0), (Model(False, "this laptop's model"), 0), (groq, 1)):
                self.assertIsNone(helpers.answer("draw me a spiral galaxy", [], model))
                self.assertTrue(helpers.unsure)
                self.assertEqual(asked.call_count, calls)
            asked.return_value = sure
            # the cloud failed and the laptop's model answered in its place
            self.assertIsNone(helpers.answer("anything", [], Model(True, "this laptop's model")))
            self.assertEqual(helpers.answer("anything", [], groq)["plan"]["by"], "Groq's free cloud model, checked")

    def test_when_unsure_kosi_asks_you_and_your_word_settles_it(self) -> None:
        from kosika.kosi_chat import Talk

        line, talk, went = "why does this thing sound like a jet engine", Talk(), []
        def swap(on: Any, name: str, *new: Any, **more: Any) -> Any:
            patch = mock.patch.object(on, name, *new, **more)
            self.addCleanup(patch.stop)
            return patch.start()

        swap(kosi_helpers.Helpers, "here", return_value={"coder": "c", "digest": "d"})
        swap(kosi_helpers.Helpers, "run", lambda _s, who, say: went.append((who, say)) or {"state": "done", "text": "ok", "run": "r"})
        looked = swap(kosi_door, "research", return_value={"error": "off"})

        def say(text: str) -> Any:
            return kosi_door.ask(text, helpers=kosi_helpers.Helpers(self.app), talk=talk)

        say("hello")  # also in the middle of a talk (2026-12-23, on the laptop)
        got = say(line)
        self.assertEqual((got["tool"], got["chat"]["by"]), ("Chat", "words"))
        self.assertIn("Did you mean the Coder", got["chat"]["text"])
        self.assertEqual(went, [])
        self.assertEqual(say("the coder")["helpers"][0]["helper"], "coder")
        self.assertEqual(went, [("c", line)])
        say(line)
        self.assertEqual(say("you")["tool"], "Research")  # Kosi's own, and not asked again
        looked.assert_called_once_with(line)
        say(line)
        self.assertEqual(say("draw me a spiral galaxy")["tool"], "Designs")  # a new ask drops the question
        self.assertEqual((talk.unsettled, len(went)), ("", 1))

    def test_the_live_route_carries_the_card_and_the_answer(self) -> None:
        server = make_server(self.app)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(path: str, body: dict[str, Any]) -> Any:
            return urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{server.server_address[1]}{path}", data=json.dumps(body).encode(),
                headers={"X-Kosika-Token": self.app.token}), timeout=30)

        events = []
        with post("/api/kosi/ask/live", {"text": "pause the digest", "cards": True}) as stream:
            for line in stream:
                event = json.loads(line)
                events.append(event)
                if "card" in event:
                    card = event["card"]
                    post("/api/kosi/answer", {"id": card["id"], "yes": True, "action": card["action"], "params": card["params"]}).close()
        self.assertEqual(events[-1]["answer"]["helpers"][0]["state"], "done")
        self.assertEqual(len(list(self.work.iterdir())), 2)

    def test_the_gate_lists_the_action(self) -> None:
        self.assertIn("helper.step", [a.name for a in kosi_gate.studio_actions(self.app)])


if __name__ == "__main__":
    unittest.main()
