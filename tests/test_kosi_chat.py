"""Kosi can simply talk (kosika/kosi_chat.py): what is talk and what is
work, that a talk is followed, and that Kosi is honest with no model."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from typing import Any
from unittest import mock

from kosika import kosi_door, kosi_memory, kosi_voice
from kosika.kosi_chat import Talk
from kosika.model import ModelResponse


class Voice:
    """A stand-in model that keeps what it was shown."""

    label = "stand-in"

    def __init__(self, *says: str) -> None:
        self.says, self.seen = list(says), []

    def complete(self, request: Any) -> ModelResponse:
        self.seen.append(str(request))
        return ModelResponse(content=json.dumps({"text": self.says.pop(0)}))


class KosiChatTests(unittest.TestCase):
    def setUp(self) -> None:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        patch = mock.patch.dict(os.environ, {"KOSIKA_KOSI_HOME": home.name})
        patch.start()
        self.addCleanup(patch.stop)

    def test_hello_needs_no_model(self) -> None:
        got = kosi_door.ask("Hello Kosi!", talk=Talk())
        self.assertEqual((got["tool"], got["chat"]["by"]), ("Chat", "words"))

    def test_a_talk_is_followed(self) -> None:
        talk, voice = Talk(), Voice("I'd pick the rings of Saturn.", "Because they are mostly ice.")
        kosi_door.ask("what do you think about space?", talk=talk, think=voice)
        got = kosi_door.ask("why?", talk=talk, think=voice)
        self.assertEqual(got["chat"], {"text": "Because they are mostly ice.", "by": "a model"})
        self.assertIn("rings of Saturn", voice.seen[1])

    def test_a_repeated_reply_is_asked_for_once_more(self) -> None:
        old = "I love how it mixes comic dots with bold colour, so every frame feels printed."
        talk, voice = Talk(), Voice(old, old, "Because the comics came first.")
        kosi_door.ask("what do you think about Spider-Verse?", talk=talk, think=voice)
        got = kosi_door.ask("why?", talk=talk, think=voice)
        self.assertEqual(got["chat"]["text"], "Because the comics came first.")
        self.assertIn("only repeated", voice.seen[2])

    def test_work_is_still_work_and_ends_the_talk(self) -> None:
        talk = Talk()
        kosi_door.ask("hello", talk=talk)
        self.assertTrue(talk.going)
        self.assertEqual(kosi_door.ask("draw me a spiral galaxy", talk=talk)["tool"], "Designs")
        self.assertFalse(talk.going)

    def test_with_no_model_kosi_says_so_and_keeps_no_turn(self) -> None:
        talk = Talk()
        got = kosi_door.ask("how are you?", talk=talk)
        self.assertIn("no model is answering", got["chat"]["text"])
        self.assertEqual(talk.turns, [])
        self.assertEqual(kosi_memory.outcome(got), ("unchecked", "none"))

    def test_the_first_laptop_talk_stays_a_talk(self) -> None:
        """2026-12-23: three of these lines went to a list of abilities, to
        Research and to the Animator."""

        class Lessons:  # helpers, as Kosi sees them; it says what it was given
            asked: list[tuple[str, Any]] = []

            def here(self) -> dict[str, str]:
                return {"animator": "x"}

            def answer(self, text: str, steps: Any, think: Any = None) -> None:
                self.asked.append((text, think))

        talk, lines = Talk(), ["How are you today?", "I'm a bit tired but excited about my anime project", "why?",
                               "what do you think about Spider-Verse animation?", "thanks, that was great"]
        voice, helpers = Voice(*[f"reply {i}" for i in range(5)]), Lessons()
        for i, line in enumerate(lines):
            got = kosi_door.ask(line, talk=talk, think=voice, helpers=helpers)
            self.assertEqual((got["tool"], got["chat"]["text"]), ("Chat", f"reply {i}" if i < 4 else "You're welcome!"), line)
        self.assertEqual(len(voice.seen), 4)  # one model call a line, no more, and none for thanks
        # only a line that could be work is shown to the helpers, with no model
        self.assertEqual(helpers.asked, [(lines[1], None), (lines[2], None)])

    def test_a_slow_model_cannot_hold_kosi_for_minutes(self) -> None:
        from kosika.model import ModelProviderError

        class Slow:
            timeout, calls = 120.0, 0

            def complete(self, _request: Any) -> None:
                Slow.calls += 1
                clock[0] += self.timeout  # what a silent server costs
                raise ModelProviderError("too slow")

        clock, slow = [0.0], Slow()
        with mock.patch.object(kosi_voice.time, "monotonic", lambda: clock[0]):
            got = kosi_door.ask("how are you?", talk=Talk(), think=kosi_voice.Hurried(slow))
        self.assertIn("in time", got["chat"]["text"])
        self.assertEqual((clock[0], Slow.calls), (kosi_voice.THINK_SECONDS, 1))
        self.assertEqual(slow.timeout, 120.0)  # Studio's own model is untouched

    def test_research_that_read_nothing_claims_nothing(self) -> None:
        empty = {"text": "I could not read anything for that.", "read": "", "mode": "quick"}
        with mock.patch.object(kosi_door, "research", return_value=empty):
            got = kosi_door.ask("zebra taxation of 1804")
        said = " ".join(s["label"] for s in got["steps"])
        self.assertIn("nothing to judge", said)
        self.assertNotIn("judged every claim", said)

    def test_only_a_window_that_can_show_talk_gets_it(self) -> None:
        with mock.patch.object(kosi_door, "research", return_value={"error": "off"}):
            self.assertEqual(kosi_door.ask("hello there")["tool"], "Research")


if __name__ == "__main__":
    unittest.main()
