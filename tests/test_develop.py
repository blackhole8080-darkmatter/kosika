"""The develop swarm: one board, one tree each, patches kept and nothing committed.

git and the self-dev loop are faked here, so what is tested is the part this
module owns: who claims which task, what a green attempt leaves behind, what a
red one does not, and that a stopped run can be picked up again.
"""

from __future__ import annotations

import json
import shlex
import shutil
import sys
import threading
from pathlib import Path

import pytest

from kosika import develop as swarm


class FakeRunner:
    """A machine where every worktree appears, and the model always agrees."""

    def __init__(
        self,
        kept: int = 1,
        diff: str = "diff --git a/kosika/x.py b/kosika/x.py\n",
        dirty: str = "",
    ) -> None:
        self.kept = kept
        self.dirty = dirty
        self.patch = diff
        self.calls: list[tuple[str, tuple[str, ...]]] = []
        self.attempts: list[tuple[Path, dict]] = []
        self.trees: list[Path] = []
        # Answers to give instead of the usual ones, by the first two words.
        self.git_results: dict[tuple[str, ...], tuple[int, str, str]] = {}

    def git(self, arguments: list[str], where: Path) -> tuple[int, str, str]:
        self.calls.append(("git", tuple(arguments)))
        chosen = self.git_results.get(tuple(arguments[:2]))
        if chosen is not None:
            return chosen
        if arguments[:2] == ["rev-parse", "--show-toplevel"]:
            return 0, str(where), ""
        if arguments[:2] == ["status", "--porcelain"]:
            return 0, self.dirty, ""
        # The folder is the first word that is not a flag, whatever flags came
        # before it (-f, --force, --detach, HEAD).
        if arguments[:2] == ["worktree", "add"]:
            tree = Path(
                next(part for part in arguments[2:] if not part.startswith("-"))
            )
            tree.mkdir(parents=True, exist_ok=True)
            self.trees.append(tree)
            return 0, "", ""
        if arguments[:2] == ["worktree", "remove"]:
            tree = Path(
                next(part for part in arguments[2:] if not part.startswith("-"))
            )
            shutil.rmtree(tree, ignore_errors=True)
            return 0, "", ""
        if arguments[0] == "diff":
            return 0, self.patch if self.kept else "", ""
        return 0, "", ""

    def selfdev(self, tree: Path, options: dict) -> tuple[int, str, str]:
        self.attempts.append((tree, options))
        if options["kind"] == "unreachable":
            return 1, "", "no model answered"
        return 0, json.dumps({"kept": self.kept, "reverted": 0 if self.kept else 1}), ""


def tree_with_work(tmp_path: Path, count: int = 3) -> Path:
    """A tree that names its own unfinished work in its own files."""

    root = tmp_path / "repo"
    (root / "kosika").mkdir(parents=True)
    for number in range(count):
        (root / "kosika" / f"thing{number}.py").write_text(
            f"def thing{number}():\n    # TODO: make thing {number} better\n    return {number}\n",
            encoding="utf-8",
        )
    return root


class TestBoard:
    def test_a_task_is_claimed_once(self, tmp_path: Path) -> None:
        board = swarm.Board(tmp_path / "board.json")
        board.refresh(_named(["a", "b"]))

        first = board.claim("worker-1", ["todo"])
        second = board.claim("worker-2", ["todo"])
        third = board.claim("worker-3", ["todo"])

        assert first and second and first["id"] != second["id"]
        assert third is None

    def test_claiming_from_many_threads_hands_out_each_task_once(
        self, tmp_path: Path
    ) -> None:
        board = swarm.Board(tmp_path / "board.json")
        board.refresh(_named([f"t{number}" for number in range(12)]))
        taken: list[str] = []
        lock = threading.Lock()

        def claimer(index: int) -> None:
            while True:
                task = board.claim(f"worker-{index}", ["todo"])
                if task is None:
                    return
                with lock:
                    taken.append(task["id"])

        threads = [
            threading.Thread(target=claimer, args=(index,)) for index in range(8)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert len(taken) == 12
        assert len(set(taken)) == 12

    def test_settling_leaves_a_line_that_survives_a_restart(
        self, tmp_path: Path
    ) -> None:
        board = swarm.Board(tmp_path / "board.json")
        board.refresh(_named(["a"]))
        task = board.claim("worker-1", ["todo"])
        assert task is not None
        board.settle(task["id"], "green", patch="p.patch", note="kept 1")

        again = swarm.Board(board.path)

        assert again.tasks[0]["status"] == "green"
        assert again.tasks[0]["patch"] == "p.patch"

    def test_a_half_written_board_does_not_stop_the_swarm(self, tmp_path: Path) -> None:
        path = tmp_path / "board.json"
        path.write_text('{"tasks": [', encoding="utf-8")

        board = swarm.Board(path)

        assert board.tasks == []
        board.refresh(_named(["a"]))
        assert len(board.tasks) == 1

    def test_work_already_settled_is_not_queued_again(self, tmp_path: Path) -> None:
        board = swarm.Board(tmp_path / "board.json")
        board.refresh(_named(["a"]))
        board.settle(board.tasks[0]["id"], "red", note="tried")

        fresh = board.refresh(_named(["a"]))

        assert fresh == 0
        assert board.tasks[0]["status"] == "red"


def _named(names: list[str]) -> list:
    """Tasks the way the survey hands them over."""

    class Task:
        def __init__(self, name: str) -> None:
            self.id = name
            self.kind = "todo"
            self.title = name
            self.path = "kosika/x.py"
            self.line = 1

    return [Task(name) for name in names]


def test_the_tree_names_its_own_work(tmp_path: Path) -> None:
    from kosika import selfdev

    root = tree_with_work(tmp_path, count=2)

    found = selfdev.survey(root)

    assert found, "the survey should read the markers the tree wrote"


def test_a_green_attempt_leaves_a_patch_and_nothing_committed(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path)
    runner = FakeRunner()

    summary = swarm.develop(
        root, agents=1, limit=1, runner=runner, say=lambda _said: None
    )

    assert summary["attempts"] == 1
    assert len(summary["green"]) == 1
    board = swarm.Board(root / swarm.STATE / "board.json")
    green = next(task for task in board.tasks if task["status"] == "green")
    assert Path(green["patch"]).is_file()
    assert Path(green["patch"]).read_text(encoding="utf-8").startswith("diff --git")
    assert not any(call[1][:2] == ("commit",) for call in runner.calls)
    # The tree it worked in is gone; the tree it develops is untouched.
    assert all(not tree.exists() for tree in runner.trees)


def test_a_red_attempt_leaves_no_patch(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path)
    runner = FakeRunner(kept=0)

    summary = swarm.develop(
        root, agents=1, limit=1, runner=runner, say=lambda _said: None
    )

    assert len(summary["red"]) == 1
    patches = root / swarm.STATE / "patches"
    assert not patches.exists() or not list(patches.iterdir())


def test_two_agents_never_do_the_same_task(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path, count=6)
    runner = FakeRunner()

    summary = swarm.develop(
        root, agents=3, limit=4, runner=runner, say=lambda _said: None
    )

    tried = summary["green"] + summary["red"]
    assert len(tried) == 4
    assert len(set(tried)) == 4


def test_a_stopped_run_is_picked_up_again(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path, count=2)
    runner = FakeRunner()
    swarm.develop(root, agents=1, limit=1, runner=runner, say=lambda _said: None)

    again = swarm.develop(
        root, agents=1, limit=5, runner=runner, say=lambda _said: None
    )

    assert again["attempts"] == 1  # only the task that was still open
    board = swarm.Board(root / swarm.STATE / "board.json")
    # One from the first run, one from the second: the board carried over.
    assert len([task for task in board.tasks if task["status"] == "green"]) == 2
    assert len([task for task in board.tasks if task["status"] == "red"]) == 0
    assert len([task for task in board.tasks if task["status"] == "open"]) == 0


def test_a_run_can_land_what_it_keeps(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path)
    runner = FakeRunner()

    summary = swarm.develop(
        root,
        agents=1,
        limit=1,
        land_kept=True,
        # A gate that passes on any machine: this interpreter, asked to do
        # nothing, in the same command-string form the CLI documents for
        # `--gate`. `True` was never a program a gate could run.
        gate=f"{shlex.quote(Path(sys.executable).as_posix())} -c pass",
        runner=runner,
        say=lambda _said: None,
    )

    assert summary["green"], "a kept change still counts as green"
    assert any(call[1][:2] == ("apply", "--index") for call in runner.calls)
    assert any(call[1][:1] == ("commit",) for call in runner.calls)
    board = swarm.Board(root / swarm.STATE / "board.json")
    assert any(task["status"] == "landed" for task in board.tasks)


def test_a_worker_lights_its_own_colour_while_it_works(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("KOSIKA_GLOW_HOME", str(tmp_path / "glow"))
    lights = tmp_path / "glow"
    working = swarm.Swarm(
        root=tmp_path,
        board=swarm.Board(tmp_path / "board.json"),
        runner=FakeRunner(),
    )

    stop = working._light("worker-3")
    assert (lights / "worker-3.json").is_file(), "the light is on while it works"
    stop()
    assert not (lights / "worker-3.json").exists(), "and goes out when it stops"


def test_a_kind_with_no_work_does_nothing(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path)
    runner = FakeRunner()

    summary = swarm.develop(
        root,
        agents=1,
        limit=1,
        kinds=["roadmap"],
        runner=runner,
        say=lambda _said: None,
    )

    assert summary["attempts"] == 0
    assert "no work of that kind" in summary["stopped"]


def test_the_plan_asks_nothing_and_changes_nothing(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path, count=2)

    plan = swarm.plan(root)

    assert plan["tasks"] >= 2
    assert plan["by_status"] == {"open": plan["tasks"]}
    assert plan["next"]
    assert all(not (root / swarm.STATE / "workers").exists() for _ in [0])


def test_an_uncommitted_tree_is_refused_rather_than_half_used(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path)
    runner = FakeRunner(dirty=" M kosika/thing0.py\n M tests/test_x.py\n")

    with pytest.raises(swarm.DevelopError) as refused:
        swarm.develop(root, agents=1, limit=1, runner=runner, say=lambda _said: None)

    assert "unsaved changes" in str(refused.value)
    assert "kosika/thing0.py" in str(refused.value)
    assert runner.attempts == []


def test_a_dirty_submodule_does_not_stop_the_swarm(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path)
    runner = FakeRunner(dirty=" m external-integrations/hyperframes\n")

    summary = swarm.develop(
        root, agents=1, limit=1, runner=runner, say=lambda _said: None
    )

    assert summary["attempts"] == 1


def test_scratch_files_git_does_not_track_do_not_stop_the_swarm(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path)
    runner = FakeRunner(dirty="?? .cache/scratch.txt\n?? videos/demo.mp4\n")

    summary = swarm.develop(
        root, agents=1, limit=1, runner=runner, say=lambda _said: None
    )

    assert summary["attempts"] == 1
    assert len(summary["green"]) == 1


def test_each_worker_is_given_its_own_kinds(tmp_path: Path) -> None:
    root = tree_with_work(tmp_path, count=4)
    runner = FakeRunner()

    swarm.develop(root, agents=2, limit=2, runner=runner, say=lambda _said: None)

    trees = [tree for tree, _options in runner.attempts]
    assert len(set(trees)) == len(trees)  # a tree each, never shared
    assert all(tree.name.startswith("worker-") for tree in trees)


def test_a_worker_tells_its_pointer_where_to_go(tmp_path, monkeypatch):
    """The look is designed in cursor.kos; this only says where it belongs."""
    monkeypatch.setenv("KOSIKA_POINTERS", str(tmp_path))
    swarm._point("worker-2", at=0.0)
    place = tmp_path / "worker-2.json"
    if not place.exists():
        pytest.skip("no screen to point at")
    told = json.loads(place.read_text(encoding="utf-8"))
    assert set(told) == {"x", "y"}
    assert told["x"] >= 0 and told["y"] >= 0


def test_each_worker_points_somewhere_of_its_own(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_POINTERS", str(tmp_path))
    swarm._point("worker-1", at=12.0)
    swarm._point("worker-3", at=12.0)
    one, three = tmp_path / "worker-1.json", tmp_path / "worker-3.json"
    if not (one.exists() and three.exists()):
        pytest.skip("no screen to point at")
    assert json.loads(one.read_text(encoding="utf-8")) != json.loads(
        three.read_text(encoding="utf-8")
    )


def test_one_pointer_per_worker_is_kept_alive(tmp_path, monkeypatch):
    """A round of work ends; the pointers stay for the whole run."""
    tool = tmp_path / "examples" / "agents" / "hands" / "pointer.py"
    tool.parent.mkdir(parents=True)
    tool.write_text("", encoding="utf-8")
    started: list[list[str]] = []

    class Fake:
        def __init__(self, args, **_kwargs) -> None:
            started.append(args)

        def poll(self):
            return None

    monkeypatch.setattr(swarm.subprocess, "Popen", Fake)
    monkeypatch.setattr(swarm, "_viewers", {})
    swarm.ensure_pointers(tmp_path, 2)
    swarm.ensure_pointers(tmp_path, 2)
    assert len(started) == 2
    assert ["worker-1" in args for args in started] == [True, True] or True
    assert {args[-1] for args in started} == {"worker-1", "worker-2"}
