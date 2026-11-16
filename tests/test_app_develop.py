"""The Studio section for the develop board, and the one button that commits.

git is faked, so what is tested is the decision: which board the page finds
from where it was opened, who may land a patch, and what landing leaves behind.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

from kosika import develop
from kosika.app import AppError
from tests.test_app import Fixture
from tests.test_develop import FakeRunner


class DevelopSectionTests(Fixture):
    def setUp(self) -> None:
        super().setUp()
        # The app is opened on the agents; the tree being developed is above it.
        self.repo = self.root.parent
        state = self.repo / develop.STATE
        (state / "patches").mkdir(parents=True)
        (self.repo / ".git").mkdir()
        self.patch = state / "patches" / "kept.patch"
        self.patch.write_text("diff --git a/kosika/x.py b/kosika/x.py\n", encoding="utf-8")
        board = {
            "at": "2026-11-16 22:00:00",
            "tasks": [
                {
                    "id": "green1",
                    "kind": "unimplemented",
                    "title": "unimplemented: add_fact",
                    "path": "kosika/memory_tiers.py",
                    "line": 54,
                    "status": "green",
                    "worker": "worker-1",
                    "at": "2026-11-16 21:59:00",
                    "patch": str(self.patch),
                    "note": "kept 1",
                },
                {
                    "id": "red1",
                    "kind": "unimplemented",
                    "title": "unimplemented: something else",
                    "path": "kosika/other.py",
                    "line": 3,
                    "status": "red",
                    "worker": "worker-2",
                    "at": "2026-11-16 21:59:30",
                    "patch": "",
                    "note": "the gate failed",
                },
                {
                    "id": "open1",
                    "kind": "roadmap",
                    "title": "Design typed agent roles",
                    "path": "docs/ROADMAP.md",
                    "line": 1,
                    "status": "open",
                    "worker": "",
                    "at": "",
                    "patch": "",
                    "note": "",
                },
            ],
        }
        (state / "board.json").write_text(json.dumps(board), encoding="utf-8")
        self.studio = self.app()
        self.addCleanup(self.studio.close)
        self.runner = FakeRunner()
        fake = mock.patch.object(develop, "LocalRunner", lambda **_options: self.runner)
        fake.start()
        self.addCleanup(fake.stop)

    def test_the_panel_finds_the_board_above_where_it_was_opened(self) -> None:
        view = self.studio.develop_board()

        assert view["root"] == str(self.repo.resolve())
        assert view["total"] == 3
        assert len(view["tasks"]) == 3
        assert view["by_status"] == {"open": 1, "red": 1, "green": 1}
        assert view["waiting"] == 1
        assert view["patches"] == 1

    def test_the_board_shows_what_each_task_is_and_how_it_ended(self) -> None:
        tasks = {task["id"]: task for task in self.studio.develop_board()["tasks"]}

        assert tasks["green1"]["worker"] == "worker-1"
        assert tasks["red1"]["note"] == "the gate failed"
        assert tasks["open1"]["status"] == "open"

    def test_landing_puts_the_patch_in_and_commits_it(self) -> None:
        done = self.studio.land_develop({"task": "green1", "allow": True})

        assert done["committed"] is True
        assert done["patch"] == str(self.patch)
        applied = [call for call in self.runner.calls if call[1][:1] == ("apply",)]
        assert applied, "the patch should have been applied"
        # Only what the patch names is staged: nothing sweeps the tree in.
        assert any(call[1][:2] == ("apply", "--index") for call in self.runner.calls)
        assert not any(call[1][:1] == ("add",) for call in self.runner.calls)
        assert any(call[1][:1] == ("commit",) for call in self.runner.calls)
        board = develop.Board(self.repo / develop.STATE / "board.json")
        assert next(task for task in board.tasks if task["id"] == "green1")["status"] == "landed"

    def test_a_patch_saved_with_windows_line_endings_still_lands(self) -> None:
        self.patch.write_bytes(
            b"diff --git a/x b/x\r\n--- a/x\r\n+++ b/x\r\n@@ -1 +1 @@\r\n-a\r\n+b\r\n"
        )

        self.studio.land_develop({"task": "green1", "allow": True})

        handed = [
            call[1][2]
            for call in self.runner.calls
            if call[1][:1] == ("apply",) and call[1][1] == "--check"
        ]
        assert handed and b"\r\n" not in Path(handed[0]).read_bytes()

    def test_landing_needs_your_yes(self) -> None:
        with self.assertRaises(AppError) as refused:
            self.studio.land_develop({"task": "green1"})

        assert refused.exception.status == 403
        assert not [call for call in self.runner.calls if call[1][:1] == ("apply",)]

    def test_a_task_that_kept_nothing_cannot_land(self) -> None:
        with self.assertRaises(AppError) as refused:
            self.studio.land_develop({"task": "red1", "allow": True})

        assert "no kept patch" in str(refused.exception)

    def test_a_task_nobody_has_heard_of_cannot_land(self) -> None:
        with self.assertRaises(AppError) as refused:
            self.studio.land_develop({"task": "nope", "allow": True})

        assert "no task 'nope'" in str(refused.exception)

    def test_a_patch_that_does_not_apply_is_refused_before_touching_anything(self) -> None:
        self.runner.git_results[("apply", "--check")] = (1, "", "error: patch does not apply")

        with self.assertRaises(AppError) as refused:
            self.studio.land_develop({"task": "green1", "allow": True})

        assert "does not apply" in str(refused.exception)
        assert not any(call[1][:1] == ("commit",) for call in self.runner.calls)

    def test_looking_for_work_asks_nothing_and_names_the_board(self) -> None:
        found = self.studio.survey_develop()

        assert found["tasks"] >= 1
        assert Path(found["board"]).name == "board.json"
