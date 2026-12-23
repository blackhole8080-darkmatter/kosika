"""Where Kosi's own words come from (kosika/kosi_voice.py): this laptop
unless you said yes to the cloud, and never through the router."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from kosika import kosi_door, kosi_voice
from kosika.app import App
from kosika.kosi_gate import GateError
from kosika.model import ModelProviderError, OpenAICompatibleProvider


class KosiVoiceTests(unittest.TestCase):
    def setUp(self) -> None:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        patch = mock.patch.dict(os.environ, {"KOSIKA_KOSI_HOME": str(self.home / "kosi"), "GROQ_API_KEY": "test-key"})
        patch.start()
        self.addCleanup(patch.stop)
        here = mock.patch.object(kosi_voice, "_installed", return_value=["nomic-embed-text", "qwen2.5-coder:7b", "qwen2.5-coder:3b"])
        here.start()
        self.addCleanup(here.stop)

    def app(self, bound: Any = None) -> App:
        return App(self.home, bind_models=lambda _p: {"kosi_picker": bound} if bound else {}, allow_folder=self.home)

    def endpoints(self, app: App) -> list[str]:
        return [m.endpoint for m in kosi_door.thinker(app)._models]

    def test_the_laptop_is_the_default_even_with_a_key_and_a_router(self) -> None:
        router = OpenAICompatibleProvider("http://127.0.0.1:8791/v1", "kosika-virtual")
        for bound in (None, router, OpenAICompatibleProvider("https://api.example.com/v1", "far"),
                      OpenAICompatibleProvider("http://127.0.0.1:11434", "gpt-oss:120b-cloud", protocol="ollama")):
            self.assertEqual(self.endpoints(self.app(bound)), ["http://127.0.0.1:11434/api/chat"])
        self.assertEqual(kosi_door.thinker(self.app(router)).model, "qwen2.5-coder:3b")

    def test_a_local_model_studio_was_started_with_is_kept(self) -> None:
        mine = OpenAICompatibleProvider("http://localhost:11434", "gemma3:4b", protocol="ollama")
        self.assertEqual(kosi_door.thinker(self.app(mine)).model, "gemma3:4b")

    def test_a_talker_is_chosen_before_a_coder_and_a_cloud_name_never(self) -> None:
        self.assertEqual(kosi_voice.local_model(["qwen2.5-coder:3b", "gemma3:4b", "qwen3:1.7b"]), "qwen3:1.7b")
        self.assertEqual(kosi_voice.local_model(["qwen3-coder:480b-cloud", "nomic-embed-text"]), "")

    def test_no_model_here_means_none(self) -> None:
        with mock.patch.object(kosi_voice, "_installed", return_value=[]):
            self.assertIsNone(kosi_door.thinker(self.app()))

    def test_the_cloud_needs_your_yes_once_and_goes_off_at_once(self) -> None:
        app = self.app()
        gate = app.kosi_gate()
        card = gate.propose("chat.place", {"place": "cloud"})
        self.assertIn("go to Groq", card["ask"])
        self.assertEqual(kosi_voice.place(), "laptop")  # a card alone changes nothing
        gate.answer(card["id"], False, card["action"], card["params"])
        self.assertEqual(kosi_voice.place(), "laptop")
        card = gate.propose("chat.place", {"place": "cloud"})
        gate.answer(card["id"], True, card["action"], card["params"])
        self.assertEqual(app.model_health()["chat"], "cloud")
        self.assertEqual(self.endpoints(app), ["https://api.groq.com/openai/v1/chat/completions", "http://127.0.0.1:11434/api/chat"])
        app.chat_on_laptop()
        self.assertEqual(self.endpoints(app), ["http://127.0.0.1:11434/api/chat"])

    def test_without_the_key_the_cloud_is_refused_plainly(self) -> None:
        kosi_voice.put("cloud")
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            self.assertEqual(kosi_voice.place(), "laptop")
            with self.assertRaisesRegex(GateError, "GROQ_API_KEY"):
                self.app().kosi_gate().propose("chat.place", {"place": "cloud"})

    def test_a_broken_setting_means_the_laptop(self) -> None:
        kosi_voice.put("laptop")
        for broken in ("{", "[]", '{"place": "moon"}'):
            kosi_voice._file().write_text(broken, encoding="utf-8")
            self.assertEqual(kosi_voice.place(), "laptop")

    def test_groq_is_asked_as_it_wants_and_the_laptop_is_the_spare(self) -> None:
        sent: list[tuple[str, dict[str, Any]]] = []

        class Answer:
            def __enter__(self) -> "Answer":
                return self

            def __exit__(self, *_: Any) -> None: ...

            def read(self) -> bytes:
                return json.dumps({"message": {"role": "assistant", "content": '{"text": "Hello from here."}'}, "done": True}).encode()

        def urlopen(request: Any, timeout: float) -> Answer:
            sent.append((request.full_url, json.loads(request.data)))
            if "groq" in request.full_url:
                raise OSError("no internet")
            return Answer()

        kosi_voice.put("cloud")
        think = kosi_door.thinker(self.app())
        from kosika.kosi_chat import Talk

        with mock.patch.object(kosi_voice.urllib.request, "urlopen", urlopen):
            got = kosi_door.ask("how are you?", talk=Talk(), think=think)
        self.assertEqual(got["chat"]["text"], "Hello from here.")
        self.assertEqual([url.split("/")[2] for url, _ in sent], ["api.groq.com", "127.0.0.1:11434"])
        self.assertEqual(sent[0][1]["reasoning_effort"], "low")
        self.assertNotIn("think", sent[0][1])
        self.assertNotIn("reasoning_effort", sent[1][1])
        self.assertIn("this laptop's model", got["steps"][-1]["label"])

    def test_all_models_failing_is_an_error_not_a_guess(self) -> None:
        class Broken:
            def complete(self, _r: Any) -> None:
                raise ModelProviderError("down")

        with self.assertRaisesRegex(ModelProviderError, "down"):
            kosi_voice.Hurried(Broken(), Broken()).complete(None)


if __name__ == "__main__":
    unittest.main()
