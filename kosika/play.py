"""`kosika play FILE.kos`: a live app or game, open in a page.

The Go engine runs it (native/play.go): it answers one event after another
without starting again. With `--save PAGE.html` the page holds the app and the
engine itself, built here as WebAssembly, so it opens on another computer or a
phone with nothing installed and no network.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .engines import NATIVE_SOURCE, NO_SOURCE, EngineError, delegate, get, native_build_path


def browser_engine() -> Path:
    """The folder with the engine for web pages, built again when it is old."""

    folder = native_build_path().parent / "browser"
    engine, starter = folder / "kosika.wasm", folder / "wasm_exec.js"
    sources = [*NATIVE_SOURCE.glob("*.go"), *NATIVE_SOURCE.glob("*.html"), *NATIVE_SOURCE.glob("std/*.kos")]
    ready = engine.is_file() and starter.is_file()
    if ready and all(engine.stat().st_mtime >= source.stat().st_mtime for source in sources):
        return folder
    go = shutil.which("go")
    if not go or not sources:
        if ready:
            return folder
        if not sources:
            raise EngineError(NO_SOURCE)
        raise EngineError("Saving a page needs Go once, to build the engine for web pages: https://go.dev/dl/")
    folder.mkdir(parents=True, exist_ok=True)
    fresh = folder / f"kosika-{os.getpid()}.wasm"
    try:
        subprocess.run(  # noqa: S603 - our own source, our own compiler
            [go, "build", "-trimpath", "-ldflags=-s -w", "-o", str(fresh), "."],
            cwd=NATIVE_SOURCE,
            env={**os.environ, "GOOS": "js", "GOARCH": "wasm"},
            capture_output=True,
            timeout=600,
            check=True,
        )
        root = subprocess.run(  # noqa: S603
            [go, "env", "GOROOT"], capture_output=True, text=True, timeout=60, check=True
        ).stdout.strip()
        # Go 1.24 moved the file from misc/wasm to lib/wasm.
        found = [Path(root) / place / "wasm" / "wasm_exec.js" for place in ("lib", "misc")]
        shutil.copyfile(next(path for path in found if path.is_file()), starter)
        os.replace(fresh, engine)
    except (OSError, subprocess.SubprocessError, StopIteration) as exc:
        said = getattr(exc, "stderr", None) or b""
        detail = said.decode(errors="replace").strip()[-600:] or str(exc)
        raise EngineError(f"The engine for web pages could not be built: {detail}") from exc
    finally:
        fresh.unlink(missing_ok=True)
    return folder


def play(file: Path, port: int, save: Path | None) -> int:
    """Open the app, or write its page, and give back the exit code."""

    engine = get("go")
    if not (NATIVE_SOURCE / "main.go").is_file() and engine.command() is None:
        raise EngineError(NO_SOURCE)
    arguments = ["play", str(file)]
    if save is None:
        arguments += ["--port", str(port)]
    else:
        arguments += ["--save", str(save), "--engine-folder", str(browser_engine())]
    return delegate(engine, arguments)
