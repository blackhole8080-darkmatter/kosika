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
