"""A real browser for checking a finished page: Edge or Chrome already on this
computer, driven over its own debugging port. Standard library only.

It starts hidden, with an empty profile kept in a folder the caller names, and
with every internet address made unreachable, so a page that passes here works
offline. It opens only files given to `open`.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

WAIT = 20.0  # seconds for the browser to start, a page to load, or an answer


class BrowserError(RuntimeError):
    """The browser could not be started or stopped answering."""


def find_browsers() -> list[str]:
    """Every Edge and Chrome on this computer, best first; only KOSIKA_BROWSER
    when that is set."""

    named = os.environ.get("KOSIKA_BROWSER")
    if named:
        one = named if Path(named).is_file() else shutil.which(named)
        return [one] if one else []
    found = [str(Path(root) / tail)
             for root in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA")) if root
             for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe") if (Path(root) / tail).is_file()]
    found += [at for name in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser", "chrome") if (at := shutil.which(name))]
    found += [at for at in ("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/opt/pw-browsers/chromium") if Path(at).is_file()]
    return found


def find_browser() -> str | None:
    """The first of them, or None."""

    return next(iter(find_browsers()), None)


class _Wire:
    """The few parts of a WebSocket client the debugging port needs."""

    def __init__(self, url: str) -> None:
        rest = url.removeprefix("ws://")
        host, _, path = rest.partition("/")
        name, _, port = host.partition(":")
        self.sock = socket.create_connection((name, int(port)), timeout=WAIT)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            more = self.sock.recv(1)
            if not more:
                raise BrowserError("the browser closed its debugging port")
            head += more
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise BrowserError("the browser refused its debugging port")

    def _take(self, size: int) -> bytes:
        got = bytearray()
        while len(got) < size:
            more = self.sock.recv(min(size - len(got), 1 << 20))
            if not more:
                raise BrowserError("the browser stopped answering")
            got += more
        return bytes(got)

    def send(self, text: str, code: int = 1) -> None:
        data, mask = text.encode("utf-8"), os.urandom(4)
        size = len(data)
        head = bytes([0x80 | code]) + (bytes([0x80 | size]) if size < 126 else
                                       bytes([0x80 | 126]) + struct.pack(">H", size) if size < 65536 else
                                       bytes([0x80 | 127]) + struct.pack(">Q", size))
        key = (mask * (size // 4 + 1))[:size]
        body = (int.from_bytes(data, "big") ^ int.from_bytes(key, "big")).to_bytes(size, "big") if size else b""
        self.sock.sendall(head + mask + body)

    def receive(self) -> str:
        whole = b""
        while True:
            first, second = self._take(2)
            size = second & 0x7F
            if size == 126:
                size = struct.unpack(">H", self._take(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._take(8))[0]
            data = self._take(size)
            code = first & 0x0F
            if code == 8:
                raise BrowserError("the browser closed the page")
            if code == 9:
                self.send(data.decode("utf-8", "replace"), 10)
            elif code in (0, 1, 2):
                whole += data
                if first & 0x80:
                    return whole.decode("utf-8")

    def close(self) -> None:
        self.sock.close()


class Browser:
    """One hidden browser with one page. Use it with `with`.

    problems: script errors the open page raised. asked: every address that
    was requested since the browser started."""

    def __init__(self, profile: Path, program: str | None = None) -> None:
        self.programs = [program] if program else find_browsers()
        if not self.programs:
            raise BrowserError("no Edge or Chrome was found on this computer")
        # In full: a browser on Windows does not read a relative folder from
        # where Kosika was started, and then never says it is ready.
        self.profile = profile.resolve()
        self._log = self.profile / "browser.log"
        self.problems: list[str] = []
        self.asked: list[str] = []
        self._loaded = False
        self._id = 0
        self._wire: _Wire | None = None
        self._run: subprocess.Popen[bytes] | None = None

    def __enter__(self) -> "Browser":
        # A browser that stops at once (a broken install, or a sandbox the
        # computer forbids it) gives way to the next one that is installed.
        # Its sandbox is never switched off for that.
        told = []
        for program in self.programs:
            shutil.rmtree(self.profile, ignore_errors=True)
            try:
                self._start(program)
                return self
            except (OSError, ValueError, BrowserError) as exc:
                self.__exit__()
                self._run = self._wire = None
                told.append(f"{Path(program).name}: {exc}")
        raise BrowserError("the browser could not be started: " + "; ".join(told))

    def _start(self, program: str) -> None:
        self.profile.mkdir(parents=True, exist_ok=True)
        args = [program, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}",
                "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--disable-extensions", "--disable-sync",
                "--disable-component-update", "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.append("--no-sandbox")  # the browser refuses to start as root otherwise
        with self._log.open("wb") as log:
            self._run = subprocess.Popen([*args, "about:blank"], stdout=subprocess.DEVNULL, stderr=log)
        self._wire = _Wire(self._page())
        for part in ("Page", "Runtime", "Network"):
            self.call(part + ".enable")

    def _last_words(self) -> str:
        """Why the browser says it stopped, for the message."""

        try:
            lines = [n.strip() for n in self._log.read_text(encoding="utf-8", errors="replace").splitlines() if n.strip()]
        except OSError:
            return ""
        fatal = [n for n in lines if "FATAL" in n] or lines[:1]
        return f", saying: {fatal[0][:300]}" if fatal else ""

    def _page(self) -> str:
        told, ends = self.profile / "DevToolsActivePort", time.monotonic() + WAIT
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while time.monotonic() < ends:
            assert self._run is not None
            if self._run.poll() is not None:
                raise BrowserError(f"the browser stopped at once (code {self._run.returncode}){self._last_words()}")
            try:
                port = int(told.read_text(encoding="utf-8").split()[0])
                with direct.open(f"http://127.0.0.1:{port}/json/list", timeout=5) as answer:
                    for page in json.load(answer):
                        if page.get("type") == "page":
                            return str(page["webSocketDebuggerUrl"])
            except (OSError, ValueError, IndexError):
                pass
            time.sleep(0.05)
        raise BrowserError("the browser did not start in time")

    def __exit__(self, *_: Any) -> None:
        if self._wire is not None:
            try:
                self.call("Browser.close")
            except (BrowserError, OSError):
                pass
            self._wire.close()
        if self._run is not None:
            try:
                self._run.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._run.kill()
                self._run.wait()
        for _try in range(20):  # Windows lets go of the profile a moment later
            shutil.rmtree(self.profile, ignore_errors=True)
            if not self.profile.exists():
                break
            time.sleep(0.1)

    def _hear(self, message: dict[str, Any]) -> None:
        name, said = message.get("method"), message.get("params") or {}
        if name == "Page.loadEventFired":
            self._loaded = True
        elif name == "Runtime.exceptionThrown":
            told = said.get("exceptionDetails") or {}
            self.problems.append(str((told.get("exception") or {}).get("description") or told.get("text"))[:300])
        elif name == "Network.requestWillBeSent":
            self.asked.append(str((said.get("request") or {}).get("url")))

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        if self._wire is None:
            raise BrowserError("the browser is not running")
        self._id += 1
        self._wire.send(json.dumps({"id": self._id, "method": method, "params": params}))
        while True:
            try:
                message = json.loads(self._wire.receive())
            except TimeoutError as exc:
                raise BrowserError("the browser did not answer in time") from exc
            if message.get("id") == self._id:
                if "error" in message:
                    raise BrowserError(str(message["error"].get("message")))
                return dict(message.get("result") or {})
            self._hear(message)

    def open(self, file: Path) -> None:
        self._load("Page.navigate", url=file.resolve().as_uri())

    def reload(self) -> None:
        self._load("Page.reload")

    def _load(self, method: str, **params: Any) -> None:
        self.problems, self._loaded = [], False
        said = self.call(method, **params)
        if said.get("errorText"):
            raise BrowserError(f"the page did not open: {said['errorText']}")
        ends = time.monotonic() + WAIT
        while not self._loaded:
            if time.monotonic() > ends:
                raise BrowserError("the page did not finish loading")
            self.call("Runtime.evaluate", expression="0")
            time.sleep(0.005)

    def run(self, script: str) -> Any:
        """The value of a script on the open page, waited for if it takes time."""

        got = self.call("Runtime.evaluate", expression=script, returnByValue=True, awaitPromise=True, userGesture=True)
        if got.get("exceptionDetails"):
            told = got["exceptionDetails"]
            raise BrowserError(str((told.get("exception") or {}).get("description") or told.get("text"))[:300])
        return (got.get("result") or {}).get("value")

    def screen(self, width: int, height: int, scale: float = 1) -> None:
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=scale, mobile=width < 600)

    def paper(self, on: bool) -> None:
        self.call("Emulation.setEmulatedMedia", media="print" if on else "")

    def picture(self, file: Path) -> None:
        file.write_bytes(base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"]))
