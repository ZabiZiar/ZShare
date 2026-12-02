"""Parse an Android Direct Link QR and join its temporary Windows WLAN."""
import base64
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import tempfile
from uuid import uuid4
from xml.etree import ElementTree as ET

from .pairing import fingerprint
from .pairing_bundle import import_bundle

PREFIX = "zshare:direct:v1:"
WLAN = "http://www.microsoft.com/networking/WLAN/profile/v1"


@dataclass(frozen=True)
class DirectLink:
    ssid: str
    password: str
    security: str
    bundle: str
    pin: str

    @classmethod
    def parse(cls, text):
        if not text.startswith(PREFIX) or len(text) > 8000:
            raise ValueError("Scan the Direct Link QR shown on your phone")
        data = json.loads(text[len(PREFIX):])
        ssid, password, security, bundle = (data[k] for k in ("ssid", "password", "security", "bundle"))
        if not isinstance(ssid, str) or not 1 <= len(ssid.encode()) <= 32:
            raise ValueError("Invalid hotspot name")
        if not isinstance(password, str) or not re.fullmatch(r"[ -~]{8,63}", password):
            raise ValueError("Invalid hotspot password")
        if security not in ("wpa2", "wpa3"):
            raise ValueError("Unsupported hotspot security")
        pin = fingerprint(base64.b64decode(json.loads(bundle)["certificate"], validate=True))
        import_bundle(bundle, pin)
        return cls(ssid, password, security, bundle, pin)

    def profile_xml(self, profile):
        root = ET.Element("WLANProfile", xmlns=WLAN)
        ET.SubElement(root, "name").text = profile
        ssid = ET.SubElement(ET.SubElement(root, "SSIDConfig"), "SSID")
        ET.SubElement(ssid, "hex").text = self.ssid.encode().hex().upper()
        ET.SubElement(root, "connectionType").text = "ESS"
        ET.SubElement(root, "connectionMode").text = "manual"
        security = ET.SubElement(ET.SubElement(root, "MSM"), "security")
        auth = ET.SubElement(security, "authEncryption")
        ET.SubElement(auth, "authentication").text = "WPA3SAE" if self.security == "wpa3" else "WPA2PSK"
        ET.SubElement(auth, "encryption").text = "AES"
        ET.SubElement(auth, "useOneX").text = "false"
        key = ET.SubElement(security, "sharedKey")
        ET.SubElement(key, "keyType").text = "passPhrase"
        ET.SubElement(key, "protected").text = "false"
        ET.SubElement(key, "keyMaterial").text = self.password
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    def join(self):
        profile = "ZShare-" + uuid4().hex
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile.xml"
            path.write_bytes(self.profile_xml(profile))
            wlan("add", "profile", f"filename={path}", "user=current")
        try:
            wlan("connect", f"name={profile}", f"ssid={self.ssid}")
        except Exception:
            remove_profile(profile)
            raise
        return profile


def wlan(*args):
    result = subprocess.run(["netsh", "wlan", *args], capture_output=True, timeout=12,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        message = (result.stdout or result.stderr).decode(errors="replace").strip()
        raise OSError(message or "Windows Wi-Fi command failed")


def remove_profile(profile):
    try:
        wlan("delete", "profile", f"name={profile}")
    except (OSError, subprocess.TimeoutExpired):
        pass
