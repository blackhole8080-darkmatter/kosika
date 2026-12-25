"""`kosika start`: one command, no options, nothing granted."""

from __future__ import annotations

import tempfile
import unittest
import unittest.mock
from unittest import mock
from pathlib import Path

from kosika import app as studio
from kosika.agents_home import FETCH
from kosika.cli import build_parser
from kosika.quickstart import STARTERS, choose_model, one_model_warning, start_plan

GB = 1024**3
INSTALLED = [
    {"name": "nomic-embed-text:latest", "size": 274 * 1024**2},
    {"name": "qwen2.5:1.5b", "size": 1 * GB},
    {"name": "qwen2.5:7b", "size": 5 * GB},
    {"name": "gemma3:1b", "size": 1 * GB},
]


class QuickstartTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.folder = Path(self._dir.name) / "KosikaAgents"

    def test_a_new_folder_gets_starter_agents_that_check(self) -> None:
        arguments, lines = start_plan(self.folder, INSTALLED)
        self.assertEqual(
            sorted(p.name for p in self.folder.iterdir()), sorted(STARTERS)
        )
        cards = studio.App(self.folder).overview()["agents"]
        self.assertEqual(len(cards), len(STARTERS))
        self.assertFalse(any(card.get("error") for card in cards), cards)
        self.assertIn(
            f"{len(STARTERS)} starter agents were made for you", "\n".join(lines)
        )
        self.assertEqual(arguments[:2], ["studio", str(self.folder)])

    def test_it_picks_an_installed_model_and_turns_on_search_by_meaning(self) -> None:
        arguments, lines = start_plan(self.folder, INSTALLED)
        self.assertEqual(
            arguments[2:],
            [
                "--model",
                "qwen2.5:7b",
                "--model-protocol",
                "ollama",
                "--embed-model",
                "nomic-embed-text",
            ],
        )
        told = "\n".join(lines)
        self.assertIn("Model: qwen2.5:7b", told)
        self.assertIn("Search by meaning: on, with nomic-embed-text", told)

    def test_it_grants_nothing(self) -> None:
        arguments, lines = start_plan(self.folder, INSTALLED)
        for grant in (
            "--allow-folder",
            "--allow-shell",
            "--allow-site",
            "--in-session",
            "--mcp",
        ):
            self.assertNotIn(grant, arguments)
        self.assertIn("Granted: nothing.", "\n".join(lines))
        self.assertIn("open Permissions in Studio", "\n".join(lines))
        # The arguments are an ordinary studio command.
        parsed = build_parser().parse_args(arguments)
        self.assertEqual(parsed.command, "studio")
        self.assertIsNone(parsed.allow_folder)
        self.assertFalse(parsed.allow_shell)

    def test_without_a_model_studio_still_opens_and_says_how_to_get_one(self) -> None:
        arguments, lines = start_plan(self.folder, None)
        self.assertEqual(arguments, ["studio", str(self.folder)])
        self.assertIn("ollama pull qwen2.5:7b", "\n".join(lines))
        none_chat, lines = start_plan(self.folder, [INSTALLED[0]])
        self.assertEqual(none_chat, ["studio", str(self.folder)])
        self.assertIn("has no chat model installed", "\n".join(lines))

    def test_an_existing_folder_is_left_as_it_is(self) -> None:
        self.folder.mkdir()
        (self.folder / "mine.kos").write_text(
            "record A { n: Number }\n", encoding="utf-8"
        )
        _, lines = start_plan(self.folder, INSTALLED)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["mine.kos"])
        self.assertNotIn("were made for you", "\n".join(lines))

    def test_choosing_a_model(self) -> None:
        self.assertEqual(choose_model(INSTALLED), "qwen2.5:7b")
        # Nothing preferred: the largest that is not too large.
        others = [
            {"name": "huge:70b", "size": 40 * GB},
            {"name": "small:2b", "size": 2 * GB},
            {"name": "mid:6b", "size": 5 * GB},
        ]
        self.assertEqual(choose_model(others), "mid:6b")
        self.assertEqual(choose_model([others[0]]), "huge:70b")
        self.assertIsNone(choose_model([INSTALLED[0]]))

    def test_it_warns_when_only_one_model_may_be_loaded(self) -> None:
        self.assertEqual(one_model_warning(None), [])
        self.assertEqual(one_model_warning("3"), [])
        told = "\n".join(one_model_warning(" 1 "))
        self.assertIn("OLLAMA_MAX_LOADED_MODELS=1", told)
        self.assertIn("set it to 2", told)
        with unittest.mock.patch.dict("os.environ", {"OLLAMA_MAX_LOADED_MODELS": "1"}):
            _, lines = start_plan(self.folder, INSTALLED)
            self.assertIn("Slow: Ollama is set to keep only one", "\n".join(lines))
            # It is only about search by meaning: with no embedding model
            # installed, nothing is said.
            _, quiet = start_plan(self.folder, [INSTALLED[2]])
            self.assertNotIn("Slow:", "\n".join(quiet))
        with unittest.mock.patch.dict("os.environ", {"OLLAMA_MAX_LOADED_MODELS": "2"}):
            _, lines = start_plan(self.folder, INSTALLED)
            self.assertNotIn("Slow:", "\n".join(lines))

    def test_the_command_exists(self) -> None:
        parsed = build_parser().parse_args(["start"])
        self.assertEqual(parsed.command, "start")
        self.assertIsNone(parsed.folder)


if __name__ == "__main__":
    unittest.main()


class RouterStartTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.folder = Path(self._dir.name) / "KosikaAgents"

    def test_with_the_router_running_every_model_it_knows_is_used(self) -> None:
        from kosika.quickstart import OLLAMA, ROUTER, ROUTER_MODEL

        arguments, lines = start_plan(self.folder, INSTALLED, router=True)
        self.assertEqual(arguments[2:4], ["--model", ROUTER_MODEL])
        self.assertIn("--model-url", arguments)
        self.assertEqual(arguments[arguments.index("--model-url") + 1], ROUTER)
        self.assertNotIn("--model-protocol", arguments)
        # Search by meaning still asks Ollama, not the router.
        self.assertEqual(arguments[arguments.index("--embed-url") + 1], OLLAMA)
        self.assertIn("Kosika's router", "\n".join(lines))
        parsed = build_parser().parse_args(arguments)
        self.assertEqual(parsed.embed_url, OLLAMA)
        self.assertEqual(parsed.model_timeout, 240)

    def test_ollama_is_started_only_when_installed_and_not_running(self) -> None:
        from kosika import quickstart

        with (
            mock.patch.object(quickstart, "installed_models", return_value=[]),
            mock.patch.object(quickstart.subprocess, "Popen") as popen,
        ):
            self.assertEqual(quickstart.wake_ollama(), "")
        popen.assert_not_called()
        with (
            mock.patch.object(quickstart, "installed_models", return_value=None),
            mock.patch.object(quickstart.shutil, "which", return_value=None),
            mock.patch.object(quickstart.subprocess, "Popen") as popen,
        ):
            self.assertIn("not installed", quickstart.wake_ollama())
        popen.assert_not_called()
        answers = iter([None, None, []])
        with (
            mock.patch.object(quickstart, "installed_models", side_effect=lambda **k: next(answers)),
            mock.patch.object(quickstart.shutil, "which", return_value="/usr/bin/ollama"),
            mock.patch.object(quickstart.subprocess, "Popen") as popen,
            mock.patch.object(quickstart.time, "sleep"),
        ):
            self.assertIn("started it", quickstart.wake_ollama())
        self.assertEqual(popen.call_args.args[0], ["/usr/bin/ollama", "serve"])


def test_opening_studio_does_not_wait_long_for_the_model_router(tmp_path, monkeypatch):
    """On Windows each try at a closed port takes about a second, so counting
    tries kept Studio's window empty for over a minute."""
    from kosika import ai_page, quickstart

    script = tmp_path / "models" / "learning_router.py"
    script.parent.mkdir()
    script.write_text("import time; time.sleep(60)", encoding="utf-8")
    clock = [0.0]

    def pause(seconds: float) -> None:
        clock[0] += seconds

    def refused(*_: object) -> bool:
        pause(1.0)
        return False

    router = mock.Mock(**{"poll.return_value": None})
    monkeypatch.setattr(ai_page, "ai_agents", lambda: tmp_path)
    monkeypatch.setattr(ai_page, "router_up", refused)
    monkeypatch.setattr(ai_page.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ai_page.time, "sleep", pause)
    monkeypatch.setattr(ai_page.subprocess, "Popen", lambda *_, **__: router)
    assert ai_page.start_router(5.0) == ai_page.ROUTER_STARTING
    assert clock[0] < 8

    # One that stops at once is not waited for.
    clock[0], router.poll.return_value = 0.0, 1
    assert "stopped as it started" in ai_page.start_router(5.0)
    assert clock[0] < 3

    # One still starting is used; one that could not start is not.
    monkeypatch.setattr(quickstart, "wake_ollama", lambda wait: "")
    monkeypatch.setattr(quickstart, "_answers", lambda port: False)
    monkeypatch.setattr(quickstart, "wake_router", lambda wait: ai_page.ROUTER_STARTING)
    assert quickstart.wake_models(5.0) == ([ai_page.ROUTER_STARTING], True)
    monkeypatch.setattr(quickstart, "wake_router", lambda wait: "It is not there.")
    assert quickstart.wake_models(5.0) == (["It is not there."], False)

    # A plain install never had a router: the newcomer is not told about it.
    absent = f"Kosika's model router is not at X. {FETCH}"
    monkeypatch.setattr(quickstart, "wake_router", lambda wait: absent)
    monkeypatch.setattr(quickstart, "wake_ollama", lambda wait: quickstart.NO_OLLAMA)
    assert quickstart.wake_models(5.0) == ([], False)
    monkeypatch.setattr(quickstart, "wake_router", lambda wait: "It is not there.")

    # With no router, a slow Ollama is given longer: it is the only model.
    waits = []

    def slow_ollama(wait: float, started: bool = False) -> str:
        waits.append((wait, started))
        return "Ollama was not running, so Studio started it." if started else quickstart.OLLAMA_STARTING

    monkeypatch.setattr(quickstart, "wake_ollama", slow_ollama)
    assert "started it" in quickstart.wake_models(5.0)[0][0]
    assert waits == [(5.0, False), (quickstart.ONLY_OLLAMA_SECONDS, True)]
    monkeypatch.setattr(quickstart, "wake_router", lambda wait: "")
    monkeypatch.setattr(quickstart, "_answers", lambda port: True)
    assert quickstart.wake_models(5.0) == ([quickstart.OLLAMA_STARTING], True)
    assert len(waits) == 3


def test_the_router_finds_the_modules_beside_it_in_the_installed_python(tmp_path):
    """-I leaves the script's folder out, as the installed app's Python does."""
    import subprocess
    import sys

    from kosika.ai_page import RUN_SCRIPT

    (tmp_path / "beside_it.py").write_text("SAID = 'found'", encoding="utf-8")
    script = tmp_path / "router.py"
    script.write_text(
        "import sys, beside_it\nif __name__ == '__main__': print(beside_it.SAID, sys.argv[1:])", encoding="utf-8"
    )
    plain = subprocess.run([sys.executable, "-I", str(script)], capture_output=True, text=True)
    assert "beside_it" in plain.stderr
    ran = subprocess.run([sys.executable, "-I", "-c", RUN_SCRIPT, str(script)], capture_output=True, text=True)
    assert ran.stdout.strip() == "found []", ran.stderr


def test_the_installed_studio_finds_kosika_agents_through_its_settings(tmp_path, monkeypatch):
    """The installed app runs from its own folder, with no kosika-agents
    beside it: the agents_home its settings.json names is used."""
    import json

    from kosika import agents_home as homes

    monkeypatch.delenv("KOSIKA_AGENTS_HOME", raising=False)
    monkeypatch.setattr(homes, "KOSIKA_HOME", tmp_path / "Programs" / "app")
    agents = tmp_path / "projects" / "kosika-agents"
    (agents / "agents" / "assistant").mkdir(parents=True)
    (agents / "agents" / "assistant" / "main.kos").write_text("// Kosi", encoding="utf-8")
    settings = tmp_path / "Local" / "Kosika Studio"
    settings.mkdir(parents=True)
    (settings / "settings.json").write_text(json.dumps({"agents_home": str(agents)}), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert homes.agents_home() == agents.resolve()


def test_studio_opens_the_agents_with_kosi_when_they_are_here(tmp_path, monkeypatch):
    from kosika import quickstart

    agents = tmp_path / "kosika-agents"
    (agents / "agents" / "assistant").mkdir(parents=True)
    (agents / "agents" / "assistant" / "main.kos").write_text("// Kosi", encoding="utf-8")
    monkeypatch.setenv("KOSIKA_AGENTS_HOME", str(agents))
    assert quickstart.default_folder() == (agents / "agents").resolve()
    monkeypatch.setenv("KOSIKA_AGENTS_HOME", str(tmp_path / "nowhere"))
    assert quickstart.default_folder().name == "KosikaAgents"
