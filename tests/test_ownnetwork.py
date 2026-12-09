"""tools/own-network.py reads only this laptop's own network, from the text of
Windows' own tools. The samples below are shaped like real English Windows 11
output; every address and name in them is made up."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("own_network", ROOT / "tools" / "own-network.py")
own = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(own)

IPCONFIG = """
Windows IP Configuration


Ethernet adapter vEthernet (WSL):

   Connection-specific DNS Suffix  . :
   IPv4 Address. . . . . . . . . . . : 172.29.80.1
   Subnet Mask . . . . . . . . . . . : 255.255.240.0
   Default Gateway . . . . . . . . . :

Wireless LAN adapter Wi-Fi:

   Connection-specific DNS Suffix  . : home
   IPv6 Address. . . . . . . . . . . : fd00::1234
   IPv4 Address. . . . . . . . . . . : 192.168.1.23(Preferred)
   Subnet Mask . . . . . . . . . . . : 255.255.255.0
   Default Gateway . . . . . . . . . : fe80::1%12
                                       192.168.1.1
"""

ARP = """
Interface: 172.29.80.1 --- 0x2f
  Internet Address      Physical Address      Type
  172.29.95.255         ff-ff-ff-ff-ff-ff     static

Interface: 192.168.1.23 --- 0xc
  Internet Address      Physical Address      Type
  192.168.1.1           a0-b1-c2-d3-e4-f5     dynamic
  192.168.1.40          3a-11-22-33-44-55     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
  239.255.255.250       01-00-5e-7f-ff-fa     static
"""

WLAN_ON = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Wireless adapter
    State                  : connected
    SSID                   : HomeNet
    BSSID                  : a0:b1:c2:d3:e4:f6
    Network type           : Infrastructure
    Radio type             : 802.11ax
    Authentication         : WPA2-Personal
    Band                   : 5 GHz
    Channel                : 44
    Signal                 : 88%
"""

WLAN_NEAR = """
Interface name : Wi-Fi
There are 2 networks currently visible.

SSID 1 : Cafe Guest
    Network type            : Infrastructure
    Authentication          : Open
    Encryption              : None
    BSSID 1                 : 10:20:30:40:50:60
         Signal             : 31%
         Radio type         : 802.11n
         Band               : 2.4 GHz
         Channel            : 6

SSID 2 : HomeNet
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
    Encryption              : CCMP
    BSSID 1                 : A0:B1:C2:D3:E4:F6
         Signal             : 88%
         Radio type         : 802.11ax
         Band               : 5 GHz
         Channel            : 44
    BSSID 2                 : a0:b1:c2:d3:e4:f7
         Signal             : 70%
         Radio type         : 802.11ax
         Band               : 2.4 GHz
         Channel            : 1
"""


class OwnNetworkTests(unittest.TestCase):
    def test_the_adapter_with_a_router_is_mine(self) -> None:
        me = own.pick_adapter(own.parse_ipconfig(IPCONFIG))
        self.assertEqual((me["ip"], me["mask"], me["gateway"]), ("192.168.1.23", "255.255.255.0", "192.168.1.1"))

    def test_the_sweep_stays_inside_my_own_private_slash_24(self) -> None:
        hosts = own.sweep_targets("192.168.1.23", "255.255.255.0")
        self.assertEqual(len(hosts), 253)
        self.assertNotIn("192.168.1.23", hosts)
        self.assertTrue(all(h.startswith("192.168.1.") for h in hosts))
        # A wide office mask is cut to the /24 around me.
        self.assertEqual(len(own.sweep_targets("10.4.7.9", "255.255.0.0")), 253)
        # A public address is never swept.
        self.assertEqual(own.sweep_targets("8.8.4.4", "255.255.255.0"), [])

    def test_arp_keeps_devices_and_drops_broadcast_and_multicast(self) -> None:
        rows = own.parse_arp(ARP)
        self.assertEqual([r["ip"] for r in rows], ["192.168.1.1", "192.168.1.40"])

    def test_nearby_wifi_is_read_strongest_first(self) -> None:
        near = own.parse_wlan_networks(WLAN_NEAR)
        self.assertEqual([n["ssid"] for n in near], ["HomeNet", "Cafe Guest"])
        self.assertEqual(near[0]["best_signal"], 88)
        self.assertEqual([(b["band"], b["channel"]) for b in near[0]["bssids"]], [("5 GHz", 44), ("2.4 GHz", 1)])
        self.assertEqual(near[1]["auth"], "Open")

    def test_the_whole_file_has_my_devices_only(self) -> None:
        data = own.build(IPCONFIG, ARP, WLAN_ON, WLAN_NEAR, {"192.168.1.40", "192.168.1.77"}, True)
        self.assertEqual(data["me"]["subnet"], "192.168.1.0/24")
        self.assertEqual([d["ip"] for d in data["devices"]], ["192.168.1.1", "192.168.1.40", "192.168.1.77"])
        router, phone, quiet = data["devices"]
        self.assertTrue(router["is_router"])
        self.assertFalse(router["answered_ping"])
        self.assertTrue(phone["private_mac"])
        self.assertEqual(quiet["seen_as"], "ping only")
        self.assertEqual(data["wifi"]["connected"]["ssid"], "HomeNet")
        self.assertEqual(data["wifi"]["connected"]["signal"], 88)
        self.assertIn("read only", data["made_by"])
        self.assertNotIn("password", str(data).lower())

    def test_outside_windows_it_says_so(self) -> None:
        if own.os.name == "nt":
            self.skipTest("on Windows it really runs")
        self.assertEqual(own.main(["--no-sweep"]), 2)


if __name__ == "__main__":
    unittest.main()
