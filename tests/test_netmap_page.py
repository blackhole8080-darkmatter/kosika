"""Studio's Network page: tools/own-network.py's JSON drawn by
examples/netmap/netmap.kos, with every guess said in words."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from kosika import netmap_page

# The made-up Windows samples from tests/test_ownnetwork.py, and the script.
_spec = importlib.util.spec_from_file_location("ownnetwork_samples", Path(__file__).with_name("test_ownnetwork.py"))
_samples = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_samples)
ARP, IPCONFIG, WLAN_NEAR, WLAN_ON, own = (_samples.ARP, _samples.IPCONFIG, _samples.WLAN_NEAR, _samples.WLAN_ON, _samples.own)


def _scan_file(tmp_path, monkeypatch):
    data = own.build(IPCONFIG, ARP, WLAN_ON, WLAN_NEAR, {"192.168.1.40", "192.168.1.77"}, True)
    where = tmp_path / "own-network.json"
    where.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("KOSIKA_NETWORK_FILE", str(where))
    return data


def test_signal_percent_becomes_estimated_dbm():
    assert netmap_page.dbm(100) == -50
    assert netmap_page.dbm(0) == -95
    assert netmap_page.dbm(None) is None


def test_the_scan_has_this_laptop_every_device_and_only_2_4_ghz_neighbours(tmp_path, monkeypatch):
    data = _scan_file(tmp_path, monkeypatch)
    scan, notes = netmap_page.to_scan(data)
    assert scan["router"] == "192.168.1.1"
    assert scan["ssid"] == "HomeNet"
    names = [d["name"] for d in scan["devices"]]
    assert names[0].startswith("this laptop")
    assert names[1:] == ["192.168.1.40", "192.168.1.77"]
    assert all(d["rssi"] == netmap_page.UNKNOWN_DBM for d in scan["devices"][1:])
    assert all(1 <= n["channel"] <= 13 for n in scan["nearby"])
    assert 1 <= scan["channel"] <= 13
    said = " ".join(notes)
    assert "cannot measure their signal" in said
    assert "an estimate" in said


def test_the_page_draws_the_map_with_kosika(tmp_path, monkeypatch):
    _scan_file(tmp_path, monkeypatch)
    shown = netmap_page.page()
    assert shown["missing"] == ""
    assert "<svg" in shown["html"]
    assert "192.168.1.40" in shown["html"]
    assert "read only" in shown["made_by"]


def test_no_scan_yet_says_how_to_make_one(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_NETWORK_FILE", str(tmp_path / "none.json"))
    shown = netmap_page.page()
    assert shown["html"] == ""
    assert "own-network.py" in shown["missing"]
    assert "*" not in netmap_page.read_command() and "_" not in netmap_page.read_command().split('"')[0]
