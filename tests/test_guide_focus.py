"""A small model is shown only the guide parts its task needs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from kosika.guide_focus import CORE, GuideFocus, example_pool
from kosika.spec_benchmark import build_messages, load_tasks

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "AGENT_GUIDE.md").read_text(encoding="utf-8")


def _focus() -> GuideFocus:
    return GuideFocus(GUIDE, example_pool(ROOT))


def test_core_is_the_same_for_every_task_so_a_server_can_keep_it():
    focus = _focus()
    tasks = load_tasks(ROOT / "benchmarks" / "spec" / "tasks.json")
    systems = {build_messages(GUIDE, t, (), focus)[0].content for t in tasks}
    assert len(systems) == 1
    system = systems.pop()
    for title in CORE:
        assert "## " + title in system


def test_focused_prompts_are_much_shorter_than_the_whole_guide():
    focus = _focus()
    tasks = load_tasks(ROOT / "benchmarks" / "spec" / "tasks.json")
    full = [sum(len(m.content) for m in build_messages(GUIDE, t, ())) for t in tasks]
    short = [
        sum(len(m.content) for m in build_messages(GUIDE, t, (), focus)) for t in tasks
    ]
    assert sorted(short)[len(short) // 2] < 0.7 * sorted(full)[len(full) // 2]


def test_a_part_comes_only_when_the_task_asks_for_it():
    focus = _focus()
    assert focus.wanted("Records: A {n: Number}. Workflow main returns n + 1.") == ()
    asked = focus.wanted("Declare a model named writer and a read-only tool named lookup.")
    assert "Models" in asked and "Tools and agents" in asked


def test_every_example_shown_checks():
    for name in example_pool(ROOT):
        done = subprocess.run(
            [sys.executable, "-m", "kosika.cli", "check", name],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert done.returncode == 0, name + ": " + done.stdout + done.stderr


def test_choosing_never_reads_reference_answers(monkeypatch):
    opened = []
    real = Path.read_text

    def spy(self, *args, **kwargs):
        opened.append(str(self))
        return real(self, *args, **kwargs)

    focus = _focus()
    tasks = load_tasks(ROOT / "benchmarks" / "spec" / "tasks.json")
    monkeypatch.setattr(Path, "read_text", spy)
    for task in tasks:
        focus.focus(task.spec)
    assert not [p for p in opened if "reference" in p]
