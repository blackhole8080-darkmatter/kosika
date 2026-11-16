"""The light along the screen's edges while a Kosika agent works.

    python glow.py         # hands.py starts it; it ends itself when quiet

One see-through window covers every screen. It takes no click and no key:
clicks go through it to whatever is underneath. The band along the edges is
the colour of the agent working — the colour of its pointer — and is the
blend of their colours when several work at once, with a small light at the
far end carrying one bulb per agent. It breathes rather than blinking, fades
in when an agent starts and out when it stops, and fades out by itself if an
agent crashes, because it watches heartbeats going stale rather than a goodbye.

The bitmap is painted small (a quarter of the screen) and stretched by
Windows, and only its alpha changes as it breathes, so the light costs the
desktop almost nothing.
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from kosika import glow  # noqa: E402

QUIET_AFTER = 90.0  # end when nothing has worked for this long
FADE_IN, FADE_OUT = 0.35, 0.6
CHANGE = 0.5  # how long one blend of colours takes to become another
FRAME = 0.033

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
user32.SetProcessDPIAware.restype = wintypes.BOOL
if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
    # Older Windows, or a process that already has its awareness: without
    # this the whole overlay is drawn at 125% and every window is smaller
    # than the pixels put in it, which reads as blur.
    user32.SetProcessDPIAware()

WS_POPUP = 0x80000000
WS_EX = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000  # layered, click-through, topmost, tool, no activate
ULW_ALPHA, AC_SRC_ALPHA = 2, 1
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79


class BLEND(ctypes.Structure):
    _fields_ = [
        ("op", ctypes.c_byte),
        ("flags", ctypes.c_byte),
        ("alpha", ctypes.c_ubyte),
        ("format", ctypes.c_byte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("width", wintypes.LONG),
        ("height", wintypes.LONG),
        ("planes", wintypes.WORD),
        ("bits", wintypes.WORD),
        ("compression", wintypes.DWORD),
        ("image_size", wintypes.DWORD),
        ("xppm", wintypes.LONG),
        ("yppm", wintypes.LONG),
        ("used", wintypes.DWORD),
        ("important", wintypes.DWORD),
    ]


class WNDCLASS(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("proc", ctypes.c_void_p),
        ("cls_extra", ctypes.c_int),
        ("wnd_extra", ctypes.c_int),
        ("instance", wintypes.HINSTANCE),
        ("icon", wintypes.HICON),
        ("cursor", wintypes.HANDLE),
        ("background", wintypes.HBRUSH),
        ("menu", wintypes.LPCWSTR),
        ("name", wintypes.LPCWSTR),
    ]


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC,
    ctypes.c_void_p,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p),
    wintypes.HANDLE,
    wintypes.DWORD,
]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.StretchBlt.argtypes = [
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
]
gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
SRCCOPY = 0x00CC0020
HALFTONE = 4
BLACKNESS, TRANSPARENT = 0x42, 1

#: The pointer's own window class, registered once on first use.
POINTER_CLASS = "KosikaPointer"
_pointer_instance: int | None = None
_pointer_procs: list = []


def pointer_class() -> int:
    """Register the pointer window class once, and keep its callback alive."""

    global _pointer_instance
    if _pointer_instance is None:
        instance = kernel32.GetModuleHandleW(None)
        proc = WNDPROC(
            lambda handle, message, one, two: user32.DefWindowProcW(handle, message, one, two)
        )
        _pointer_procs.append(proc)
        cls = WNDCLASS(
            0,
            ctypes.cast(proc, ctypes.c_void_p),
            0,
            0,
            instance,
            None,
            None,
            None,
            None,
            POINTER_CLASS,
        )
        user32.RegisterClassW(ctypes.byref(cls))
        _pointer_instance = instance
    return _pointer_instance


gdi32.CreateFontW.restype = wintypes.HGDIOBJ
gdi32.CreateFontW.argtypes = [
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPCWSTR,
]
gdi32.CreateSolidBrush.restype = wintypes.HGDIOBJ
gdi32.CreateSolidBrush.argtypes = [wintypes.DWORD]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.PatBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.DWORD]
gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.TextOutW.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
gdi32.Polygon.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND,
    wintypes.HDC,
    ctypes.POINTER(wintypes.POINT),
    ctypes.POINTER(wintypes.SIZE),
    wintypes.HDC,
    ctypes.POINTER(wintypes.POINT),
    wintypes.DWORD,
    ctypes.POINTER(BLEND),
    wintypes.DWORD,
]


class Screen:
    """The window, and the small bitmap Windows stretches across the screens."""

    def __init__(self) -> None:
        self.left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        self.top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        self.width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN) or 1280
        self.height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN) or 800
        self.bitmap_width = max(160, self.width // 4)
        self.bitmap_height = max(120, self.height // 4)
        self.proc = WNDPROC(lambda handle, message, one, two: user32.DefWindowProcW(handle, message, one, two))
        instance = kernel32.GetModuleHandleW(None)
        name = "KosikaGlow"
        cls = WNDCLASS(0, ctypes.cast(self.proc, ctypes.c_void_p), 0, 0, instance, None, None, None, None, name)
        user32.RegisterClassW(ctypes.byref(cls))
        self.handle = user32.CreateWindowExW(
            WS_EX,
            name,
            "Kosika working",
            WS_POPUP,
            self.left,
            self.top,
            self.width,
            self.height,
            None,
            None,
            instance,
            None,
        )
        if not self.handle:
            # A light nobody sees is worse than an error, because it looks
            # like it is working.
            raise OSError(f"no glow window to draw in (error {ctypes.get_last_error()})")
        self.screen = user32.GetDC(None)
        # The window's surface is full size, because UpdateLayeredWindow will
        # not stretch one; the glow is painted small and stretched into it,
        # which also softens the band for nothing.
        self.memory, self.bits = self._surface(self.width, self.height)
        self.small, self.small_bits = self._surface(self.bitmap_width, self.bitmap_height)
        self.painted: dict[tuple, bytes] = {}
        self.shown = False

    def _surface(self, width: int, height: int) -> tuple[int, ctypes.c_void_p]:
        """A DC with a 32-bit top-down bitmap selected into it, and its bits."""

        memory = gdi32.CreateCompatibleDC(self.screen)
        header = BITMAPINFOHEADER(
            ctypes.sizeof(BITMAPINFOHEADER),
            width,
            -height,
            1,
            32,
            0,
            0,
            0,
            0,
            0,
            0,
        )
        bits = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(
            self.screen, ctypes.byref(header), 0, ctypes.byref(bits), None, 0
        )
        gdi32.SelectObject(memory, bitmap)
        return memory, bits

    def show(self, colour: tuple[int, int, int], lights: list[tuple[int, int, int]], alpha: int) -> None:
        """Put the light on the screen: repainted only when it changes shape."""

        key = (
            *[part // 8 for part in colour],
            *[part // 8 for light in lights for part in light],
        )
        pixels = self.painted.get(key)
        if pixels is None:
            pixels, _, _ = glow.paint(self.bitmap_width, self.bitmap_height, colour, lights)
            if len(self.painted) > 24:
                self.painted.clear()
            self.painted[key] = pixels
            ctypes.memmove(self.small_bits, pixels, len(pixels))
            gdi32.SetStretchBltMode(self.memory, HALFTONE)
            gdi32.StretchBlt(
                self.memory,
                0,
                0,
                self.width,
                self.height,
                self.small,
                0,
                0,
                self.bitmap_width,
                self.bitmap_height,
                SRCCOPY,
            )
        size = wintypes.SIZE(self.width, self.height)
        origin = wintypes.POINT(0, 0)
        place = wintypes.POINT(self.left, self.top)
        blend = BLEND(0, 0, max(1, min(255, alpha)), AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self.handle,
            self.screen,
            ctypes.byref(place),
            ctypes.byref(size),
            self.memory,
            ctypes.byref(origin),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )
        if not self.shown:
            # The window was made with WS_EX_TOPMOST, so showing it is enough:
            # asking again would need HWND_TOPMOST (-1) where a handle is
            # expected, and a light that fails to be seen is worse than none.
            user32.ShowWindow(self.handle, SW_SHOWNOACTIVATE)
            self.shown = True

    def hide(self) -> None:
        if self.shown:
            user32.ShowWindow(self.handle, SW_HIDE)
            self.shown = False


class Pointer:
    """An agent's pointer: an arrow, its colour, and what it is doing.

    One small see-through window per agent, moved every frame. The label is
    drawn by Windows itself into a black bitmap and read back as a mask, so
    the text is sharp and its alpha comes from the writing rather than from a
    font shaper in Python; what reaches the screen is premultiplied, which is
    what a layered window needs.
    """

    ARROW = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (13, 12)]

    def __init__(self, name: str, colour: tuple[int, int, int], screen: int) -> None:
        self.name = name
        self.colour = colour
        self.screen = screen
        self.label = ""
        self.width = 40
        self.height = 40
        self.pixels = b""
        self.memory = 0
        self.handle = user32.CreateWindowExW(
            WS_EX,
            POINTER_CLASS,
            name,
            WS_POPUP,
            0,
            0,
            40,
            40,
            None,
            None,
            pointer_class(),
            None,
        )
        if not self.handle:
            raise OSError(f"no pointer window for {name} (error {ctypes.get_last_error()})")

    def _mask(self, label: str) -> tuple[int, int, bytes]:
        """The label and arrow written in white on black, read back."""

        memory = gdi32.CreateCompatibleDC(self.screen)
        width = max(120, 26 + 7 * len(label))
        height = 46
        bits = ctypes.c_void_p()
        header = BITMAPINFOHEADER(
            ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0
        )
        bitmap = gdi32.CreateDIBSection(
            self.screen, ctypes.byref(header), 0, ctypes.byref(bits), None, 0
        )
        gdi32.SelectObject(memory, bitmap)
        gdi32.PatBlt(memory, 0, 0, width, height, BLACKNESS)
        font = gdi32.CreateFontW(
            -13, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI"
        )
        gdi32.SelectObject(memory, font)
        gdi32.SetTextColor(memory, 0xFFFFFF)
        gdi32.SetBkMode(memory, TRANSPARENT)
        gdi32.TextOutW(memory, 20, 24, label, len(label))
        points = (wintypes.POINT * len(self.ARROW))(
            *[wintypes.POINT(x, y) for x, y in self.ARROW]
        )
        brush = gdi32.CreateSolidBrush(0xFFFFFF)
        gdi32.SelectObject(memory, brush)
        gdi32.Polygon(memory, points, len(self.ARROW))
        raw = ctypes.string_at(bits, width * height * 4)
        gdi32.DeleteObject(font)
        gdi32.DeleteObject(brush)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        return width, height, raw

    def _write(self, label: str) -> None:
        """Premultiplied pixels: a dark plate, the agent's text and arrow."""

        width, height, raw = self._mask(label)
        red, green, blue = self.colour
        out = bytearray(width * height * 4)
        for y in range(height):
            for x in range(width):
                at = (y * width + x) * 4
                blue_, green_, red_ = raw[at], raw[at + 1], raw[at + 2]
                light = max(red_, green_, blue_)
                if light:
                    out[at : at + 4] = bytes(
                        (blue * light // 255, green * light // 255, red * light // 255, light)
                    )
                elif y >= 16 and x >= 14:
                    # A dark plate behind the words, so they read on anything.
                    out[at : at + 4] = bytes((0, 0, 0, 170))
        self.width, self.height, self.pixels = width, height, bytes(out)
        if self.memory:
            gdi32.DeleteDC(self.memory)
        self.memory, bits = self._surface(width, height)
        ctypes.memmove(bits, self.pixels, len(self.pixels))

    def _surface(self, width: int, height: int) -> tuple[int, ctypes.c_void_p]:
        memory = gdi32.CreateCompatibleDC(self.screen)
        header = BITMAPINFOHEADER(
            ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0
        )
        bits = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(
            self.screen, ctypes.byref(header), 0, ctypes.byref(bits), None, 0
        )
        gdi32.SelectObject(memory, bitmap)
        return memory, bits

    def place(self, label: str, x: int, y: int) -> None:
        if label != self.label:
            self.label = label
            self._write(label)
        size = wintypes.SIZE(self.width, self.height)
        origin = wintypes.POINT(0, 0)
        spot = wintypes.POINT(x, y)
        blend = BLEND(0, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self.handle,
            self.screen,
            ctypes.byref(spot),
            ctypes.byref(size),
            self.memory,
            ctypes.byref(origin),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )
        user32.ShowWindow(self.handle, SW_SHOWNOACTIVATE)

    def close(self) -> None:
        if self.handle:
            user32.DestroyWindow(self.handle)
            self.handle = 0
        if self.memory:
            gdi32.DeleteDC(self.memory)
            self.memory = 0


def demo(seconds: float) -> None:
    """Light the screen for a few agents, so the look can be seen without
    making an agent work. Used by `--demo`; writes real heartbeats."""

    names = ["Kosika", "coder", "reviewer"]
    now = time.time()
    for name in names:
        glow.heartbeat(name, at=now)
    started = time.time()
    try:
        while time.time() - started < seconds:
            now = time.time()
            for name in names:
                glow.heartbeat(name, at=now)
            time.sleep(1.0)
    finally:
        for name in names:
            glow.stopped(name)


def main() -> None:
    if "--demo" in sys.argv:
        seconds = 12.0
        after = sys.argv.index("--demo") + 1
        if after < len(sys.argv):
            seconds = float(sys.argv[after])
        import threading

        threading.Thread(target=demo, args=(seconds,), daemon=True).start()
        demo_until = time.time() + seconds + 1.5
    else:
        demo_until = 0.0
    # --stay keeps the window for a long night of work, where a quiet
    # minute between attempts is not a reason to go away.
    stay = "--stay" in sys.argv
    screen = Screen()
    pointers: dict[str, Pointer] = {}
    complaints: set[str] = set()
    presence = 0.0
    colour: tuple[int, int, int] | None = None
    last_work = time.time()
    started = time.time()
    try:
        while True:
            now = time.time()
            agents = glow.working()
            if agents:
                last_work = now
            target = glow.glow_colour(agents)
            lights = glow.bulbs(agents)
            if target is not None:
                colour = target if colour is None else glow.ease(colour, target, FRAME / CHANGE)
                presence = min(1.0, presence + FRAME / FADE_IN)
            else:
                presence = max(0.0, presence - FRAME / FADE_OUT)
            # A pointer for each agent, at the spot its name keeps, saying what
            # it is doing. They are the same light: gone when the agent is.
            for rank, agent in enumerate(agents):
                doing = agent.doing
                if len(doing) > 48:
                    doing = doing[:45].rstrip() + "…"
                label = agent.name + ("  ·  " + doing if doing else "")
                try:
                    pointer = pointers.get(agent.name)
                    if pointer is None:
                        pointer = pointers[agent.name] = Pointer(
                            agent.name, agent.colour, screen.screen
                        )
                    across, down = glow.pointer_spot(
                        agent.name,
                        now,
                        screen.width,
                        screen.height,
                        lane=rank,
                        lanes=len(agents),
                    )
                    pointer.place(label, screen.left + across, screen.top + down)
                except OSError as trouble:
                    # A pointer that cannot be drawn must not be silent: the
                    # light would look right while nobody was on the screen.
                    complaint = str(trouble)
                    if complaint not in complaints:
                        complaints.add(complaint)
                        log = Path.home() / ".kosika" / "glow.log"
                        try:
                            log.parent.mkdir(parents=True, exist_ok=True)
                            with log.open("a", encoding="utf-8") as said:
                                said.write(f"pointer: {complaint}\n")
                        except OSError:
                            pass
                    continue
            for name in [name for name in pointers if name not in {a.name for a in agents}]:
                pointers.pop(name).close()
            if presence <= 0.0 or colour is None:
                for pointer in pointers.values():
                    pointer.close()
                pointers.clear()
                screen.hide()
                if demo_until and now > demo_until:
                    return
                if (
                    not stay
                    and now - last_work > QUIET_AFTER
                    and now - started > QUIET_AFTER
                ):
                    return
            else:
                alpha = int(255 * presence * glow.breath(now))
                screen.show(colour, lights, alpha)
            time.sleep(FRAME)
    except KeyboardInterrupt:
        return
    finally:
        for pointer in pointers.values():
            pointer.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Started hidden behind a window, this must leave a trace or it looks
        # like it is simply working.
        import traceback

        log = Path.home() / ".kosika" / "glow.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(traceback.format_exc(), encoding="utf-8")
        raise
