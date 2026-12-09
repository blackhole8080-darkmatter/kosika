"""Your own network, read only, written as one JSON file for Kosika to draw.

    py -3.12 tools/own-network.py
    py -3.12 tools/own-network.py --no-sweep --out my-network.json

Windows only, standard library only. What it reads, and nothing else:

  1. ipconfig: this laptop's own address, subnet mask and router (gateway).
  2. A ping sweep of this laptop's OWN subnet, so devices that are on but
     quiet show up in the next step. Never wider than the /24 around your
     own address, and only when that address is private (10.x, 172.16-31.x,
     192.168.x). Skip it with --no-sweep.
  3. arp -a: the devices this laptop has seen on its own network.
  4. netsh wlan show interfaces and netsh wlan show networks mode=bssid:
     the Wi-Fi you are on, and the names, signal, channel and band of the
     Wi-Fi networks nearby that Windows already lists. That is passive: it
     is the same list as the Wi-Fi menu. Windows 11 may ask for location
     permission (Settings, Privacy, Location) before it shows them.

What it never does: scan or probe anything outside your own subnet, try to
join or log in to any network, or read any password.

A laptop cannot see how other people's networks connect inside, so the file
says only what this laptop can see. The JSON goes to
~/.kosika/network/own-network.json unless --out names another file.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

LIMITS = [
    "Only this laptop's own subnet is swept, and never more than 254 addresses.",
    "Devices that block ping and have not talked to this laptop may be missing.",
    "Nearby Wi-Fi is the list Windows already shows; how other networks connect inside cannot be seen from here.",
    "Windows in another language than English may label fields differently; unread fields are left out, never guessed.",
]


# ------------------------------------------------------------------ reading

def _after_colon(line: str) -> str:
    return line.split(":", 1)[1].strip() if ":" in line else ""


def _clean_ip(text: str) -> str:
    # ipconfig writes "192.168.1.5(Preferred)"
    return re.sub(r"\(.*?\)", "", text).strip()


def parse_ipconfig(text: str) -> list[dict[str, str]]:
    """Every adapter that has an IPv4 address: address, mask and gateway."""

    adapters: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    want_gateway = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if line and not line.startswith(" ") and line.endswith(":"):
            current = {"adapter": line[:-1].strip()}
            adapters.append(current)
            want_gateway = False
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("IPv4 Address"):
            current["ip"] = _clean_ip(_after_colon(stripped))
            want_gateway = False
        elif stripped.startswith("Subnet Mask"):
            current["mask"] = _after_colon(stripped)
        elif stripped.startswith("Default Gateway"):
            value = _after_colon(stripped)
            want_gateway = True
            if _is_ipv4(value):
                current["gateway"] = value
                want_gateway = False
        elif want_gateway and _is_ipv4(stripped):
            # The IPv4 gateway can sit on the line after an IPv6 one.
            current["gateway"] = stripped
            want_gateway = False
        elif stripped and ":" in stripped:
            want_gateway = False
    return [a for a in adapters if a.get("ip")]


def _is_ipv4(text: str) -> bool:
    try:
        ipaddress.IPv4Address(text)
        return True
    except ValueError:
        return False


def pick_adapter(adapters: list[dict[str, str]]) -> dict[str, str] | None:
    """The adapter that reaches the internet: the one with a gateway."""

    with_gateway = [a for a in adapters if a.get("gateway") and a.get("mask")]
    return with_gateway[0] if with_gateway else None


def sweep_targets(ip: str, mask: str) -> list[str]:
    """The addresses a sweep may ping: this laptop's own subnet, private
    addresses only, at most the /24 around its own address."""

    me = ipaddress.IPv4Address(ip)
    if not me.is_private or me.is_loopback or me.is_link_local:
        return []
    network = ipaddress.IPv4Network(f"{ip}/{mask}", strict=False)
    if network.prefixlen < 24:
        network = ipaddress.IPv4Network(f"{ip}/24", strict=False)
    return [str(host) for host in network.hosts() if host != me]


def parse_arp(text: str) -> list[dict[str, Any]]:
    """The devices in arp -a, with the interface they were seen on."""

    found: list[dict[str, Any]] = []
    interface = ""
    for raw in text.splitlines():
        line = raw.strip()
        head = re.match(r"Interface:\s*([\d.]+)", line)
        if head:
            interface = head.group(1)
            continue
        row = re.match(r"([\d.]+)\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})\s+(\w+)", line)
        if row and _is_ipv4(row.group(1)):
            address = ipaddress.IPv4Address(row.group(1))
            mac = row.group(2).lower()
            # Broadcast and multicast entries are not devices.
            if address.is_multicast or mac == "ff-ff-ff-ff-ff-ff" or row.group(1).endswith(".255"):
                continue
            found.append({"ip": row.group(1), "mac": mac, "seen_as": row.group(3).lower(), "interface": interface})
    return found


def parse_wlan_interfaces(text: str) -> dict[str, Any]:
    """The Wi-Fi this laptop is on now."""

    keys = {"SSID": "ssid", "BSSID": "bssid", "Signal": "signal", "Channel": "channel", "Band": "band",
            "Radio type": "radio", "State": "state", "Authentication": "auth"}
    on: dict[str, Any] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if ":" not in line:
            continue
        name, value = (part.strip() for part in line.split(":", 1))
        if name in keys and keys[name] not in on:
            on[keys[name]] = value
    if "signal" in on:
        on["signal"] = _percent(on["signal"])
    if "channel" in on:
        on["channel"] = _number(on["channel"])
    return on if on.get("ssid") else {}


def _percent(text: Any) -> int | None:
    match = re.match(r"(\d+)", str(text))
    return int(match.group(1)) if match else None


_number = _percent


def parse_wlan_networks(text: str) -> list[dict[str, Any]]:
    """netsh wlan show networks mode=bssid: each network and its radios."""

    networks: list[dict[str, Any]] = []
    network: dict[str, Any] | None = None
    radio: dict[str, Any] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if ":" not in line:
            continue
        name, value = (part.strip() for part in line.split(":", 1))
        if re.fullmatch(r"SSID \d+", name):
            network = {"ssid": value or "(hidden)", "bssids": []}
            networks.append(network)
            radio = None
        elif network is None:
            continue
        elif name == "Authentication":
            network["auth"] = value
        elif name == "Encryption":
            network["encryption"] = value
        elif re.fullmatch(r"BSSID \d+", name):
            radio = {"bssid": value.lower()}
            network["bssids"].append(radio)
        elif radio is not None and name == "Signal":
            radio["signal"] = _percent(value)
        elif radio is not None and name == "Radio type":
            radio["radio"] = value
        elif radio is not None and name == "Band":
            radio["band"] = value
        elif radio is not None and name == "Channel":
            radio["channel"] = _number(value)
    for net in networks:
        signals = [b["signal"] for b in net["bssids"] if b.get("signal") is not None]
        net["best_signal"] = max(signals) if signals else None
    networks.sort(key=lambda n: -(n["best_signal"] or 0))
    return networks


# ------------------------------------------------------------- running it

def _run(command: list[str], timeout: float = 30) -> str:
    extra: dict[str, Any] = {}
    if os.name == "nt":
        extra["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                              encoding="utf-8", errors="replace", **extra)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout or ""


def _ping(ip: str) -> bool:
    out = _run(["ping", "-n", "1", "-w", "400", ip], timeout=5)
    return "TTL=" in out.upper()


def sweep(targets: list[str]) -> set[str]:
    with ThreadPoolExecutor(max_workers=32) as pool:
        return {ip for ip, up in zip(targets, pool.map(_ping, targets)) if up}


def build(ipconfig: str, arp: str, wlan_on: str, wlan_near: str, answered: set[str],
          swept: bool) -> dict[str, Any]:
    """The JSON for Kosika, from the commands' text: no command runs here."""

    adapter = pick_adapter(parse_ipconfig(ipconfig))
    me: dict[str, Any] = {}
    devices: list[dict[str, Any]] = []
    if adapter:
        network = ipaddress.IPv4Network(f"{adapter['ip']}/{adapter['mask']}", strict=False)
        me = {"ip": adapter["ip"], "mask": adapter["mask"], "gateway": adapter["gateway"],
              "subnet": str(network), "adapter": adapter["adapter"]}
        seen: dict[str, dict[str, Any]] = {}
        for row in parse_arp(arp):
            if row["interface"] and row["interface"] != adapter["ip"]:
                continue
            if ipaddress.IPv4Address(row["ip"]) not in network:
                continue
            seen[row["ip"]] = {"ip": row["ip"], "mac": row["mac"], "seen_as": row["seen_as"]}
        for ip in answered:
            seen.setdefault(ip, {"ip": ip, "mac": None, "seen_as": "ping only"})
        for ip, device in seen.items():
            device["answered_ping"] = ip in answered if swept else None
            device["is_router"] = ip == adapter["gateway"]
            # A locally administered MAC is usually a phone's private Wi-Fi address.
            mac = device.get("mac")
            device["private_mac"] = bool(mac) and int(mac.split("-")[0], 16) & 2 == 2
            devices.append(device)
        devices.sort(key=lambda d: (not d["is_router"], ipaddress.IPv4Address(d["ip"])))
    return {
        "made_by": "tools/own-network.py (a Python script, outside Kosika); read only",
        "when": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "me": me,
        "devices": devices,
        "swept": swept,
        "wifi": {"connected": parse_wlan_interfaces(wlan_on), "nearby": parse_wlan_networks(wlan_near)},
        "limits": LIMITS,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=Path.home() / ".kosika" / "network" / "own-network.json")
    parser.add_argument("--no-sweep", action="store_true", help="do not ping your own subnet first")
    args = parser.parse_args(argv)
    if os.name != "nt":
        print("own-network reads Windows' own tools (ipconfig, arp, netsh): run it on the Windows laptop.")
        return 2
    ipconfig = _run(["ipconfig"])
    adapter = pick_adapter(parse_ipconfig(ipconfig))
    if adapter is None:
        print("No network with a router was found: is the laptop connected?")
        return 1
    answered: set[str] = set()
    targets = [] if args.no_sweep else sweep_targets(adapter["ip"], adapter["mask"])
    if targets:
        print(f"Pinging your own subnet ({len(targets)} addresses)...")
        answered = sweep(targets)
    data = build(ipconfig, _run(["arp", "-a"]), _run(["netsh", "wlan", "show", "interfaces"]),
                 _run(["netsh", "wlan", "show", "networks", "mode=bssid"]), answered, bool(targets))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    near = data["wifi"]["nearby"]
    print(f"{len(data['devices'])} device(s) on {data['me']['subnet']}, {len(near)} Wi-Fi network(s) nearby.")
    if not near:
        print("No nearby Wi-Fi listed: Windows may need Location turned on (Settings, Privacy, Location).")
    print(f"Written: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
