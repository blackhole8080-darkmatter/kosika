"""Studio's Network page: your own network, read by tools/own-network.py
(a Python script, outside Kosika, read only) and drawn by Kosika
(examples/netmap/netmap.kos).

The script's JSON and the drawing's Scan do not say the same things, so the
page turns one into the other and says, in words, what it had to guess:

  * Windows gives Wi-Fi signal as a percent; the drawing wants dBm. The
    page uses Windows' own rule, dBm = percent / 2 - 100, so it is an
    estimate, not a measurement.
  * A laptop cannot measure another device's signal, only its own. Every
    device but this laptop is drawn on one middle ring, not by signal.
  * The drawing's channel chart is 2.4 GHz (channels 1 to 13); networks on
    5 or 6 GHz are counted and named, not drawn.

Nothing here scans: the page reads the file the script wrote, by default
~/.kosika/network/own-network.json. Studio runs the script only when
asked, and only on Windows, the one place it works.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .agents_home import KOSIKA_HOME

PROGRAM = KOSIKA_HOME / "examples" / "netmap" / "netmap.kos"
SCRIPT = KOSIKA_HOME / "tools" / "own-network.py"

#: Where a device whose signal this laptop cannot know is drawn: mid ring.
UNKNOWN_DBM = -65


def scan_file() -> Path:
    told = os.environ.get("KOSIKA_NETWORK_FILE")
    return Path(told) if told else Path.home() / ".kosika" / "network" / "own-network.json"


def dbm(percent: Any) -> float | None:
    """Windows' signal percent as dBm, by Windows' own rule (an estimate)."""
    if not isinstance(percent, (int, float)):
        return None
    return max(-95.0, min(-20.0, percent / 2 - 100))


def _two_four(channel: Any) -> bool:
    return isinstance(channel, int) and 1 <= channel <= 13


def to_scan(data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The netmap Scan for the script's JSON, and what had to be guessed."""

    notes: list[str] = []
    me = data.get("me") or {}
    wifi = data.get("wifi") or {}
    on = wifi.get("connected") or {}
    own_ssid = on.get("ssid") or ""
    own_dbm = dbm(on.get("signal"))
    if own_dbm is None:
        own_dbm = UNKNOWN_DBM
        notes.append("This laptop's own Wi-Fi signal was not in the file (on a cable, or Wi-Fi off), so the router link is drawn at a middle strength.")
    channel = on.get("channel")
    if not _two_four(channel):
        notes.append(f"You are on channel {channel} ({on.get('band') or '5 or 6 GHz'}); the chart shows 2.4 GHz, so your network is drawn at channel 1 there." if channel else "Your Wi-Fi channel was not in the file; your network is drawn at channel 1 on the chart.")
        channel = 1
    devices: list[dict[str, Any]] = [{"name": "this laptop" + (f" ({me['ip']})" if me.get("ip") else ""), "kind": "pc", "rssi": own_dbm}]
    others = [d for d in data.get("devices") or [] if not d.get("is_router")]
    for device in others:
        devices.append({"name": device.get("ip", "?"), "kind": "phone" if device.get("private_mac") else "device", "rssi": UNKNOWN_DBM})
    if others:
        notes.append(f"{len(others)} other devices: a laptop cannot measure their signal, so they share one middle ring and their '-65 dBm' label is a stand-in, not a reading. 'phone' means a private Wi-Fi address, which phones use; it is a guess.")
    nearby: list[dict[str, Any]] = []
    elsewhere: list[str] = []
    for net in wifi.get("nearby") or []:
        # A network often has a 2.4 GHz and a 5 GHz radio: the chart draws
        # its strongest 2.4 GHz one.
        radios = [b for b in net.get("bssids") or [] if _two_four(b.get("channel")) and dbm(b.get("signal")) is not None]
        if not radios:
            elsewhere.append(net.get("ssid") or "(hidden)")
            continue
        best = max(radios, key=lambda b: b["signal"])
        rssi = dbm(best["signal"])
        nearby.append({"ssid": net.get("ssid") or "(hidden)", "channel": best["channel"], "rssi": rssi,
                       "own": bool(own_ssid) and net.get("ssid") == own_ssid})
    if elsewhere:
        notes.append(f"{len(elsewhere)} networks on 5 or 6 GHz are not on the 2.4 GHz chart: " + ", ".join(elsewhere[:8]) + ("…" if len(elsewhere) > 8 else "") + ".")
    notes.append("Signal in dBm is worked out from Windows' percent (percent / 2 - 100): an estimate.")
    scan = {"router": me.get("gateway") or "your router", "ssid": own_ssid or "(not on Wi-Fi)", "channel": channel,
            "rssi": own_dbm, "devices": devices, "nearby": nearby}
    return scan, notes


def draw(scan: dict[str, Any]) -> str:
    """The map's page, drawn by examples/netmap/netmap.kos."""

    from .checker import check
    from .execution import ExecutionLimits
    from .modules import load_program
    from .runtime import run

    loaded = load_program(PROGRAM)
    check(loaded)
    made = run(loaded, "netmap", None, inputs={"s": scan}, limits=ExecutionLimits(max_function_calls=300_000))
    return str(made.get("html", ""))


def page() -> dict[str, Any]:
    """What the Network page shows: the map, or why there is none."""

    where = scan_file()
    if not where.is_file():
        return {"html": "", "notes": [], "where": str(where), "when": "",
                "missing": "No scan yet. Read your own network once (Windows only, read only): " + read_command()}
    try:
        data = json.loads(where.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"html": "", "notes": [], "where": str(where), "when": "", "missing": f"The scan file could not be read: {exc}"}
    scan, notes = to_scan(data)
    return {"html": draw(scan), "notes": notes, "where": str(where), "when": str(data.get("when", "")),
            "made_by": str(data.get("made_by", "")), "missing": "", "devices": len(scan["devices"]), "nearby": len(scan["nearby"])}


def read_command() -> str:
    return f'py -3.12 "{SCRIPT}"'


def can_read() -> bool:
    """Kosi offers to read the network only where the script can run."""

    return os.name == "nt" and SCRIPT.is_file()


def read_now() -> dict[str, Any]:
    """Runs tools/own-network.py once (read only, own subnet), when asked."""

    if os.name != "nt":
        return {"ok": False, "said": "Reading the network works on Windows only (it uses ipconfig, arp and netsh)."}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run([sys.executable, str(SCRIPT), "--out", str(scan_file())], capture_output=True, text=True,
                              timeout=180, encoding="utf-8", errors="replace", creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "said": f"The scan did not finish: {exc}"}
    return {"ok": done.returncode == 0, "said": (done.stdout or done.stderr or "").strip()[-600:]}
