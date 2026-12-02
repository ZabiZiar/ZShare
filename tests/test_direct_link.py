import json
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from desktop.ztp.direct_link import DirectLink, PREFIX, WLAN
from desktop.ztp.identity import create_identity
from desktop.ztp.pairing_bundle import export_bundle


class DirectLinkTests(unittest.TestCase):
    def test_profile_and_pin_from_direct_qr(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "device"
            _, pin = create_identity(folder)
            bundle = export_bundle((folder / "device.pem").read_bytes())
            data = {"ssid": "ZShare<&", "password": "temporary<&",
                    "security": "wpa2", "bundle": bundle, "hosts": ["192.168.49.1"],
                    "token": "ab" * 24, "port": 8766}
            link = DirectLink.parse(PREFIX + json.dumps(data))
            self.assertEqual(link.pin, pin)
            profile = ET.fromstring(link.profile_xml("ZShare-test"))
            ns = {"w": WLAN}
            self.assertEqual(profile.findtext(".//w:hex", namespaces=ns), "5A53686172653C26")
            self.assertEqual(profile.findtext(".//w:keyMaterial", namespaces=ns), data["password"])
            data["security"] = "open"
            with self.assertRaises(ValueError):
                DirectLink.parse(PREFIX + json.dumps(data))
