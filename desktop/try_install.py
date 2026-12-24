"""Try "Kosika Studio Setup.exe" as someone installing it would.

    python desktop/try_install.py                      # the one just built
    python desktop/try_install.py --browser msedge     # and export a picture

It installs into a scratch folder with its own settings, so an installed
Kosika Studio, its shortcuts and your Kosi memory are left alone. Then it
checks, using only what the installer put there:

 1. the app says which commit it was built from;
 2. the Kosika Studio window opens and its server starts;
 3. Studio's list of coders cannot be started without a yes;
 4. `nexus demo` through Kosi gives a verified receipt;
 5. Kosi still has that recap after a restart;
 6. Kosika Software draws The Witness, and (with --browser) exports its PNG;
 7. installing again over it works, and keeps the recap;
 8. the uninstaller takes the app away, also where it may not use the temp
    folder.

No model is needed. Playwright is needed only for --browser.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

REPO = Path(__file__).resolve().parent.parent
SETUP = REPO / "desktop" / "build" / "Kosika Studio Setup.exe"
#: A PNG of a drawn shot is far bigger than an empty canvas.
PICTURE_BYTES = 50_000
#: The first shot waits for the engine, on a computer that may be busy.
TIMEOUT_MS = 90_000


class Tried(Exception):
    """A check that did not pass."""


def need(right: bool, what: str) -> None:
    if not right:
        raise Tried(what)


def wait_for(what: str, seconds: float, ready) -> None:
    until = time.monotonic() + seconds
    while not ready():
        need(time.monotonic() < until, f"{what} did not happen in {seconds:.0f} s")
        time.sleep(0.3)


def call(url: str, body: dict | None = None, token: str = "", timeout: float = 180) -> tuple[int, dict]:
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Kosika-Token": token},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return answer.status, json.load(answer)
    except urllib.error.HTTPError as refused:
        return refused.code, json.loads(refused.read() or b"{}")


class Install:
    def __init__(self, setup: Path, root: Path) -> None:
        self.setup, self.dir, self.data = setup, root / "Kosika Studio", root / "data"
        self.env = {
            **os.environ,
            "KOSIKA_STUDIO_DATA": str(self.data),
            "KOSIKA_STUDIO_NO_UPDATE": "1",
            "KOSIKA_KOSI_HOME": str(root / "kosi"),
            "KOSIKA_AI_HOME": str(root / "ai"),
            "KOSIKA_BRAIN_MEMORY": str(root / "brain"),
        }

    def install(self) -> None:
        subprocess.run(
            [self.setup, "/S", "--dir", self.dir, "--no-shortcuts", "--no-registry"],
            env=self.env, check=True, timeout=600,
        )
        need((self.dir / "Kosika Studio.exe").is_file(), "The installer put no app in place")

    def window(self, flag: str, log: str, ready: str) -> None:
        """Open the app's own window and wait until its server is ready."""

        file = self.data / log
        file.unlink(missing_ok=True)
        app = subprocess.Popen([self.dir / "Kosika Studio.exe", *([flag] if flag else [])], env=self.env)

        def said() -> bool:
            text = file.read_text(encoding="utf-8", errors="replace") if file.is_file() else ""
            need(app.poll() is None, f"The window closed by itself. Its log:\n{text[-2000:]}")
            need("start:" not in text and "window:" not in text, f"It did not start. Its log:\n{text[-2000:]}")
            return ready in text

        try:
            wait_for(f"{ready!r} in {log}", 120, said)
            time.sleep(3)  # long enough to draw a few frames, or to fall over
            said()
        finally:
            app.kill()
            app.wait(30)

    @contextmanager
    def server(self, *arguments: str | Path) -> Iterator[tuple[str, str]]:
        """A server from the installed runtime, as the launcher starts it:
        its address and its token."""

        env = {
            **self.env,
            "KOSIKA_HOME": str(self.dir / "app"),
            "KOSIKA_STUDIO_INSTALLED": str(self.dir),
            "KOSIKA_NATIVE": str(self.dir / "engine" / "kosika-native.exe"),
            "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1",
        }
        log = self.data / "try-server.log"
        with log.open("w", encoding="utf-8") as out:
            run = subprocess.Popen(
                [self.dir / "runtime" / "python" / "python.exe", *arguments],
                cwd=self.dir / "app", env=env, stdout=out, stderr=subprocess.STDOUT,
            )
        found: list[str] = []

        def said() -> bool:
            text = log.read_text(encoding="utf-8", errors="replace")
            need(run.poll() is None, f"The server stopped:\n{text[-2000:]}")
            found[:] = [line[line.index("http://127.0.0.1:"):].strip()
                        for line in text.splitlines(keepends=True)
                        if "http://127.0.0.1:" in line and line.endswith("\n")]
            return bool(found)

        try:
            wait_for("the server's address", 90, said)
            parts = urlsplit(found[0])
            yield f"{parts.scheme}://{parts.netloc}", (parse_qs(parts.query).get("token") or [""])[0]
        finally:
            # And what it started, which would keep the folder in use.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(run.pid)], capture_output=True)
            run.wait(30)

    def uninstall(self, temp: Path | None = None) -> None:
        env = {**self.env, "TEMP": str(temp), "TMP": str(temp)} if temp else self.env
        subprocess.run([self.dir / "uninstall.exe", "/S"], env=env, check=True, timeout=60)
        wait_for("the uninstall", 60, lambda: not self.dir.exists())


STUDIO = ("-m", "kosika.cli", "start", "--no-browser")


def recap_is_kept(at: str, token: str) -> None:
    _, recap = call(at + "/api/kosi/nexus-recap", token=token)
    need(recap.get("status") == "ready", f"The recap is gone: {recap}")


def export_picture(at: str, browser: str, out: Path) -> None:
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as play:
        with play.chromium.launch(channel=browser) as opened:
            page = opened.new_page(viewport={"width": 1280, "height": 860})
            page.set_default_timeout(TIMEOUT_MS)
            page.goto(at)
            page.locator("#open-demo").click()
            shots = page.locator("#viewport-shot")
            names = shots.locator("option")
            names.filter(has_text="The Witness").wait_for(state="attached")
            shots.select_option(label=next(name for name in names.all_text_contents() if "The Witness" in name))
            # The title changes once the engine has given the shot.
            expect(page.locator("#stage-title")).to_contain_text("The Witness", timeout=TIMEOUT_MS)
            page.locator("#viewport-more summary").click()
            with page.expect_download() as download:
                page.locator("#export").click()
            download.value.save_as(out)
    data = out.read_bytes()
    need(data.startswith(b"\x89PNG") and len(data) > PICTURE_BYTES, f"The exported picture is only {len(data)} bytes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("setup", nargs="?", type=Path, default=SETUP)
    parser.add_argument("--browser", default="", help="export The Witness with this browser, such as msedge")
    parser.add_argument("--picture", type=Path, help="keep the exported picture here")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("The installer is tried on Windows")
    need(args.setup.is_file(), f"There is no installer at {args.setup}")

    root = Path(tempfile.mkdtemp(prefix="kosika try "))  # a space, as in Program Files
    app = Install(args.setup.resolve(), root)

    def version() -> None:
        built = json.loads((app.dir / "app" / "VERSION").read_text(encoding="utf-8"))["sha"]
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, check=True, capture_output=True, text=True).stdout.strip()
        need(built == head, f"The app was built from {built[:7]}, not {head[:7]}")

    def first_run() -> None:
        with app.server(*STUDIO) as (at, token):
            status, answer = call(at + "/api/coders/start", {"size": 1}, token)
            need(status == 428, f"Coders could be started without a yes: {status} {answer}")
            _, answer = call(at + "/api/kosi/ask", {"text": "nexus demo"}, token)
            nexus = answer.get("nexus") or {}
            need(nexus.get("state") == "verified", f"nexus demo gave no verified receipt: {answer}")
            print("   ", nexus["summary"])
            recap_is_kept(at, token)

    def second_run() -> None:
        with app.server(*STUDIO) as (at, token):
            recap_is_kept(at, token)

    def software() -> None:
        editor = app.dir / "app" / "examples" / "ink_quality" / "editor" / "serve.py"
        with app.server(editor, "--port", "0", "--engine", app.dir / "engine" / "kosika-native.exe") as (at, _):
            status, answer = call(at + "/api/witness-portrait", {"shot": "witness"})
            need(status == 200, f"The Witness was not drawn: {status} {answer}")
            if args.browser:
                picture = args.picture or root / "witness.png"
                export_picture(at, args.browser, picture)
                print(f"    The Witness: {picture.stat().st_size:,} bytes")

    try:
        for what, check in (
            ("It installs", app.install),
            ("It says which commit it is", version),
            ("Kosika Studio's window opens and its server starts", lambda: app.window("", "studio.log", "Studio is at")),
            ("Coders wait for a yes, and nexus demo is verified", first_run),
            ("The recap is there after a restart", second_run),
            ("Kosika Software draws The Witness", software),
            ("Kosika Software's window opens", lambda: app.window("--software", "software.log", "Kosika Software is at")),
            ("It installs again over itself", app.install),
            ("The recap is still there", second_run),
            ("It uninstalls", app.uninstall),
            ("It installs once more", app.install),
            # Some computers refuse programs the temp folder.
            ("It uninstalls without a temp folder", lambda: app.uninstall(root / "no such folder")),
        ):
            began = time.monotonic()
            check()
            print(f"ok  {what} ({time.monotonic() - began:.1f} s)", flush=True)
    except (Tried, subprocess.SubprocessError, OSError) as wrong:
        print(f"NOT {what}: {wrong}", flush=True)
        print("Left for a look:", root)
        return 1
    shutil.rmtree(root, ignore_errors=True)
    print("\nThe installer works.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
