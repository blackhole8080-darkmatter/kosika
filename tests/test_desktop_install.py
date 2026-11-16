"""What turns the built folder into an app.

The packaged app installs itself: it copies where programs live, and its
shortcuts point at that copy rather than at the folder it was built in, because
Windows will not let a running program replace itself. Nothing here installs
anything: the copy is refused unless the app is the packaged one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from kosika import desktop_app


def test_the_installed_app_lives_under_this_users_own_programs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert desktop_app.installed_folder() == tmp_path / "Programs" / "Kosika Studio"


def test_python_running_kosika_does_not_install_itself(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(desktop_app, "frozen", lambda: False)
    with pytest.raises(OSError) as refused:
        desktop_app.install()
    assert "packaged app" in str(refused.value)


def test_installing_copies_the_app_and_points_the_shortcut_at_the_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = tmp_path / "built"
    built.mkdir()
    (built / "Kosika Studio.exe").write_bytes(b"the program")
    (built / "data.bin").write_bytes(b"what it carries")
    monkeypatch.setattr(desktop_app, "frozen", lambda: True)
    monkeypatch.setattr(desktop_app.sys, "executable", str(built / "Kosika Studio.exe"))
    asked: dict[str, object] = {}

    def shortcuts(agents, name=desktop_app.NAME, module=desktop_app.STUDIO_MODULE, target=None):
        asked["target"] = target
        return [tmp_path / "Kosika Studio.lnk"]

    monkeypatch.setattr(desktop_app, "make_shortcuts", shortcuts)

    programme, made = desktop_app.install(destination=tmp_path / "installed")

    assert programme == tmp_path / "installed" / "Kosika Studio.exe"
    assert programme.read_bytes() == b"the program"
    assert (programme.parent / "data.bin").read_bytes() == b"what it carries"
    assert asked["target"] == programme
    assert made == [tmp_path / "Kosika Studio.lnk"]


def test_installing_over_an_old_copy_writes_over_it_and_takes_away_only_what_is_gone(
    tmp_path: Path,
) -> None:
    built = tmp_path / "built"
    installed = tmp_path / "installed"
    built.mkdir()
    installed.mkdir()
    (built / "Kosika Studio.exe").write_bytes(b"the new program")
    (built / "data.bin").write_bytes(b"new data")
    (installed / "Kosika Studio.exe").write_bytes(b"the old program")
    (installed / "data.bin").write_bytes(b"old data")
    (installed / "dropped-in-an-older-build.dll").write_bytes(b"old")

    gone = desktop_app.swap(built, installed)

    assert (installed / "Kosika Studio.exe").read_bytes() == b"the new program"
    assert (installed / "data.bin").read_bytes() == b"new data"
    assert not (installed / "dropped-in-an-older-build.dll").exists()
    assert gone == ["dropped-in-an-older-build.dll"]


def test_a_running_program_is_moved_aside_instead_of_the_app_being_emptied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = tmp_path / "built"
    installed = tmp_path / "installed"
    built.mkdir()
    installed.mkdir()
    (built / "Kosika Studio.exe").write_bytes(b"the new program")
    old = installed / "Kosika Studio.exe"
    old.write_bytes(b"the running program")

    real_copy = desktop_app.shutil.copy2
    refused: list[int] = []

    def copy2(source, destination, **options):
        # Windows: overwriting a program that is running is refused once.
        if Path(destination) == old and not refused:
            refused.append(1)
            raise PermissionError(13, "Access is denied", str(destination))
        return real_copy(source, destination, **options)

    monkeypatch.setattr(desktop_app.shutil, "copy2", copy2)

    gone = desktop_app.swap(built, installed)

    assert old.read_bytes() == b"the new program"
    assert (installed / "Kosika Studio.exe.old").read_bytes() == b"the running program"
    assert gone == []
    # The leftover goes at the next start, when nothing runs from it.
    desktop_app.clear_olds(installed)
    assert not (installed / "Kosika Studio.exe.old").exists()


def test_a_shortcut_starts_the_installed_program_not_python(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(desktop_app, "frozen", lambda: True)
    installed = tmp_path / "Programs" / "Kosika Studio" / "Kosika Studio.exe"
    agents = tmp_path / "KosikaAgents"
    agents.mkdir()

    said = desktop_app.shortcut_arguments(agents)

    assert "-m kosika" not in said
    assert said == f' "{agents.resolve()}"'
    assert installed.name == "Kosika Studio.exe"
