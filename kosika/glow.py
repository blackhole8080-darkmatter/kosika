"""The light that says an agent is working on this desktop.

Claude in Chrome lights the edge of the page while it works. This does the
same for a whole screen: a soft glow along the screen's edges while an agent
is acting, fading in when it starts and out when it stops, in that agent's
own colour — the colour of its pointer. When several agents work at once the
edges take the blend of their colours and the small light at the far end
carries one bulb for each of them, so two agents look like two agents.

Nothing here draws to a screen: `paint` turns a colour and a few bulbs into
the pixels of a see-through bitmap, and `glow.py` beside the hands puts that
bitmap on the desktop with per-pixel alpha. Everything that can be got wrong
about the light — its colour, its blend, its breathing — is decided here,
where it can be tested without a screen.

An agent says it is working by writing ~/.kosika/glow/<name>.json. The file
going quiet is how the light learns the agent has stopped: nothing has to
announce the end, and a crash still fades out.
"""

from __future__ import annotations

import colorsys
import hashlib
import json
import math
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

#: How long a heartbeat keeps an agent lit after its last action.
FRESH = 4.0
#: How wide the glowing band along each edge is, in pixels of the bitmap.
EDGE = 46
#: Breathing: the light is never off while working, and never quite full.
LOW, HIGH = 0.30, 0.92
#: One breath lasts this long, in seconds.
BREATH = 3.4

Colour = tuple[int, int, int]

#: Agents that have a colour by design rather than one made from their name.
PALETTE: dict[str, Colour] = {
    "kosika": (255, 122, 0),  # Kosika's orange, the ring's colour
}


def folder() -> Path:
    """Where the heartbeats live."""

    return Path(os.environ.get("KOSIKA_GLOW_HOME") or (Path.home() / ".kosika" / "glow"))


def colour_for(name: str) -> Colour:
    """An agent's colour: by design if it has one, else made from its name.

    Made from the name so it never changes between runs — the pointer, the
    ring and the light are the same colour without anyone having to agree on
    a list, and two agents are told apart by hue.
    """

    known = PALETTE.get(name.strip().lower())
    if known is not None:
        return known
    # A stable number from the name, unlike Python's hash, which changes per run.
    seed = int.from_bytes(hashlib.sha256(name.strip().lower().encode("utf-8")).digest()[:4], "big")
    hue = (seed % 360) / 360.0
    red, green, blue = colorsys.hsv_to_rgb(hue, 0.78, 1.0)
    return (round(red * 255), round(green * 255), round(blue * 255))


def mix(colours: list[Colour], weights: list[float] | None = None) -> Colour:
    """One colour out of several, each as much as it counts for."""

    if not colours:
        return (0, 0, 0)
    weights = weights or [1.0] * len(colours)
    total = sum(weights) or 1.0
    parts = [
        sum(colour[index] * weight for colour, weight in zip(colours, weights)) / total
        for index in range(3)
    ]
    return tuple(round(part) for part in parts)  # type: ignore[return-value]


def ease(one: Colour, other: Colour, done: float) -> Colour:
    """The colour part of the way from one to the other, so a change is seen
    as a change and not as a flicker."""

    done = min(1.0, max(0.0, done))
    return mix([one, other], [1.0 - done, done])


def breath(seconds: float) -> float:
    """How bright the light is at this moment: full, then dimmer, then full."""

    wave = (math.sin(2 * math.pi * seconds / BREATH - math.pi / 2) + 1) / 2
    return LOW + (HIGH - LOW) * wave


@dataclass
class Working:
    name: str
    colour: Colour
    since: float  # seconds since the last heartbeat
    #: What the agent is doing, for the label beside its pointer.
    doing: str = ""

    @property
    def weight(self) -> float:
        """A fresh agent colours the edge more than one that just stopped."""

        return max(0.05, 1.0 - self.since / FRESH)


def pointer_spot(
    name: str,
    now: float,
    width: int,
    height: int,
    margin: int = 90,
    lane: int = 0,
    lanes: int = 1,
) -> tuple[int, int]:
    """Where an agent's pointer is on the screen at this moment.

    A slow figure of eight, one loop every half minute or so, at a pace and
    a phase that belong to the agent's name — so three agents are three
    pointers crossing the screen at different times rather than one jitter.
    Kept inside a margin, because a pointer pinned to the edge reads as a
    stuck one.
    """

    seed = sum(ord(letter) for letter in name_of(name))
    turn = 30.0 + seed % 13  # seconds per loop, so they never march together
    phase = (seed % 360) * math.pi / 180.0
    step = now / turn * 2.0 * math.pi + phase
    span_x = max(1, width - 2 * margin)
    span_y = max(1, height - 2 * margin)
    # Each agent keeps to its own band across the screen, so three pointers
    # never pile into one place and read as one pointer.
    band = span_x / max(1, lanes)
    x = margin + lane * band + band * (0.5 + 0.44 * math.sin(step))
    y = margin + span_y * (0.5 + 0.34 * math.sin(2.0 * step + 0.7))
    return int(x), int(y)


def working(now: float | None = None, fresh: float = FRESH, where: Path | None = None) -> list[Working]:
    """Every agent still working here, the busiest first."""

    moment = time.time() if now is None else now
    found: list[Working] = []
    for path in sorted((where or folder()).glob("*.json")):
        try:
            said = json.loads(path.read_text(encoding="utf-8"))
            at = float(said.get("at", path.stat().st_mtime))
        except (OSError, ValueError):
            continue
        since = moment - at
        if since > fresh:
            continue
        name = str(said.get("name") or path.stem)
        found.append(Working(name, colour_for(name), since, str(said.get("doing") or "")))
    found.sort(key=lambda agent: agent.since)
    return found


def glow_colour(agents: list[Working]) -> Colour | None:
    """The colour of the edges: theirs, blended, if there is anyone working."""

    if not agents:
        return None
    return mix([agent.colour for agent in agents], [agent.weight for agent in agents])


def bulbs(agents: list[Working], most: int = 6) -> list[Colour]:
    """One small light for each agent working, in that agent's own colour."""

    return [agent.colour for agent in agents[:most]]


def name_of(name: str) -> str:
    """A name that is safe as a file name, and the same every time."""

    return re.sub(r"[^A-Za-z0-9_.-]+", "-", name.strip()) or "Kosika"


def heartbeat(
    name: str,
    where: Path | None = None,
    at: float | None = None,
    doing: str = "",
) -> Path:
    """Say this agent is working now: the light fades in, and stays while it
    does. `doing` is shown beside the agent's pointer."""

    place = where or folder()
    place.mkdir(parents=True, exist_ok=True)
    path = place / f"{name_of(name)}.json"
    said: dict[str, object] = {"name": name, "at": time.time() if at is None else at}
    if doing:
        said["doing"] = doing
    path.write_text(json.dumps(said), encoding="utf-8")
    return path


def stopped(name: str, where: Path | None = None) -> None:
    """Stop now rather than fading out on the heartbeat's own clock."""

    try:
        ((where or folder()) / f"{name_of(name)}.json").unlink()
    except OSError:
        pass


def edge_alpha(x: int, y: int, width: int, height: int, edge: int = EDGE) -> float:
    """How strong the glow is at a pixel: full at the screen's edge, nothing
    past the band, and softer as it goes in — no hard line anywhere."""

    inside = min(x, y, width - 1 - x, height - 1 - y)
    if inside >= edge:
        return 0.0
    reach = 1.0 - inside / float(edge)
    return reach * reach


def paint(
    width: int,
    height: int,
    colour: Colour,
    lights: list[Colour] | None = None,
    edge: int = EDGE,
    bulb_at: str = "bottom-right",
) -> tuple[bytes, int, int]:
    """The see-through bitmap of the glow, as Windows wants it.

    Blue, green, red, alpha per pixel, each colour already multiplied by its
    alpha. Kept small on purpose: the window stretches it to the screen, and
    a soft glow has nothing to gain from full resolution.
    """

    red, green, blue = colour
    pixels = bytearray(width * height * 4)
    for y in range(height):
        row = y * width * 4
        for x in range(width):
            strength = edge_alpha(x, y, width, height, edge)
            if strength <= 0.0:
                continue
            alpha = int(255 * strength)
            spot = row + x * 4
            pixels[spot] = blue * alpha // 255
            pixels[spot + 1] = green * alpha // 255
            pixels[spot + 2] = red * alpha // 255
            pixels[spot + 3] = alpha
    for index, light in enumerate(lights or []):
        _bulb(pixels, width, height, light, index, len(lights or []), bulb_at)
    return bytes(pixels), width, height


def _bulb(
    pixels: bytearray,
    width: int,
    height: int,
    colour: Colour,
    index: int,
    count: int,
    where: str,
) -> None:
    """One small light at the far end of the screen, for one agent."""

    radius = max(4, min(width, height) // 90)
    inset = radius * 4
    right_side = where.endswith("right")
    spacing = radius * 3
    centre_y = (height - inset) if where.startswith("bottom") else inset
    start_x = (width - inset) if right_side else inset
    direction = -1 if right_side else 1
    centre_x = start_x + direction * index * spacing
    red, green, blue = colour
    for y in range(max(0, centre_y - radius), min(height, centre_y + radius + 1)):
        for x in range(max(0, centre_x - radius), min(width, centre_x + radius + 1)):
            distance = math.hypot(x - centre_x, y - centre_y)
            if distance > radius:
                continue
            alpha = int(255 * (1.0 - distance / radius) ** 1.5)
            if alpha <= 0:
                continue
            spot = (y * width + x) * 4
            # Lights are brighter than the band, and are added, not replaced.
            pixels[spot] = min(255, pixels[spot] + blue * alpha // 255)
            pixels[spot + 1] = min(255, pixels[spot + 1] + green * alpha // 255)
            pixels[spot + 2] = min(255, pixels[spot + 2] + red * alpha // 255)
            pixels[spot + 3] = max(pixels[spot + 3], alpha)
    del count
