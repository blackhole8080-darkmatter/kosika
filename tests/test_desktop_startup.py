"""The app must open on a machine whose profile it cannot write to.

A locked-down account, a roaming profile that is not there yet, a folder that
is really a file: the log is the first thing the app needs and the last thing
worth dying for. It writes beside the program, then in the system's temporary
folder, and otherwise nowhere.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from kosika import desktop_app


def profile_that_is_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A profile path nobody can make a folder out of."""

    blocked = tmp_path / "profile"
    blocked.write_text("this is a file, not a folder", encoding="utf-8")
    monkeypatch.setattr(desktop_app, "home", lambda: blocked)
    return blocked


def test_the_log_falls_back_when_the_profile_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocked = profile_that_is_a_file(tmp_path, monkeypatch)
    # The next place it tries is beside the program; keep that in the test too.
    monkeypatch.setattr(
        desktop_app.sys, "executable", str(tmp_path / "app" / "Kosika Studio.exe")
    )

    log_path, log = desktop_app.open_log()
    try:
        log.write("the window opened anyway\n")
        log.flush()
        assert log_path != blocked / "studio.log"
        assert log_path.read_text(encoding="utf-8").startswith("the window opened")
        assert log_path.parent.name == "app"
    finally:
        log.close()


def test_the_log_falls_back_to_the_temporary_folder_when_nothing_else_can_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile_that_is_a_file(tmp_path, monkeypatch)
    # Beside the program, the profile and the exec's folder all blocked.
    blocked = tmp_path / "blocked"
    blocked.write_text("a file again", encoding="utf-8")
    monkeypatch.setattr(desktop_app.sys, "executable", str(blocked / "app.exe"))

    log_path, log = desktop_app.open_log()
    try:
        log.write("still open\n")
        log.flush()
        assert log_path.parent == Path(tempfile.gettempdir())
        assert log_path.name.startswith("kosika-studio-")
    finally:
        log.close()
        log_path.unlink(missing_ok=True)


def test_with_nowhere_to_write_the_app_gets_a_log_that_discards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile_that_is_a_file(tmp_path, monkeypatch)
    monkeypatch.setattr(desktop_app.sys, "executable", str(tmp_path / "profile" / "x.exe"))
    monkeypatch.setattr(
        desktop_app.tempfile, "gettempdir", lambda: str(tmp_path / "profile")
    )

    log_path, log = desktop_app.open_log()
    try:
        log.write("nowhere at all\n")
        log.flush()
        assert log_path.name == "nul"
    finally:
        log.close()
