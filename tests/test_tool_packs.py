"""`kosika new --project --tools`: tools an agent can be given, and the
promise that a tool which writes waits for a yes."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FLOW = """import "tools.kos"
record In { word: Text }
agent hands { can: [list_files, read_file, search_files, check_program, create_file] max_steps: 8 }
workflow main(i: In) -> PackSaved {
  names = execute hands.list_files(path: ".")
  src = execute hands.read_file(path: "main.kos")
  verdict = execute hands.check_program(source: src.text)
  made = execute hands.create_file(path: "notes.txt", text: i.word)
  require approval
}
"""


def kosika(folder: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "kosika.cli", *arguments],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=100,
        env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"},
    )


class ToolPackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)
        made = kosika(self.base, "new", "demo", "--project", "--tools")
        self.assertEqual(made.returncode, 0, made.stderr)
        self.demo = self.base / "demo"

    def test_the_pack_and_the_note_are_written_and_the_pack_checks(self) -> None:
        self.assertTrue((self.demo / "tools.kos").exists())
        note = (self.demo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("tool pack", note)
        self.assertIn("create_file", note)
        checked = kosika(self.demo, "check", "tools.kos")
        self.assertEqual(checked.returncode, 0, checked.stderr + checked.stdout)

    def test_without_the_flag_there_is_no_pack(self) -> None:
        kosika(self.base, "new", "plain", "--project")
        self.assertFalse((self.base / "plain" / "tools.kos").exists())
        note = (self.base / "plain" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn("tool pack", note)

    def test_tools_needs_project(self) -> None:
        bad = kosika(self.base, "new", "x", "--tools")
        self.assertNotEqual(bad.returncode, 0)

    def test_a_flow_using_the_pack_checks(self) -> None:
        (self.demo / "flow.kos").write_text(FLOW, encoding="utf-8")
        checked = kosika(self.demo, "check", "flow.kos")
        self.assertEqual(checked.returncode, 0, checked.stderr + checked.stdout)

    def prepare(self) -> None:
        (self.demo / "flow.kos").write_text(FLOW, encoding="utf-8")
        (self.demo / "in.json").write_text('{"i": {"word": "hi"}}', encoding="utf-8")

    def test_the_write_is_refused_without_a_yes_and_writes_nothing(self) -> None:
        self.prepare()
        ran = kosika(
            self.demo, "run", "flow.kos", "--input", "in.json",
            "--allow-folder", ".", "--workflow", "main",
        )
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn("approval", ran.stdout + ran.stderr)
        self.assertFalse((self.demo / "notes.txt").exists())

    def test_the_write_happens_only_after_a_person_says_yes(self) -> None:
        self.prepare()
        env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
        running = subprocess.Popen(
            [sys.executable, "-m", "kosika.cli", "run", "flow.kos",
             "--input", "in.json", "--allow-folder", ".", "--workflow", "main",
             "--approve-in", "asks", "--approve-wait", "60"],
            cwd=self.demo, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(running.kill)
        asks = self.demo / "asks"
        for _ in range(200):
            found = list(asks.glob("*.ask.json")) if asks.exists() else []
            if found:
                break
            time.sleep(0.1)
        self.assertTrue(found, "no question was asked")
        self.assertFalse((self.demo / "notes.txt").exists())
        said = kosika(self.demo, "answer", "asks", found[0].name.split(".")[0], "yes")
        self.assertEqual(said.returncode, 0, said.stderr)
        running.communicate(timeout=60)
        self.assertEqual((self.demo / "notes.txt").read_text(encoding="utf-8"), "hi")
