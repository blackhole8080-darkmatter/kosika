"""Kosi can simply talk (kosika/kosi_chat.py): what is talk and what is
work, that a talk is followed, and that Kosi is honest with no model."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from typing import Any
from unittest import mock

from kosika import kosi_door, kosi_memory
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

    def test_only_a_window_that_can_show_talk_gets_it(self) -> None:
        with mock.patch.object(kosi_door, "research", return_value={"error": "off"}):
            self.assertEqual(kosi_door.ask("hello there")["tool"], "Research")


if __name__ == "__main__":
    unittest.main()
