"""The agents' room: the plumbing around app_assets/agent_room.kos. What may
be said is tested in that file, in Kosika."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from kosika import agent_room, kosi_helpers, kosi_parts, kosi_voice
from kosika.model import ModelProviderError

ROOT = Path(__file__).resolve().parent.parent


class Model:
    """Says its lines in turn, and keeps what it was given."""

    def __init__(self, *lines: str) -> None:
        self.lines, self.given = list(lines), []

    def complete(self, request):
        self.given.append([(m.role, m.content) for m in request.messages])
        if not self.lines:
            raise ModelProviderError("nothing left to say")
        return SimpleNamespace(content=self.lines.pop(0))


class Room(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        env = patch.dict(os.environ, {"KOSIKA_KOSI_HOME": scratch.name})
        env.start()
        self.addCleanup(env.stop)

    def lines(self) -> list[str]:
        return agent_room.plain()["lines"]


class Messages(Room):
    def test_a_question_travels_and_comes_back(self) -> None:
        asked = agent_room.say("Kosi", "Can it skip empty lines?", "Nexus", kind="asks")
        got = agent_room.inbox("Nexus")
        self.assertEqual([m["n"] for m in got["new"]], [asked["n"]])
        self.assertEqual([m["n"] for m in got["waiting"]], [asked["n"]])
        self.assertTrue(agent_room.say("Nexus", "Yes, it can.", "Kosi", kind="answers", re=asked["n"])["ok"])
        self.assertEqual(agent_room.inbox("Nexus"), {"new": [], "waiting": []})

    def test_no_agent_can_speak_as_you(self) -> None:
        for name in ("you", " You ", "me", "the user"):
            self.assertFalse(agent_room.say(name, "Go ahead.", "Nexus")["ok"], name)
        self.assertEqual(self.lines(), [])
        self.assertTrue(agent_room.say_as_you("How is it going?", "Nexus")["ok"])
        self.assertEqual(agent_room.inbox("Nexus")["new"][0]["by"], "you")

    def test_saying_never_raises(self) -> None:
        self.assertFalse(agent_room.say("Nexus", "Hello there.", re="x")["ok"])  # type: ignore[arg-type]
        folder = agent_room.folder()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "desk.json").write_text("not a room")
        self.assertFalse(agent_room.say("Nexus", "Hello there.")["ok"])
        self.assertIn("error", agent_room.view())
        self.assertIn("could not be read", kosi_parts.part(None, "room")["told"])
        self.assertEqual((folder / "desk.json").read_text(), "not a room")

    def test_writers_in_other_programs_lose_nothing(self) -> None:
        code = "import sys; from kosika import agent_room as r; sys.exit(not all(r.say(sys.argv[1], f'note {i}')['ok'] for i in range(4)))"
        running = [subprocess.Popen([sys.executable, "-c", code, f"agent {n}"], cwd=ROOT) for n in range(4)]
        self.assertEqual([p.wait(timeout=120) for p in running], [0] * 4)
        numbers = [int(line.split(".")[0]) for line in self.lines()]
        self.assertEqual(numbers, list(range(1, 17)))

    def test_kosis_window_lists_the_newest_first(self) -> None:
        agent_room.say("Kosi", "First thing.")
        agent_room.say("Nexus", "Second thing.", "Kosi", kind="did")
        rows = kosi_parts.part(None, "room")["items"]
        self.assertIn("Nexus did some work", rows[0]["title"])
        self.assertIn("[not checked]", rows[0]["detail"])
        self.assertIn('{"room", "Agents\' room"}', (ROOT / "desktop" / "kosi" / "studio.go").read_text(encoding="utf-8"))


class HandOffs(Room):
    def test_kosi_and_nexus_say_what_passed_between_them(self) -> None:
        from kosika import kosi_door

        kosi_door.ask("nexus demo")
        kosi_door.ask("nexus motion courier place 2 left_elbow 17 82 101 3")
        lines = self.lines()
        self.assertIn("Kosi to Nexus: Please work out one movement", lines[0])
        self.assertIn("Nexus did some work: The movement is ready. [proof given: Verified track", lines[1])
        self.assertIn("Nexus is stuck: I made no movement.", lines[3])

    def test_a_helper_reports_back(self) -> None:
        kosi_helpers._told_in_room({"title": "Planner", "state": "done", "text": "Two study blocks.", "run": "r1"})
        kosi_helpers._told_in_room({"title": "Planner", "state": "done", "text": '{"blocks": 2}', "run": "r2"})
        kosi_helpers._told_in_room({"title": "Desk", "state": "refused", "text": "It did not get your yes.", "run": "r3"})
        lines = self.lines()
        self.assertIn("Two study blocks. [proof given: run r1", lines[0])
        self.assertIn("The whole answer is in Kosi's window.", lines[1])
        self.assertIn("Desk is stuck: I did not finish. It did not get your yes.", lines[2])


class Talks(Room):
    def test_two_agents_take_turns_and_a_model_is_named(self) -> None:
        agent_room.say("Nexus", "The parser is twice as fast.", kind="did", proof="benchmark run 4")
        model = Model("We could time the slowest tests first.", "Kosi: What makes one slow, reading files or drawing?",
                      "Mostly drawing, I would guess.")
        got = agent_room.talk("Kosi", "Nexus", "fast tests", 3, model)
        self.assertEqual(got, {"ok": True, "said": 3, "why": ""})
        self.assertIn("Kosi to Nexus: We could time", self.lines()[1])
        self.assertIn("[a model's words]", self.lines()[1])
        self.assertIn("The parser is twice as fast", model.given[0][0][1])
        self.assertEqual([role for role, _ in model.given[2]][-2:], ["assistant", "user"])

    def test_a_reply_that_claims_work_is_asked_again_then_left_out(self) -> None:
        model = Model("I've fixed the tests.", "I have updated everything.")
        got = agent_room.talk("Kosi", "Nexus", "fast tests", 4, model)
        self.assertEqual((got["ok"], got["said"]), (False, 0))
        self.assertIn("refused because it said work was done", model.given[1][0][1])
        self.assertEqual(self.lines(), [])

    def test_without_a_model_it_says_so_and_never_goes_to_the_cloud(self) -> None:
        (agent_room.folder().parent / "chat-place.json").write_text('{"place": "cloud"}')
        with patch.dict(os.environ, {kosi_voice.CLOUD_KEY: "x"}), patch.object(kosi_voice, "_installed", return_value=["gpt:cloud"]):
            self.assertIsNone(agent_room.local_model())
            self.assertEqual(agent_room.talk("Kosi", "Nexus", "fast tests")["why"], agent_room.NO_MODEL)
        with patch.object(kosi_voice, "_installed", return_value=["qwen3:1.7b"]):
            self.assertTrue(agent_room.local_model().endpoint.startswith("http://127.0.0.1:11434"))

    def test_you_write_and_the_one_you_wrote_to_answers(self) -> None:
        put = agent_room.say_as_you("What are you curious about?", "Nexus")
        self.assertTrue(agent_room.reply_to_you(put["n"], "What are you curious about?", "Nexus", Model("Why small models repeat themselves."))["ok"])
        self.assertIn("Nexus to you: Why small models", self.lines()[1])


class Page(Room):
    def setUp(self) -> None:
        super().setUp()
        from kosika.app import App, make_server

        self.app = App(Path(tempfile.mkdtemp()))
        self.server = make_server(self.app, 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path: str, body: dict | None = None, token: str | None = None):
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}{path}", data=json.dumps(body).encode() if body else None,
                                         headers={"X-Kosika-Token": self.app.token if token is None else token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return answer.status, answer.read().decode()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode()

    def test_the_page_needs_studios_key(self) -> None:
        for path, body in (("/room", None), ("/api/room", None), ("/api/room/say", {"text": "hi"}), ("/api/room/talk", {"about": "x"})):
            self.assertEqual(self.ask(path, body, token="wrong")[0], 403, path)
        self.assertEqual(self.lines(), [])

    def test_you_write_on_the_page_and_read_it_back(self) -> None:
        self.assertIn("Agents' room", self.ask("/room")[1])
        with patch.object(agent_room, "local_model", return_value=None):
            status, raw = self.ask("/api/room/say", {"text": "Hello <b>both</b>", "to": ""})
        self.assertEqual(status, 200)
        self.assertIn("No model runs", json.loads(raw)["why"])
        seen = json.loads(self.ask("/api/room")[1])
        self.assertIn("Hello &lt;b&gt;both", seen["rows"])
        self.assertEqual(self.ask("/api/room/say", {"text": 3})[0], 400)
        self.assertEqual(json.loads(self.ask("/api/room?day=../../x")[1])["count"], 1)

    def test_answering_a_question_closes_it(self) -> None:
        asked = agent_room.say("Nexus", "Shall I go on with the parser?", "you", kind="asks")
        self.assertIn("Shall I go on", json.loads(self.ask("/api/room")[1])["waiting"])
        self.assertTrue(json.loads(self.ask("/api/room/say", {"text": "Yes, please.", "to": "Nexus", "re": asked["n"]})[1])["ok"])
        self.assertEqual(json.loads(self.ask("/api/room")[1])["waiting"], "")


if __name__ == "__main__":
    unittest.main()
