"""Prove that "Kosika Studio Setup.exe" is safe to install over an older one.

    python desktop/try_upgrade.py --disposable "old\\Kosika Studio Setup.exe"

Unlike try_install.py this uses the real places: the usual folder, the
shortcuts, the Apps & features entry, and the profile's own Kosika data. So it
runs only in a Windows profile that can be thrown away, such as GitHub's, and
stops at once if Kosika is or was there. Then:

 1. the older version is installed, opened, and given data to keep;
 2. the new setup refuses while Kosika Studio is open, and changes nothing;
 3. the new setup installs over the old version, and every file of the data is
    the same, byte for byte;
 4. the new version opens, remembers what the old one was told, and leaves
    your files alone;
 5. uninstalling takes away the app, its shortcuts and its entry, and not one
    file of the data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from try_install import SETUP, STUDIO, Install, Tried, need, wait_for

APP = "Kosika Studio"
ENTRY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\KosikaStudio"
ASK = "remember the blue kite"
#: Each runs in the installed app's own Python, as Kosi does.
TELL = f"from kosika import kosi_memory as m; print(m.record({ASK!r}, {{'tool': 'Research'}}))"
RECALL = f"from kosika import kosi_memory as m; print(m.recall({ASK!r}))"


class RealInstall(Install):
    """Kosika Studio where a person would have it."""

    def __init__(self, setup: Path) -> None:
        local = Path(os.environ["LOCALAPPDATA"])
        self.setup = setup
        self.dir, self.data = local / "Programs" / APP, local / APP
        self.home = Path.home() / ".kosika"
        # The one thing asked of the app: not to update itself meanwhile.
        self.env = {**os.environ, "KOSIKA_STUDIO_NO_UPDATE": "1"}

    def setup_run(self) -> int:
        return subprocess.run([self.setup, "/S"], env=self.env, timeout=600).returncode

    def commit(self) -> str:
        return json.loads((self.dir / "app" / "VERSION").read_text(encoding="utf-8"))["sha"]

    def shortcuts(self) -> list[Path]:
        menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        places = [menu, Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop"]
        return [link for place in places for link in place.glob("Kosika*.lnk")]

    def listed(self) -> bool:
        import winreg

        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, ENTRY))
        except FileNotFoundError:
            return False
        return True

    def python(self, code: str) -> str:
        done = subprocess.run(
            [self.dir / "runtime" / "python" / "python.exe", "-c", code],
            cwd=self.dir / "app", capture_output=True, text=True, encoding="utf-8", timeout=120,
            env={
                **self.env,
                "KOSIKA_HOME": str(self.dir / "app"),
                "KOSIKA_NATIVE": str(self.dir / "engine" / "kosika-native.exe"),
                "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        need(done.returncode == 0, f"The installed Python stopped:\n{done.stderr[-2000:]}")
        return done.stdout

    def kept(self) -> dict[str, str]:
        """Every file of the person's data, and what is in it."""

        return {
            str(file): hashlib.sha256(file.read_bytes()).hexdigest()
            for folder in (self.data, self.home)
            for file in sorted(folder.rglob("*"))
            if file.is_file()
        }


def same(before: dict[str, str], after: dict[str, str], when: str) -> None:
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    need(not changed, f"{when} touched {len(changed)} files of the data: {changed[:10]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("old", type=Path, help="the older setup")
    parser.add_argument("new", nargs="?", type=Path, default=SETUP)
    parser.add_argument("--disposable", action="store_true", help="this Windows profile can be thrown away")
    args = parser.parse_args()
    if sys.platform != "win32" or not args.disposable:
        raise SystemExit("This installs for real. Run it only in a Windows profile to throw away, with --disposable")
    for setup in (args.old, args.new):
        need(setup.is_file(), f"There is no installer at {setup}")

    app = RealInstall(args.old.resolve())
    for place in (app.dir, app.data, app.home):
        found = [str(file) for file in place.rglob("*")][:5] if place.exists() else []
        need(not place.exists(), f"Kosika is or was here: {place} {found}. Nothing was changed")

    planted: dict[str, str] = {}
    kept: dict[str, str] = {}
    old_commit = ""

    def install_old() -> None:
        nonlocal old_commit
        need(app.setup_run() == 0, "The older setup failed")
        old_commit = app.commit()
        need(bool(app.shortcuts()) and app.listed(), "The older version has no shortcut or no entry")
        print("    the older version is", old_commit[:7])

    def use_old() -> None:
        app.window("", "studio.log", "Studio is at")
        need("kept episode" in app.python(TELL), "The older version did not keep what it was told")
        for file, text in {
            app.data / "settings.json": json.dumps({"agents_home": str(Path.home() / "my agents")}),
            app.data / "my notes" / "कोशिका.txt": "a file of mine",
            app.home / "models.json": json.dumps({"note": "my own list"}),
            app.home / "brain" / "mine.json": json.dumps({"kite": "blue"}),
        }.items():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
            planted[str(file)] = hashlib.sha256(file.read_bytes()).hexdigest()
        kept.update(app.kept())
        print(f"    {len(kept)} files of data")

    def refuse_while_open() -> None:
        app.setup = args.new.resolve()
        opened = subprocess.Popen([app.dir / f"{APP}.exe"], env=app.env)
        try:
            time.sleep(5)
            need(opened.poll() is None, "The older version closed by itself")
            need(app.setup_run() != 0, "The new setup installed over an open Kosika Studio")
        finally:
            opened.kill()
            opened.wait(30)
        need(app.commit() == old_commit, "The refused setup changed the app")
        time.sleep(3)  # what the window started ends with it
        now = app.kept()
        need(all(now.get(name) == planted[name] for name in planted), "The refused setup changed the data")
        kept.clear()
        kept.update(now)

    def upgrade() -> None:
        need(app.setup_run() == 0, "The new setup failed")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=SETUP.parent, check=True, capture_output=True, text=True)
        need(app.commit() == head.stdout.strip() != old_commit, f"The app is still {app.commit()[:7]}")
        same(kept, app.kept(), "The upgrade")
        need(len(app.shortcuts()) >= 2 and app.listed(), "A shortcut or the entry is missing")

    def use_new() -> None:
        app.window("", "studio.log", "Studio is at")
        with app.server(*STUDIO):
            pass
        told = app.python(RECALL)
        need(ASK in told, f"The new version does not remember what the old one was told: {told}")
        now = app.kept()
        need(all(now.get(name) == planted[name] for name in planted), "The new version changed your own files")
        lost = sorted(kept.keys() - now.keys())
        need(not lost, f"The new version removed {lost[:10]}")
        kept.clear()
        kept.update(now)

    def uninstall() -> None:
        subprocess.run([app.dir / "uninstall.exe", "/S"], env=app.env, check=True, timeout=60)
        wait_for("the uninstall", 60, lambda: not app.dir.exists())
        need(not app.shortcuts() and not app.listed(), f"Left behind: {app.shortcuts()}, entry: {app.listed()}")
        same(kept, app.kept(), "The uninstall")

    for what, check in (
        ("The older version installs", install_old),
        ("It opens, and has data to keep", use_old),
        ("The new setup refuses while Kosika Studio is open", refuse_while_open),
        ("The new setup installs over it, and all the data is the same", upgrade),
        ("The new version opens and remembers", use_new),
        ("It uninstalls, and all the data is the same", uninstall),
    ):
        began = time.monotonic()
        try:
            check()
        except (Tried, subprocess.SubprocessError, OSError) as wrong:
            print(f"NOT {what}: {wrong}", flush=True)
            return 1
        print(f"ok  {what} ({time.monotonic() - began:.1f} s)", flush=True)
    print("\nThe upgrade is safe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
