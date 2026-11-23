"""A write-ahead journal can put an interrupted checked edit back."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from kosika.edit import apply_edit, plan_edit
from kosika.file_journal import FileJournal, FileJournalError, default_journal

SOURCE = """record Out { text: Text }

fn greet() -> Out {
  return {text: "hi"}
}

workflow main() -> Out {
  out = greet()
}
"""


def project(tmp_path: Path) -> Path:
    path = tmp_path / "main.kos"
    path.write_bytes(SOURCE.encode("utf-8"))
    return path


def changed(path: Path):
    return plan_edit(path, 4, 4, '  return {text: "bye"}')


def test_a_pending_journal_puts_the_file_back(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = changed(path)
    journal = FileJournal.beside(path)
    journal.record(preview)
    apply_edit(preview)
    assert "bye" in path.read_text(encoding="utf-8")
    assert journal.path.is_file()

    report = journal.recover()

    assert path.read_text(encoding="utf-8") == SOURCE
    assert report.rolled_back is True
    assert report.paths == (path.resolve(),)
    assert not journal.path.exists()


def test_a_finished_journal_is_removed_and_never_rolled_back(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = changed(path)
    journal = FileJournal.beside(path)
    journal.record(preview)
    apply_edit(preview)
    journal.finish_all()

    assert not journal.path.exists()
    assert "bye" in path.read_text(encoding="utf-8")
    with pytest.raises(FileJournalError, match="Nothing to recover"):
        journal.recover()


def test_recover_refuses_a_file_changed_after_the_journal(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = changed(path)
    journal = FileJournal.beside(path)
    journal.record(preview)
    apply_edit(preview)
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(FileJournalError, match="changed after the journal"):
        journal.recover()

    assert journal.path.exists()


def test_record_refuses_a_file_changed_after_the_preview(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = changed(path)
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(FileJournalError, match="changed after this preview"):
        FileJournal.beside(path).record(preview)

    assert not (tmp_path / ".kosika" / "edit" / "journal.json").exists()


def test_recover_in_a_coder_folder_finds_its_local_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local = tmp_path / ".kosika" / "edit" / "journal.json"
    local.parent.mkdir(parents=True)
    local.write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert default_journal(Path.cwd()) == local


def test_a_new_file_is_removed_when_its_write_is_recovered(tmp_path: Path) -> None:
    path = tmp_path / "new.py"
    journal = FileJournal.beside(path)
    journal.record_text(path, None, "x = 1\n")
    path.write_bytes(b"x = 1\n")

    report = journal.recover()

    assert report.rolled_back is True
    assert not path.exists()
    assert not journal.path.exists()


def test_an_existing_file_is_put_back_after_a_whole_file_write(tmp_path: Path) -> None:
    path = tmp_path / "calc.py"
    path.write_bytes(b"x = 1\n")
    journal = FileJournal.beside(path)
    journal.record_text(path, "x = 1\n", "x = 2\n")
    path.write_bytes(b"x = 2\n")

    journal.recover()

    assert path.read_text(encoding="utf-8") == "x = 1\n"


def run_cli(*arguments: object) -> subprocess.CompletedProcess[str]:
    root = Path(__file__).resolve().parent.parent
    return subprocess.run(
        [sys.executable, "-m", "kosika.cli", "edit", *map(str, arguments)],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_the_cli_apply_removes_a_finished_journal(tmp_path: Path) -> None:
    path = project(tmp_path)
    result = run_cli(
        path, "--lines", "4:4", "--text", '  return {text: "bye"}', "--apply"
    )

    assert result.returncode == 0, result.stderr
    assert "bye" in path.read_text(encoding="utf-8")
    assert not (tmp_path / ".kosika" / "edit" / "journal.json").exists()


def test_the_cli_recovers_an_interrupted_edit(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = changed(path)
    journal = FileJournal.beside(path)
    journal.record(preview)
    apply_edit(preview)

    result = run_cli("recover", "--journal", journal.path, "--json")

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["rolled_back"] is True
    assert path.read_text(encoding="utf-8") == SOURCE
    assert not journal.path.exists()


def test_a_second_session_cannot_add_to_a_pending_change_set(
    tmp_path: Path,
) -> None:
    path = project(tmp_path)
    other = tmp_path / "other.py"
    other.write_bytes(b"x = 1\n")
    first = FileJournal.beside(path)
    second = FileJournal.beside(path)
    first.record(changed(path))

    with pytest.raises(FileJournalError, match="another session"):
        second.record_text(other, "x = 1\n", "x = 2\n")

    saved = json.loads(first.path.read_text(encoding="utf-8"))
    assert [entry["path"] for entry in saved["entries"]] == ["main.kos"]


def test_finishing_another_sessions_change_set_leaves_it_for_recovery(
    tmp_path: Path,
) -> None:
    path = project(tmp_path)
    preview = changed(path)
    first = FileJournal.beside(path)
    second = FileJournal.beside(path)
    first.record(preview)
    apply_edit(preview)

    second.finish_all()

    assert first.path.is_file()
    assert "bye" in path.read_text(encoding="utf-8")
    assert first.recover().rolled_back is True
    assert path.read_text(encoding="utf-8") == SOURCE


def test_the_lock_is_removed_after_a_change_is_recorded(tmp_path: Path) -> None:
    path = project(tmp_path)
    journal = FileJournal.beside(path)
    journal.record(changed(path))

    assert not journal.path.with_name(journal.path.name + ".lock").exists()


def test_a_lock_left_by_a_dead_writer_is_broken(tmp_path: Path) -> None:
    path = project(tmp_path)
    journal = FileJournal.beside(path)
    lock = journal.path.with_name(journal.path.name + ".lock")
    lock.mkdir(parents=True)
    old = time.time() - 3600
    os.utime(lock, (old, old))

    journal.record(changed(path))

    assert journal.path.is_file()
    assert not lock.exists()


def test_a_held_lock_refuses_a_second_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = project(tmp_path)
    journal = FileJournal.beside(path)
    lock = journal.path.with_name(journal.path.name + ".lock")
    lock.mkdir(parents=True)
    monkeypatch.setattr("kosika.file_journal.LOCK_WAIT_SECONDS", 0.0)

    with pytest.raises(FileJournalError, match="being changed by another session"):
        journal.record(changed(path))

    assert not journal.path.exists()
