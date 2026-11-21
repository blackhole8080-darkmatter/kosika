"""The window that holds Studio, and the menu that lets Kosika develop itself.

No test here opens a real window: one would sit on the screen of whoever runs
the suite, and nobody could close it. What is checked is what the window is
asked to be (against a stand-in for pywebview), what the menu offers, and that
starting a coder really starts the coder, apart from the window.
"""

from __future__ import annotations

import sys
import time
import types
from pathlib import Path
from typing import Any

import pytest

from kosika import native_window


class FakeWindow:
    def __init__(self, answers: dict[str, object] | None = None) -> None:
        self.asked: list[str] = []
        self.closed = False
        self.answers = answers or {"document.title": "Kosika Studio"}
        self.dialogs: list[tuple[str, str]] = []
        self.said_yes = False

    def evaluate_js(self, script: str) -> object:
        self.asked.append(script)
        return self.answers.get(script)

    def destroy(self) -> None:
        self.closed = True

    def create_confirmation_dialog(self, title: str, message: str) -> bool:
        self.dialogs.append((title, message))
        return self.said_yes


def fake_webview(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A stand-in for pywebview that records rather than draws."""

    record: dict[str, Any] = {}

    module = types.ModuleType("webview")
    menu = types.ModuleType("webview.menu")

    class MenuAction:
        def __init__(self, title: str, function: object) -> None:
            self.title, self.function = title, function

    class MenuSeparator:
        pass

    class Menu:
        def __init__(self, title: str, items: list[object]) -> None:
            self.title, self.items = title, items

    setattr(menu, "Menu", Menu)
    setattr(menu, "MenuAction", MenuAction)
    setattr(menu, "MenuSeparator", MenuSeparator)
    module.menu = menu  # type: ignore[attr-defined]
    module.windows = []  # type: ignore[attr-defined]

    def create_window(title: str, url: str, **options: object) -> FakeWindow:
        window: FakeWindow = FakeWindow(
            {
                "document.title": "Kosika Studio",
                "!!document.getElementById('nav')": True,
                "document.querySelectorAll('.mz').length": 6,
            }
        )
        record["window"] = window
        record["create"] = {"title": title, "url": url, **options}
        module.windows.append(window)  # type: ignore[attr-defined]
        return window

    def start(func=None, **options: object) -> None:
        record["start"] = options
        if func is not None:
            func()

    module.create_window = create_window  # type: ignore[attr-defined]
    module.start = start  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "webview", module)
    monkeypatch.setitem(sys.modules, "webview.menu", menu)
    return record


def test_the_next_request_is_the_first_open_one(tmp_path: Path) -> None:
    todo = tmp_path / "todo.md"
    todo.write_text(
        "# todo\n- [x] done\n- [~] taken\n- [ ] add is_even()\n- [ ] later\n",
        encoding="utf-8",
    )
    assert native_window.todo_request(todo) == "add is_even()"
    todo.write_text("- [x] everything is done\n", encoding="utf-8")
    assert native_window.todo_request(todo) == ""
    assert native_window.todo_request(tmp_path / "nothing.md") == ""


def test_there_is_no_menu_without_a_coder_to_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_webview(monkeypatch)
    assert native_window.develop_menu(tmp_path) == []


def test_the_menu_offers_the_next_request_and_the_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_webview(monkeypatch)
    daily = tmp_path / "examples" / "agents" / "coder" / "daily"
    daily.mkdir(parents=True)
    (daily / "daily.py").write_text("print('a coder')\n", encoding="utf-8")
    (daily / "todo.md").write_text("- [ ] add is_even()\n", encoding="utf-8")

    menu = native_window.develop_menu(tmp_path)
    assert len(menu) == 1
    assert menu[0].title == "Develop Kosika"
    titles = [item.title for item in menu[0].items if hasattr(item, "title")]
    assert titles == ["Next request…", "Open todo.md", "Open the runs folder"]

    # Asking says what is next, and starts nothing until it is told yes.
    window = sys.modules["webview"].windows  # type: ignore[attr-defined]
    window.append(FakeWindow())
    ask = menu[0].items[0].function
    ask()
    assert "add is_even()" in window[0].dialogs[0][1]
    assert len(window[0].dialogs) == 1


def test_the_window_is_told_what_to_show(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = fake_webview(monkeypatch)
    icon = tmp_path / "kosika.ico"
    icon.write_bytes(b"\0")

    native_window.run(
        "http://127.0.0.1:9/?token=x", tmp_path / "window", menu=["m"], icon=icon
    )

    create = record["create"]
    assert create["title"] == native_window.TITLE
    assert create["url"] == "http://127.0.0.1:9/?token=x"
    assert create["width"] == native_window.WIDTH
    assert create["height"] == native_window.HEIGHT
    assert create["min_size"] == native_window.MIN_SIZE
    start = record["start"]
    assert start["private_mode"] is False
    assert start["storage_path"] == str(tmp_path / "window")
    assert start["menu"] == ["m"]
    assert start["icon"] == str(icon)
    assert (tmp_path / "window").is_dir()


def test_looking_at_the_page_closes_the_window_and_says_what_it_drew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = fake_webview(monkeypatch)

    seen = native_window.run("http://127.0.0.1:9/?token=x", tmp_path, look_after=0.01)

    assert record["window"].closed is True  # type: ignore[union-attr]
    assert seen == {"title": "Kosika Studio", "nav": True, "mascots": 6}


def test_a_window_that_will_not_draw_is_reported_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from kosika import cli

    monkeypatch.setattr(native_window, "available", lambda: True)

    def refuse(*_arguments: object, **_options: object) -> dict[str, object]:
        raise RuntimeError("Failed to resolve Python.Runtime.Loader.Initialize")

    monkeypatch.setattr(native_window, "run", refuse)

    monkeypatch.setattr(
        sys,
        "argv",
        ["kosika", "studio", str(tmp_path), "--until-closed", "--look-after", "0.01"],
    )
    code = cli.main()

    assert code == 1
    said = capsys.readouterr().err
    assert "No window of its own on this computer" in said
    assert "browser window instead" in said


def test_a_coder_is_started_apart_from_the_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    daily = tmp_path / "daily"
    daily.mkdir()
    (daily / "daily.py").write_text(
        "from pathlib import Path\nPath('ran.txt').write_text('a coder ran')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(native_window, "RUNS", tmp_path / "runs")

    log = native_window.start_coder(daily)

    assert log == tmp_path / "runs" / "coder.log"
    marker = daily / "ran.txt"
    for _ in range(200):
        if marker.exists():
            break
        time.sleep(0.05)
    assert marker.read_text(encoding="utf-8") == "a coder ran"
    assert "started" in log.read_text(encoding="utf-8")
