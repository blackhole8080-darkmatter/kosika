"""`kosika new --project`: a folder an agent can start from, with the note
that tells it how to check its own work."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from kosika.checker import check
from kosika.modules import load_program
from kosika.project import ProjectError, agent_guide_text, read_project
from kosika.testing import run_tests

ROOT = Path(__file__).resolve().parents[1]
KINDS = ["hello", "researcher", "support", "expense", "notes"]


def kosika(folder: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "kosika.cli", *arguments],
        cwd=folder,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"},
    )


class ProjectKitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)

    def test_one_command_makes_the_project_file_and_the_agent_note(self) -> None:
        made = kosika(self.base, "new", "demo", "--project")
        self.assertEqual(made.returncode, 0, made.stderr)
        folder = self.base / "demo"
        names = sorted(path.name for path in folder.iterdir())
        for expected in ("main.kos", "kosika.toml", "AGENTS.md", "README.md"):
            self.assertIn(expected, names)
        self.assertIn("kosika.toml", made.stdout)
        self.assertIn("AGENTS.md", made.stdout)

    def test_the_commands_in_the_note_work_in_the_new_folder(self) -> None:
        kosika(self.base, "new", "demo", "--project")
        folder = self.base / "demo"
        for command in (["check", "main.kos"], ["test", "main.kos"], ["build"]):
            ran = kosika(folder, *command)
            self.assertEqual(ran.returncode, 0, f"{command}: {ran.stdout}{ran.stderr}")
        self.assertTrue((folder / "build").is_dir())

    def test_every_starter_kind_becomes_a_project_that_checks_and_tests(self) -> None:
        for kind in KINDS:
            with self.subTest(kind):
                folder = self.base / kind
                made = kosika(self.base, "new", str(folder), "--kind", kind, "--project")
                self.assertEqual(made.returncode, 0, made.stderr)
                project = read_project(folder)
                self.assertEqual(project.entry, "main.kos")
                program = load_program(folder / project.entry)
                check(program)
                results = run_tests(program)
                self.assertTrue(results)
                self.assertTrue(all(result.passed for result in results), results)

    def test_without_the_flag_nothing_changes(self) -> None:
        made = kosika(self.base, "new", "plain")
        self.assertEqual(made.returncode, 0, made.stderr)
        names = sorted(path.name for path in (self.base / "plain").iterdir())
        self.assertNotIn("kosika.toml", names)
        self.assertNotIn("AGENTS.md", names)

    def test_the_note_names_the_project_and_keeps_the_agent_inside_its_limits(self) -> None:
        text = agent_guide_text("demo", "main.kos", "main")
        self.assertIn("kosika check main.kos", text)
        self.assertIn("kosika test main.kos", text)
        self.assertIn("grants nothing", text)
        self.assertIn("Do not claim something passes that you did not run.", text)
        self.assertNotIn("\r", text)

    def test_a_folder_that_is_not_empty_is_refused_and_left_alone(self) -> None:
        folder = self.base / "mine"
        folder.mkdir()
        (folder / "AGENTS.md").write_text("my own note\n", encoding="utf-8")
        made = kosika(self.base, "new", str(folder), "--project")
        self.assertNotEqual(made.returncode, 0)
        self.assertEqual((folder / "AGENTS.md").read_text(encoding="utf-8"), "my own note\n")


if __name__ == "__main__":
    unittest.main()


class GuideExampleTests(unittest.TestCase):
    def test_the_worked_example_in_the_note_really_checks_and_passes(self) -> None:
        note = agent_guide_text("demo", "main.kos", "main")
        start = note.index("    record Name {")
        end = note.index("Rules the example shows")
        code = "\n".join(
            line[4:] if line.startswith("    ") else line
            for line in note[start:end].splitlines()
        )
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / "main.kos").write_text(code, encoding="utf-8")
            checked = kosika(folder, "check", "main.kos")
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            tested = kosika(folder, "test", "main.kos")
            self.assertEqual(tested.returncode, 0, tested.stdout + tested.stderr)
            self.assertIn("1 passed", tested.stdout)
