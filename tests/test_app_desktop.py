"""The Studio section for the desktop: what it lists, what it refuses, what it learns.

The hands are faked here, so the page can be tested without moving a pointer.
"""

from __future__ import annotations

import os
from unittest import mock

from kosika import doing, glow
from kosika.app import AppError
from tests.test_app import Fixture


class FakeHands:
    def __init__(self, folder=None, **_options) -> None:
        self.folder = folder
        self.script = None

    def run(self, step: doing.Step) -> doing.Step:
        step.ok, step.said = True, f"did {step.verb}"
        return step


class DesktopSectionTests(Fixture):
    def setUp(self) -> None:
        super().setUp()
        self.home = self.root.parent / "doing"
        self.lights = self.root.parent / "glow"
        os.environ["KOSIKA_DOING_HOME"] = str(self.home)
        os.environ["KOSIKA_GLOW_HOME"] = str(self.lights)
        self.addCleanup(os.environ.pop, "KOSIKA_DOING_HOME", None)
        self.addCleanup(os.environ.pop, "KOSIKA_GLOW_HOME", None)
        self.studio = self.app()
        self.addCleanup(self.studio.close)
        self.hands = mock.patch.object(doing, "Hands", FakeHands)
        self.hands.start()
        self.addCleanup(self.hands.stop)

    def teach(self, request: str = "say hello in notepad", steps: list[str] | None = None) -> dict:
        return self.studio.teach_desktop(
            {
                "request": request,
                "steps": steps or ["open notepad", "type-into notepad hello"],
                "allow": True,
            }
        )

    def test_the_panel_begins_with_nothing_learned(self) -> None:
        view = self.studio.desktop()

        assert view["recipes"] == []
        assert view["working"] == []
        assert "click-on" in view["verbs"]
        assert "notepad" in view["programs"]

    def test_showing_it_once_puts_it_in_the_panel(self) -> None:
        done = self.teach()

        assert done["learned"] is True
        assert [step["step"] for step in done["steps"]] == [
            "open notepad",
            "type-into notepad hello",
        ]
        recipe, = self.studio.desktop()["recipes"]
        assert recipe["request"] == "say hello in notepad"
        assert recipe["steps"] == ["open notepad", "type-into notepad hello"]
        assert recipe["used"] == 1

    def test_doing_it_from_the_panel_takes_the_same_steps(self) -> None:
        self.teach()

        done = self.studio.do_desktop({"request": "say hello in notepad", "allow": True})

        assert [step["ok"] for step in done["steps"]] == [True, True]
        assert self.studio.desktop()["recipes"][0]["used"] == 2

    def test_a_request_it_was_never_shown_is_refused_with_what_it_knows(self) -> None:
        self.teach()

        with self.assertRaises(AppError) as refused:
            self.studio.do_desktop({"request": "book a flight", "allow": True})

        assert refused.exception.status == 404
        assert "has not done 'book a flight'" in str(refused.exception)
        assert "say hello in notepad" in str(refused.exception)

    def test_the_panel_does_not_act_without_a_yes(self) -> None:
        for call in (
            lambda: self.studio.teach_desktop({"request": "x", "steps": ["open notepad"]}),
            lambda: self.studio.do_desktop({"request": "x"}),
        ):
            with self.assertRaises(AppError) as refused:
                call()
            assert refused.exception.status == 403
            assert "only after you allow it" in str(refused.exception)

    def test_a_step_that_is_not_a_power_is_refused_before_anything_moves(self) -> None:
        with self.assertRaises(AppError) as refused:
            self.teach(steps=["open powershell"])

        assert "does not open 'powershell'" in str(refused.exception)
        assert self.studio.desktop()["recipes"] == []

    def test_a_request_with_no_steps_is_refused(self) -> None:
        with self.assertRaises(AppError):
            self.studio.teach_desktop({"request": "something", "steps": [], "allow": True})

    def test_the_panel_says_who_is_working_and_in_which_colour(self) -> None:
        glow.heartbeat("Kosika")
        glow.heartbeat("coder")

        working = {agent["name"]: agent for agent in self.studio.desktop()["working"]}

        assert set(working) == {"Kosika", "coder"}
        assert working["Kosika"]["colour"] == "#ff7a00"
        assert working["coder"]["colour"].startswith("#")
        assert working["coder"]["colour"] != working["Kosika"]["colour"]

    def test_forgetting_takes_it_out_of_the_panel(self) -> None:
        self.teach()

        gone = self.studio.forget_desktop({"request": "say hello in notepad"})

        assert gone["forgotten"] == 1
        assert self.studio.desktop()["recipes"] == []
