"""Kosika Studio in a window of its own, drawn by the system, not a browser.

Until now "the app" was Chrome or Edge opened with ``--app=URL``: no tabs and
no address bar, so it looked like an app, and it was still a browser
underneath, with its own profile folder, its own updater and its own process
tree behind the window. This is the other thing: a window Windows owns,
drawing the page with WebView2, with a menu of its own and nothing of a
browser around it. Where there is no WebView2 (or, on a Mac, no WKWebView),
``available()`` says so and the browser window is used instead, so nothing
gets worse on a machine that cannot have this.

The window is also where Kosika develops Kosika. The menu built here asks
todo.md which request is next and starts a coder on it, in a copy of the
project, so the platform can work on itself from inside its own app and the
window stays responsive while it does.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

TITLE = "Kosika Studio"
WIDTH, HEIGHT = 1280, 860
MIN_SIZE = (980, 660)
#: Where coder runs keep their copies. This is what
#: examples/agents/coder/daily/daily.py calls WORK, repeated here so the menu
#: can open that folder without starting a run.
RUNS = Path.home() / "Aryan_Private" / "kosika-daily"


def available() -> bool:
    """True when this computer can give Studio a window of its own."""

    try:
        import webview  # noqa: F401
    except Exception:
        return False
    if sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    ):
        return False
    return True


def repo_root() -> Path:
    """The project this code is running from."""

    return Path(__file__).resolve().parent.parent


def todo_request(todo: Path) -> str:
    """The first open request in a todo.md, or "" when nothing is open."""

    try:
        lines = todo.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        if line.startswith("- [ ] "):
            return line[len("- [ ] ") :].strip()
    return ""


def start_coder(daily: Path | None = None) -> Path:
    """Start a coder on the next request, apart from the window.

    It works in its own copy under RUNS, so the window stays responsive and
    nothing in the project changes until its patch is applied. Returns the log
    the run is writing to.
    """

    daily = daily or repo_root() / "examples" / "agents" / "coder" / "daily"
    RUNS.mkdir(parents=True, exist_ok=True)
    log = RUNS / "coder.log"
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NO_WINDOW", 0
    )
    with log.open("a", encoding="utf-8") as out:
        out.write(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        subprocess.Popen(  # noqa: S603 - this file, with the interpreter running Kosika
            [sys.executable, "-u", "daily.py"],
            cwd=daily,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    return log


def _reveal(path: Path) -> None:
    """Show a folder or file in whatever this computer uses for that."""

    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606 - the owner asked to see this folder
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])  # noqa: S603,S607
    else:
        subprocess.Popen(["xdg-open", str(path)])  # noqa: S603,S607


def develop_menu(repo: Path | None = None) -> list[Any]:
    """The menu that lets Kosika develop Kosika from its own window.

    Empty when this copy of Kosika has no coder to start, so an installed app
    without the project folder around it simply has no such menu.
    """

    daily = (repo or repo_root()) / "examples" / "agents" / "coder" / "daily"
    todo = daily / "todo.md"
    if not (daily / "daily.py").is_file() or not todo.is_file():
        return []
    from webview.menu import Menu, MenuAction, MenuSeparator

    def window() -> Any:
        import webview

        return webview.windows[0] if webview.windows else None

    def ask_next() -> None:
        shown = window()
        if shown is None:
            return
        request = todo_request(todo)
        if not request:
            shown.create_confirmation_dialog(
                "Develop Kosika", "Nothing is open in todo.md right now."
            )
            return
        started = shown.create_confirmation_dialog(
            "Develop Kosika",
            "Start a coder on this request?\n\n"
            f"{request}\n\n"
            "It works in a copy under kosika-daily; nothing here changes until "
            "you read the patch and apply it.",
        )
        if started:
            log = start_coder(daily)
            shown.create_confirmation_dialog(
                "Develop Kosika",
                f"It is working in the background.\n\nIts log: {log}",
            )

    return [
        Menu(
            "Develop Kosika",
            [
                MenuAction("Next request…", ask_next),
                MenuSeparator(),
                MenuAction("Open todo.md", lambda: _reveal(todo)),
                MenuAction(
                    "Open the runs folder",
                    lambda: (RUNS.mkdir(parents=True, exist_ok=True), _reveal(RUNS)),
                ),
            ],
        )
    ]


def run(
    url: str,
    storage: Path,
    menu: list[Any] | None = None,
    icon: Path | None = None,
    look_after: float = 0.0,
) -> dict[str, Any]:
    """Open the window and stay in it until it is closed.

    This owns the main thread: a window does. The page is kept in a storage
    folder of its own so the theme a person picks is still picked next time.

    ``look_after`` is for checking this on a machine nobody is sitting at: after
    that many seconds it asks the page what it has drawn, closes the window and
    returns what it saw. With 0 it never closes by itself, as an app should not.
    """

    import webview

    try:
        storage.mkdir(parents=True, exist_ok=True)
        kept = str(storage)
    except OSError:
        # A profile that cannot be written to: the window opens, and simply
        # keeps nothing between visits rather than refusing to open.
        kept = None
    window = webview.create_window(
        TITLE, url, width=WIDTH, height=HEIGHT, min_size=MIN_SIZE
    )
    seen: dict[str, Any] = {}

    def look_then_close() -> None:
        time.sleep(look_after)
        try:
            seen["title"] = window.evaluate_js("document.title")
            seen["nav"] = window.evaluate_js("!!document.getElementById('nav')")
            seen["mascots"] = window.evaluate_js(
                "document.querySelectorAll('.mz').length"
            )
        except Exception as problem:  # the page may not have answered at all
            seen["error"] = str(problem)
        finally:
            window.destroy()

    webview.start(
        look_then_close if look_after else None,
        private_mode=kept is None,
        storage_path=kept,
        menu=menu or [],
        icon=str(icon) if icon is not None else None,
    )
    return seen
