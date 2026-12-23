"""Studio's Coders page: the swarm's runs, its to-do list and starting it."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kosika import coders


def _run(work: Path, name: str, request: str, ended: str | None) -> Path:
    folder = work / name
    folder.mkdir()
    (folder / "request.txt").write_text(request, encoding="utf-8")
    if ended is not None:
        why = (
            ""
            if ended == "passed its checks"
            else "\nWhy it did not pass: it changed no file\n"
        )
        (folder / "report.md").write_text(
            f"# {request}\n\n2026-11-16, 90 s, {ended}\n{why}", encoding="utf-8"
        )
        (folder / "change.patch").write_text("diff\n", encoding="utf-8")
    return folder


class CodersTests(unittest.TestCase):
    def setUp(self) -> None:
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        self.work = Path(made.name)
        patcher = mock.patch.dict(
            os.environ, {"KOSIKA_CODER_WORK": str(self.work), "KOSIKA_CODER_TODO": ""}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("KOSIKA_CODER_TODO")

    def test_the_latest_days_runs_are_shown_in_turn_as_the_four_coders(self) -> None:
        _run(self.work, "2026-11-15-9", "an old one", "did not pass")
        _run(self.work, "2026-11-16-1", "add a", "passed its checks")
        _run(self.work, "2026-11-16-2", "add b", "did not pass")
        _run(self.work, "2026-11-16-10", "add c", None)
        _run(self.work, "2026-11-16-3", "add d", None)
        _run(self.work, "2026-11-16-4", "add e", None)
        (self.work / "not-a-run").mkdir()
        view = coders.status()
        self.assertEqual(view["day"], "2026-11-16")
        self.assertEqual(
            [r["run"] for r in view["runs"]],
            [
                "2026-11-16-1",
                "2026-11-16-2",
                "2026-11-16-3",
                "2026-11-16-4",
                "2026-11-16-10",
            ],
        )
        self.assertEqual(
            [r["agent"] for r in view["runs"]],
            ["coder-1", "coder-2", "coder-3", "coder-4", "coder-1"],
        )
        self.assertEqual(
            [r["result"] for r in view["runs"]], ["passed", "did not pass", "", "", ""]
        )
        self.assertEqual(view["runs"][1]["why"], "it changed no file")
        self.assertTrue(view["runs"][0]["patch"])
        self.assertEqual((view["passed"], view["working"]), (1, 3))

    def test_no_runs_yet_is_an_empty_day(self) -> None:
        view = coders.status()
        self.assertEqual((view["day"], view["runs"]), ("", []))

    def test_a_request_is_added_open_once_and_the_list_is_read_by_its_marks(
        self,
    ) -> None:
        (self.work / "queue.md").write_text(
            "# Coders\n\n- [x] add one\n- [!] add two\n- [~] add three\n",
            encoding="utf-8",
        )
        listed = coders.add_request(
            "add a Text method shout() that gives the text in capitals,   giving a Text"
        )
        self.assertEqual(
            [i["state"] for i in listed["items"]], ["passed", "failed", "taken", "open"]
        )
        self.assertEqual(
            listed["items"][-1]["text"],
            "add a Text method shout() that gives the text in capitals, giving a Text",
        )
        with self.assertRaisesRegex(ValueError, "already waiting"):
            coders.add_request(
                "add a Text method shout() that gives the text in capitals, giving a Text"
            )
        with self.assertRaisesRegex(ValueError, "already waiting"):
            coders.add_request("add three")
        with self.assertRaisesRegex(ValueError, "in a sentence"):
            coders.add_request("shout")
        self.assertTrue(
            (self.work / "queue.md")
            .read_text(encoding="utf-8")
            .endswith("giving a Text\n")
        )

    def test_the_swarm_starts_only_with_something_waiting_and_a_swarm_to_start(
        self,
    ) -> None:
        with self.assertRaisesRegex(ValueError, "1 to 4"):
            coders.start(9)
        script = self.work / "agents" / "coder" / "daily" / "daily.py"
        with mock.patch.object(coders, "daily_script", return_value=script):
            with self.assertRaisesRegex(FileNotFoundError, "not here"):
                coders.start(2)
            script.parent.mkdir(parents=True)
            script.write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Nothing is waiting"):
                coders.start(2)
            coders.add_request(
                "add a Text method shout() that gives the text in capitals, giving a Text"
            )
            with mock.patch.object(coders.subprocess, "Popen") as started:
                said = coders.start(4)
        self.assertEqual(said, {"started": 1, "waiting": 1})
        args = started.call_args.args[0]
        self.assertEqual(
            args[1:],
            [str(script), "--todo", str(self.work / "queue.md"), "--swarm", "4"],
        )

    def test_a_run_is_read_whole_and_only_one_that_passed_can_be_kept(self) -> None:
        _run(self.work, "2026-11-16-1", "add a", "passed its checks")
        _run(self.work, "2026-11-16-2", "add b", "did not pass")
        detail = coders.run_detail("2026-11-16-1")
        self.assertEqual(
            (detail["request"], detail["result"], detail["patch"], detail["kept"]),
            ("add a", "passed", "diff\n", ""),
        )
        with self.assertRaises(ValueError):
            coders.run_detail("../etc")
        with self.assertRaisesRegex(ValueError, "Only a run that passed"):
            coders.keep("2026-11-16-2")

    def test_keeping_makes_a_branch_from_studio_pushes_it_and_opens_a_pull_request(
        self,
    ) -> None:
        _run(
            self.work, "2026-11-16-1", "add a Text method shout()", "passed its checks"
        )
        said = []

        def git(args, cwd):
            said.append(args[:2])
            return (
                "https://github.com/x/kosika.git\n"
                if args[:2] == ["remote", "get-url"]
                else ""
            )

        made = mock.Mock(
            returncode=0, stdout="https://github.com/x/kosika/pull/7\n", stderr=""
        )
        with (
            mock.patch.object(coders, "_git", side_effect=git),
            mock.patch.object(coders.subprocess, "run", return_value=made) as gh,
        ):
            kept = coders.keep("2026-11-16-1")
            again = coders.keep("2026-11-16-1")
        self.assertEqual(kept["url"], "https://github.com/x/kosika/pull/7")
        self.assertEqual(again["url"], kept["url"])
        self.assertIn(["clone", "--quiet"], said)
        self.assertIn(["checkout", "--quiet"], said)
        self.assertIn(["push", "--quiet"], said)
        made = [c.args[0] for c in gh.call_args_list if c.args[0][0] == "gh"]
        self.assertEqual(len(made), 1)
        self.assertIn("--base", made[0])
        self.assertEqual(coders.run_detail("2026-11-16-1")["kept"], kept["url"])

    def test_keep_all_puts_every_waiting_change_in_one_pull_request(self) -> None:
        _run(self.work, "2026-11-15-1", "add a", "passed its checks")
        _run(self.work, "2026-11-16-1", "add b", "passed its checks")
        _run(self.work, "2026-11-16-2", "add c", "passed its checks")
        _run(self.work, "2026-11-16-3", "add d", "did not pass")
        (self.work / "2026-11-15-1" / "kept.txt").write_text("old\n", encoding="utf-8")
        self.assertEqual(
            [run["run"] for run in coders.waiting()], ["2026-11-16-1", "2026-11-16-2"]
        )
        self.assertEqual(coders.status()["waiting"], 2)
        said = []

        def git(args, cwd):
            said.append(args[0])
            return "https://github.com/x/kosika.git\n" if args[:2] == ["remote", "get-url"] else ""

        def run(args, **kwargs):
            if args[:2] == ["git", "apply"]:
                # The second change no longer applies on top of the first.
                bad = "2026-11-16-2" in args[-1]
                return mock.Mock(returncode=1 if bad else 0, stdout="", stderr="patch does not apply" if bad else "")
            return mock.Mock(returncode=0, stdout="https://github.com/x/kosika/pull/9\n", stderr="")

        with (
            mock.patch.object(coders, "_git", side_effect=git),
            mock.patch.object(coders.subprocess, "run", side_effect=run) as runs,
        ):
            kept = coders.keep_all()
        self.assertEqual(kept["url"], "https://github.com/x/kosika/pull/9")
        self.assertEqual(kept["kept"], ["2026-11-16-1"])
        self.assertEqual([item["run"] for item in kept["skipped"]], ["2026-11-16-2"])
        self.assertEqual(said.count("push"), 1)
        self.assertEqual(said.count("commit"), 1)
        made = [call.args[0] for call in runs.call_args_list if call.args[0][0] == "gh"]
        self.assertEqual(len(made), 1)
        self.assertIn("1 kept changes", made[0][made[0].index("--title") + 1])
        # The kept one waits no more; the one that did not apply still does.
        self.assertEqual([run["run"] for run in coders.waiting()], ["2026-11-16-2"])

    def test_keep_all_with_nothing_waiting_is_refused(self) -> None:
        _run(self.work, "2026-11-16-1", "add a", "did not pass")
        with self.assertRaises(ValueError):
            coders.keep_all()

    def test_a_fresh_copy_without_a_git_name_signs_as_the_swarm(self) -> None:
        import subprocess

        place = self.work / "copy"
        place.mkdir()
        subprocess.run(["git", "init", "--quiet"], cwd=place, check=True)
        env = {"GIT_CONFIG_GLOBAL": str(self.work / "none"), "GIT_CONFIG_NOSYSTEM": "1"}
        with mock.patch.dict("os.environ", env):
            coders._who(place)
            name = subprocess.run(["git", "config", "user.name"], cwd=place, capture_output=True, text=True)
        self.assertEqual(name.stdout.strip(), "Kosika coder swarm")

    def test_kosi_tells_what_the_swarm_did_in_words(self) -> None:
        view = {"day": "2026-11-25", "waiting": 60, "runs": [
            {"agent": "coder-1", "request": "add Text.shout()", "result": "passed", "why": ""},
            {"agent": "coder-2", "request": "add x", "result": "did not pass", "why": "changed no file"},
            {"agent": "coder-3", "request": "add y", "result": "did not pass", "why": "changed no file"},
            {"agent": "coder-4", "request": "add z", "result": "", "why": ""}]}
        with mock.patch.object(coders, "mascot", lambda agent, state: {"title": "Shilpi the fox"}):
            said = coders.told(view)
        self.assertIn("took 4 requests: 1 passed, 2 did not, and 1 is still working.", said)
        self.assertIn("Shilpi passed: add Text.shout().", said)
        self.assertIn("changed no file (2 of 2)", said)
        self.assertIn("60 passed changes wait for your Keep", said)
        self.assertNotIn("{", said)
        self.assertIn("has not run yet", coders.told({"runs": []}))

    def test_git_missing_or_refused_says_what_to_do(self) -> None:
        with mock.patch.object(coders.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(RuntimeError, "Git is not installed"):
                coders._git(["status"], self.work)
        refused = mock.Mock(returncode=128, stdout="", stderr="fatal: Authentication failed")
        with mock.patch.object(coders.subprocess, "run", return_value=refused):
            with self.assertRaisesRegex(RuntimeError, "gh auth login"):
                coders._git(["push", "--quiet"], self.work)

    def test_a_mascot_is_asked_for_by_name_never_by_path(self) -> None:
        for bad in ("../x", "a b", "", "x" * 41):
            with self.assertRaises(ValueError):
                coders.mascot(bad, "idle")


if __name__ == "__main__":
    unittest.main()


def test_a_studio_outside_a_checkout_keeps_to_kosikas_own_repository(tmp_path, monkeypatch):
    """The installed app runs from a folder that is not a git checkout; its
    Keep must still know where to push, not fail on `git remote`."""
    from kosika import coders

    monkeypatch.delenv("KOSIKA_REPO_URL", raising=False)
    assert coders.origin_of(tmp_path) == coders.KOSIKA_REPO_URL
    monkeypatch.setenv("KOSIKA_REPO_URL", "https://example.invalid/kosika")
    assert coders.origin_of(tmp_path) == "https://example.invalid/kosika"


def test_a_run_is_shown_under_the_coder_that_did_it(tmp_path):
    from kosika import coders

    run = tmp_path / "2026-11-26-3"
    run.mkdir()
    (run / "request.txt").write_text("add x", encoding="utf-8")
    assert coders.run_of(run, 2)["agent"] == coders.SWARM_NAMES[2]
    (run / "agent.txt").write_text(coders.SWARM_NAMES[0] + chr(10), encoding="utf-8")
    assert coders.run_of(run, 2)["agent"] == coders.SWARM_NAMES[0]
    (run / "agent.txt").write_text("someone else", encoding="utf-8")
    assert coders.run_of(run, 2)["agent"] == coders.SWARM_NAMES[2]


def test_any_agent_gets_its_mascot_drawn_without_touching_the_agents_folder(tmp_path, monkeypatch):
    """mascots.kos exports functions only; Studio adds its `picture`
    workflow in memory, so the agents folder is never written."""
    from kosika import coders

    hands = tmp_path / "agents" / "hands"
    hands.mkdir(parents=True)
    source = (
        'export [mascot_alone, title_for, colour_for, kit_colour]\n'
        'fn kit_colour(agent: Text) -> Text { return "" }\n'
        'fn colour_for(agent: Text, kit: Text) -> Text { return "#f5b842" }\n'
        'fn title_for(agent: Text) -> Text {\n'
        '  if agent == "researcher" { return "Inky the octopus" }\n'
        '  return agent\n'
        '}\n'
        'fn mascot_alone(agent: Text, colour: Text, state: Text, size: Number) -> Text {\n'
        '  return f"<svg data-agent=\\"{agent}\\" data-state=\\"{state}\\"></svg>"\n'
        '}\n'
    )
    (hands / "mascots.kos").write_text(source, encoding="utf-8")
    monkeypatch.setenv("KOSIKA_AGENTS_HOME", str(tmp_path))
    monkeypatch.setattr(coders, "_pictures", {})
    drawn = coders.mascot("researcher", "idle")
    assert drawn["title"] == "Inky the octopus"
    assert 'data-agent="researcher"' in drawn["svg"]
    assert coders.mascot("helper", "nonsense")["title"] == "helper"
    assert (hands / "mascots.kos").read_text(encoding="utf-8") == source
    assert sorted(p.name for p in hands.iterdir()) == ["mascots.kos"]
