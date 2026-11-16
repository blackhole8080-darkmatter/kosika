"""Kosika Studio as an app on the desktop.

`kosika desktop` puts a shortcut on the Desktop and in the Start menu. The
shortcut starts this module with no console window. It does what
`kosika start` does, opens Studio in a window of its own, and stops when
that window is closed, as any app does.

Nothing here grants anything. The app starts with no folder, exactly like
`kosika start`; folders are chosen inside Studio, on the Permissions page.

Because there is no console, what would have been printed goes to a log
file, and a failure to start is shown in a small message box.
"""

from __future__ import annotations

import functools
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

NAME = "Kosika Studio"
#: Sizes of the icon's pictures, in pixels. Windows picks the one that fits
#: the taskbar at the screen's scale (24 at 150%, 32 at 200%, 40 at 250%...);
#: a size it does not find is scaled from another, and comes out blurred.
ICON_SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 128, 256)
#: The colours of the mark: the same ink and accent as Studio's page.
_INK = (0x1D, 0x1B, 0x18)
_ACCENT = (0xE8, 0x81, 0x3A)
_PAPER = (0xF6, 0xF4, 0xEF)
#: Each app's tile, ring and dot. MayaOS wears the night of its wallpaper,
#: a violet ring and an amber core.
KOSIKA_COLOURS = (_INK, _ACCENT, _PAPER)
MAYAOS_COLOURS = ((0x12, 0x0E, 0x1F), (0xA9, 0x8B, 0xFF), (0xFF, 0xB3, 0x5C))


def home() -> Path:
    """Where the app keeps its icon, its log and its window's settings."""

    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "kosika"


# ------------------------------------------------------------------ the icon


def _cover(x: float, y: float, size: int) -> tuple[float, float, float]:
    """How much of one point is background, ring and dot, each 0 or 1."""

    half = size / 2
    # A square with rounded corners.
    radius = size * 0.22
    dx, dy = (
        max(abs(x - half) - (half - radius), 0),
        max(abs(y - half) - (half - radius), 0),
    )
    inside = 1.0 if math.hypot(dx, dy) <= radius else 0.0
    away = math.hypot(x - half, y - half)
    ring = 1.0 if size * 0.27 <= away <= size * 0.36 else 0.0
    dot = 1.0 if away <= size * 0.12 else 0.0
    return inside, ring * inside, dot * inside


#: The Kosika mark, as site/assets/mark.svg draws it on a 120 square: an
#: indigo ring, an amber ring, a dark core, the K in Figtree's outline and a
#: dot resting on the rings.
_MARK_K = (
    (39.79, 83.50),
    (39.79, 37.50),
    (50.31, 37.50),
    (50.31, 54.23),
    (65.75, 37.50),
    (79.55, 37.50),
    (60.27, 58.25),
    (80.21, 83.50),
    (67.10, 83.50),
    (53.32, 65.74),
    (50.31, 69.00),
    (50.31, 83.50),
)
_MARK_TILE = (0x0B, 0x0B, 0x16)
_MARK_OUTER = (0x2B, 0x23, 0x50)
_MARK_AMBER = (0xF5, 0xB4, 0x5C)
_MARK_CORE = (0x05, 0x06, 0x0B)
_MARK_LETTER = (0xF2, 0xF4, 0xFF)
_MARK_DOT = (0xFF, 0xF4, 0xE2)


def _inside(x: float, y: float, polygon: tuple) -> bool:
    """Whether a point is inside a polygon, by the even-odd rule."""

    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _mark_point(x: float, y: float) -> tuple[tuple[int, int, int], float]:
    """The colour of the mark at one point of its 120 square, and how much
    of it is there (0 outside the badge)."""

    away = math.hypot(x - 60, y - 60)
    dot = math.hypot(x - 60, y - 18)
    if dot <= 7.5:
        return _MARK_DOT, 1.0
    if dot <= 9.25:
        return _MARK_CORE, 1.0
    if away > 58:
        return _MARK_TILE, 0.0
    if away >= 50:
        return _MARK_OUTER, 1.0
    if 38.5 <= away <= 45.5:
        return _MARK_AMBER, 1.0
    if away < 38.5 and _inside(x, y, _MARK_K):
        return _MARK_LETTER, 1.0
    return (_MARK_CORE if away <= 29 else _MARK_TILE), 1.0


@functools.lru_cache(maxsize=None)
def _mark_rows(size: int) -> tuple[bytes, ...]:
    """The Kosika mark at one size, top row first, each pixel red, green,
    blue and alpha. Each pixel is the average of many points inside it, so
    its edges are smooth: 8 by 8 at small sizes, where every pixel shows."""

    samples = 8 if size <= 64 else 4 if size <= 256 else 3
    rows: list[bytes] = []
    for row in range(size):
        line = bytearray()
        for column in range(size):
            red = green = blue = cover = 0.0
            for sy in range(samples):
                for sx in range(samples):
                    colour, there = _mark_point(
                        (column + (sx + 0.5) / samples) * 120 / size,
                        (row + (sy + 0.5) / samples) * 120 / size,
                    )
                    red += colour[0] * there
                    green += colour[1] * there
                    blue += colour[2] * there
                    cover += there
            count = samples * samples
            if cover:
                red, green, blue = red / cover, green / cover, blue / cover
            line += bytes(
                (
                    int(round(red)),
                    int(round(green)),
                    int(round(blue)),
                    int(round(255 * cover / count)),
                )
            )
        rows.append(bytes(line))
    return tuple(rows)


def _mark_picture(size: int) -> bytes:
    """One square picture of the Kosika mark, the one on the website and in
    Studio, as the bitmap an .ico file holds."""

    rows = []
    for line in reversed(_mark_rows(size)):  # bitmaps are stored bottom row first
        swapped = bytearray(line)
        swapped[0::4], swapped[2::4] = line[2::4], line[0::4]  # blue, green, red, alpha
        rows.append(bytes(swapped))
    mask_row = bytes(((size + 31) // 32) * 4)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + b"".join(rows) + mask_row * size


def _kept(name: str, make) -> bytes:
    """A picture drawn once and kept in Kosika's folder: drawing the mark
    smoothly at every size takes seconds. The name carries what the picture
    is drawn from, so a changed mark is drawn again."""

    import hashlib

    recipe = repr(
        (
            _MARK_K,
            _MARK_TILE,
            _MARK_OUTER,
            _MARK_AMBER,
            _MARK_CORE,
            _MARK_LETTER,
            _MARK_DOT,
            ICON_SIZES,
            2,
        )
    )
    path = (
        home() / "icons" / f"{name}-{hashlib.sha256(recipe.encode()).hexdigest()[:12]}"
    )
    try:
        return path.read_bytes()
    except OSError:
        data = make()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError:
        pass
    return data


@functools.lru_cache(maxsize=None)
def icon_png(size: int) -> bytes:
    """The mark as a PNG, for the window: a browser's app window takes its
    taskbar icon from the page, and picks the sharpest picture it is given."""

    return _kept(f"mark-{size}.png", lambda: _png(size))


def _png(size: int) -> bytes:
    raw = b"".join(b"\x00" + line for line in _mark_rows(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(
        ">IIBBBBB", size, size, 8, 6, 0, 0, 0
    )  # 8 bits, red green blue alpha
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _picture(size: int, colours: tuple = KOSIKA_COLOURS) -> bytes:
    """One square picture of the mark as the bitmap an .ico file holds:
    Kosika's own mark, or for another app a dark tile, a ring and a dot in
    its colours."""

    if colours == KOSIKA_COLOURS:
        return _mark_picture(size)
    ink, accent, paper = colours
    samples = 4 if size <= 64 else 2
    rows: list[bytes] = []
    for row in range(size - 1, -1, -1):  # bitmaps are stored bottom row first
        line = bytearray()
        for column in range(size):
            tile = ring = dot = 0.0
            for sy in range(samples):
                for sx in range(samples):
                    a, b, c = _cover(
                        column + (sx + 0.5) / samples, row + (sy + 0.5) / samples, size
                    )
                    tile, ring, dot = tile + a, ring + b, dot + c
            count = samples * samples
            tile, ring, dot = tile / count, ring / count, dot / count
            colour = [
                ink[i] * (1 - ring - dot) + accent[i] * ring + paper[i] * dot
                for i in range(3)
            ]
            line += bytes(
                (
                    int(round(colour[2])),
                    int(round(colour[1])),
                    int(round(colour[0])),
                    int(round(255 * tile)),
                )
            )
        rows.append(bytes(line))
    mask_row = bytes(((size + 31) // 32) * 4)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + b"".join(rows) + mask_row * size


@functools.lru_cache(maxsize=None)
def icon_bytes(colours: tuple = KOSIKA_COLOURS) -> bytes:
    """The whole .ico file: the mark at each size."""

    if colours == KOSIKA_COLOURS:
        return _kept("kosika.ico", lambda: _icon(colours))
    return _icon(colours)


def _icon(colours: tuple) -> bytes:
    pictures = [_picture(size, colours) for size in ICON_SIZES]
    offset = 6 + 16 * len(pictures)
    entries = b""
    for size, picture in zip(ICON_SIZES, pictures):
        entries += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(picture), offset
        )
        offset += len(picture)
    return struct.pack("<HHH", 0, 1, len(pictures)) + entries + b"".join(pictures)


def write_icon(maya: bool = False) -> Path:
    path = home() / ("mayaos.ico" if maya else "kosika.ico")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(icon_bytes(MAYAOS_COLOURS if maya else KOSIKA_COLOURS))
    return path


# ------------------------------------------------------------------ the shortcuts


#: The second app: Kosi as a pill that stays on the screen.
PILL_NAME = "Kosi"
PILL_MODULE = "kosika.pill"
STUDIO_MODULE = "kosika.desktop_app"
#: The third app: MayaOS, the home the agents live in.
MAYAOS_NAME = "MayaOS"
MAYAOS_MODULE = "kosika.mayaos"
#: What each app's shortcut says about it.
WORDS = {
    STUDIO_MODULE: "Kosika Studio: build, run and watch AI agents",
    PILL_MODULE: "Kosi: your assistant, always on the screen",
    MAYAOS_MODULE: "MayaOS: your AI layer over the systems on this computer",
}


def shortcut_places(name: str = NAME) -> list[Path]:
    """Where the shortcut goes: the Desktop and the Start menu."""

    places: list[Path] = []
    profile = Path(os.environ.get("USERPROFILE") or Path.home())
    for desktop in (profile / "Desktop", profile / "OneDrive" / "Desktop"):
        if desktop.is_dir():
            places.append(desktop / f"{name}.lnk")
            break
    roaming = os.environ.get("APPDATA")
    if roaming:
        programs = Path(roaming) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if programs.is_dir():
            places.append(programs / f"{name}.lnk")
    return places


def frozen() -> bool:
    """True when this is the packaged app rather than Python running Kosika."""

    return bool(getattr(sys, "frozen", False))


def launcher() -> Path:
    """What a shortcut starts: the app itself when packaged, else quiet Python."""

    if frozen():
        return Path(sys.executable)
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return quiet if quiet.is_file() else Path(sys.executable)


def code_folder() -> Path:
    """The folder Python must start in to find the kosika package."""

    return Path(__file__).resolve().parent.parent


_MAKE = (
    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:KOSIKA_LNK); "
    "$s.TargetPath = $env:KOSIKA_TARGET; "
    "$s.Arguments = $env:KOSIKA_ARGS; "
    "$s.WorkingDirectory = $env:KOSIKA_DIR; "
    "$s.IconLocation = $env:KOSIKA_ICON; "
    "$s.Description = $env:KOSIKA_WORDS; "
    "$s.Save()"
)


def shortcut_arguments(
    agents: Path | None, module: str = STUDIO_MODULE, program: bool | None = None
) -> str:
    """What the shortcut hands to Python. The folder is quoted, and a folder
    whose name holds a quotation mark is refused rather than guessed at.

    `program` says the shortcut starts an .exe rather than Python, which takes
    no module to start: an install done from source would otherwise leave a
    shortcut telling the program to run -m something it already is.
    """

    if frozen() if program is None else program:
        # The packaged app is the program: it takes the folder, and nothing else.
        arguments = ""
    else:
        arguments = f"-m {module}"
    if agents is not None:
        text = str(agents.resolve())
        if '"' in text:
            raise ValueError("The agents folder has a quotation mark in its name")
        arguments += f' "{text}"'
    return arguments


def make_shortcuts(
    agents: Path | None,
    name: str = NAME,
    module: str = STUDIO_MODULE,
    target: Path | None = None,
) -> list[Path]:
    """Put the shortcut on the Desktop and in the Start menu. Windows only.

    `target` is what the shortcut starts when it is not Python running Kosika:
    the packaged app installs itself and points its shortcuts at the installed
    copy, not at the folder it happened to be built in.
    """

    if sys.platform != "win32":
        raise OSError("Desktop shortcuts are made on Windows only, for now")
    icon = write_icon(maya=module == MAYAOS_MODULE)
    made: list[Path] = []
    for place in shortcut_places(name):
        # Everything is handed over in the environment, never pasted into
        # the command, so no folder name can be read as PowerShell.
        environment = {
            **os.environ,
            "KOSIKA_LNK": str(place),
            "KOSIKA_TARGET": str(target or launcher()),
            "KOSIKA_ARGS": shortcut_arguments(
                agents, module, program=bool(target and Path(target).suffix.lower() == ".exe")
            ),
            "KOSIKA_WORDS": WORDS.get(module, WORDS[STUDIO_MODULE]),
            # The installed program starts in its own folder, which will still
            # be there once the folder it was built in is gone.
            "KOSIKA_DIR": str(Path(target).parent if target else code_folder()),
            "KOSIKA_ICON": str(icon),
        }
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _MAKE],
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if done.returncode != 0 or not place.is_file():
            raise OSError(
                f"Could not make {place}: {(done.stderr or done.stdout).strip()[:300]}"
            )
        made.append(place)
    if not made:
        raise OSError("Neither a Desktop nor a Start menu folder was found")
    return made


def installed_folder() -> Path:
    """Where the app puts itself: this user's own programs, not the machine's."""

    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "Programs" / NAME


def _put(source: Path, target: Path) -> None:
    """Put one file in place, even when that file is a running program.

    Windows will not overwrite a running .exe, but it will let one be renamed:
    the old program is moved aside, the new one takes its name, and the
    leftover goes at the next start, when nothing is running from it.
    """

    try:
        shutil.copy2(source, target)
        return
    except PermissionError:
        aside = target.with_name(target.name + ".old")
        if aside.exists():
            aside.unlink()
        target.replace(aside)
        shutil.copy2(source, target)


def swap(source: Path, target: Path) -> list[str]:
    """Make `target` hold what `source` holds, without emptying it first.

    File by file, the new copy goes over the old one, so a copy that fails
    halfway still leaves an app that runs; only afterwards are the files the
    new build no longer has removed. Nothing is deleted before its
    replacement is in place, which is what an install has to get right when it
    is really an update of a running app.
    """

    target.mkdir(parents=True, exist_ok=True)
    kept: set[Path] = set()
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if relative.name.endswith(".old"):
            continue
        kept.add(relative)
        if path.is_dir():
            (target / relative).mkdir(parents=True, exist_ok=True)
        else:
            _put(path, target / relative)
    gone: list[str] = []
    for path in sorted(target.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        relative = path.relative_to(target)
        if relative in kept or relative.name.endswith(".old"):
            continue
        try:
            path.unlink() if path.is_file() else path.rmdir()
        except OSError:  # something else is using it; it is not the app's program
            continue
        gone.append(str(relative))
    return gone


def clear_olds(folder: Path) -> None:
    """Remove the first half of an in-place update, once it is not running."""

    for leftover in folder.glob("*.old"):
        try:
            leftover.unlink()
        except OSError:
            continue


def install(destination: Path | None = None) -> tuple[Path, list[Path]]:
    """Put the packaged app where programs live, and put shortcuts on it.

    Windows will not let a program replace itself while it runs, so the
    shortcut starts the copy rather than the build folder, and a second
    install updates that copy in place: `swap` writes the new files over the
    old ones and renames the running program aside instead of deleting the
    app and hoping the copy works. Returns the installed program and the
    shortcuts made.
    """

    if not frozen():
        raise OSError(
            "Only the packaged app installs itself; from source use `kosika desktop`"
        )
    here = Path(sys.executable)
    target = destination or installed_folder()
    if target.resolve() != here.parent.resolve():
        swap(here.parent, target)
    programme = target / here.name
    return programme, make_shortcuts(None, NAME, STUDIO_MODULE, target=programme)


def remove_shortcuts(name: str = NAME) -> list[Path]:
    gone: list[Path] = []
    for place in shortcut_places(name):
        if place.is_file():
            place.unlink()
            gone.append(place)
    return gone


# ------------------------------------------------------------------ the apps find each other


def announce(name: str, url: str, folder: Path | None = None) -> None:
    """Write where a running app can be reached, for Kosika's other apps to
    read. The note holds the app's key, so it stays in this person's own
    app folder."""

    folder = (folder or home()) / "running"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(
        json.dumps({"url": url, "pid": os.getpid(), "at": time.time()}),
        encoding="utf-8",
    )


def reachable(name: str, folder: Path | None = None) -> str:
    """The address of a running app, or "" when it is not running."""

    try:
        note = json.loads(
            ((folder or home()) / "running" / f"{name}.json").read_text(
                encoding="utf-8"
            )
        )
        url = str(note["url"])
        port = urlsplit(url).port
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    if not port:
        return ""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return url
    except OSError:
        return ""


# ------------------------------------------------------------------ starting


def _tell(message: str) -> None:
    """Say something to a person who has no console to read."""

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, NAME, 0x10)
            return
        except Exception:  # noqa: BLE001 - the log still has it
            pass


def open_log() -> tuple[Path, Any]:
    """A log to write to, from the profile or as near to it as can be had.

    A machine whose profile cannot be written to — a locked-down account, a
    roaming profile that is not there yet, a folder that is not a folder —
    must still open its window. The log is the first thing this needs and the
    last thing worth dying for, so: the profile, then beside the program,
    then the system's temporary folder, then nowhere at all.
    """

    stamp = time.strftime("%Y%m%d-%H%M%S")
    for candidate in (
        home() / "studio.log",
        Path(sys.executable).parent / "studio.log",
        Path(tempfile.gettempdir()) / f"kosika-studio-{stamp}.log",
    ):
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            return candidate, candidate.open("w", encoding="utf-8", buffering=1)
        except OSError:
            continue
    return Path(os.devnull), open(os.devnull, "w", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Start Studio as an app: no console, its own window, and an end when
    the window is closed."""

    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--install" in arguments:
        # The one step that makes a folder into an app: it is copied where
        # programs live, and the Start menu points at the copy.
        try:
            programme, shortcuts = install()
        except OSError as trouble:
            _tell(f"Kosika Studio could not install itself: {trouble}")
            return 2
        _tell(
            "Kosika Studio is installed.\n\n"
            f"{programme}\n\n"
            "It is in the Start menu and on the Desktop. To take it away, "
            "delete those shortcuts and the folder above."
        )
        return 0 if shortcuts else 2
    # `--self-test SECONDS` is for checking the app on a machine nobody is
    # sitting at: it opens, looks at its page, closes, and says in its log
    # what the page had drawn.
    look: list[str] = []
    if "--self-test" in arguments:
        at = arguments.index("--self-test")
        seconds = arguments[at + 1] if at + 1 < len(arguments) else "5"
        look = ["--look-after", seconds]
        del arguments[at : at + 2]
    # An update may have left the old half of an in-place swap behind; this
    # start is the first moment it is safe to be rid of it.
    clear_olds(Path(sys.executable).parent)
    log_path, log = open_log()
    with log:
        # With no console, Python has nowhere to print. Everything goes to
        # the log, which is started afresh each time.
        sys.stdout = sys.stderr = log
        try:
            from . import cli

            sys.argv = [
                "kosika",
                "start",
                *arguments[:1],
                "--until-closed",
                *look,
            ]
            code = cli.main()
            if code != 0:
                said = ""
                try:
                    said = log_path.read_text(encoding="utf-8")[-600:]
                except OSError:  # no log to read, as on a machine with no profile
                    said = ""
                _tell(
                    "Kosika Studio could not start.\n\n"
                    + said
                    + f"\n\nThe whole message is in {log_path}"
                )
            return code
        except SystemExit as stopped:
            return int(stopped.code or 0) if isinstance(stopped.code, int) else 1
        except Exception:  # noqa: BLE001 - a person must be told, whatever it was
            traceback.print_exc(file=log)
            _tell(f"Kosika Studio stopped unexpectedly. The reason is in {log_path}")
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
