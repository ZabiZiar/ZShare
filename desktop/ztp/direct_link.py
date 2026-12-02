"""Parse an Android Direct Link QR and join its temporary Windows WLAN."""
import base64
from dataclasses import dataclass
import ipaddress
import json
import socket
import ssl
import time
from pathlib import Path
import re
import subprocess
import tempfile
from uuid import uuid4
from xml.etree import ElementTree as ET

from .framing import receive_frame, send_frame
from .pairing import fingerprint, verify_connected_peer
from .pairing_bundle import import_bundle

PREFIX = "zshare:direct:v2:"
WLAN = "http://www.microsoft.com/networking/WLAN/profile/v1"


def bundle_pin(bundle):
    if not isinstance(bundle, str) or len(bundle) > 24000:
        raise ValueError("Invalid certificate bundle")
    data = json.loads(bundle)
    if not isinstance(data, dict) or not isinstance(data.get("certificate"), str):
        raise ValueError("Invalid certificate bundle")
    pin = fingerprint(base64.b64decode(data["certificate"], validate=True))
    import_bundle(bundle, pin)
    return pin


@dataclass(frozen=True)
class DirectLink:
    ssid: str
    password: str
    security: str
    bundle: str
    pin: str
    hosts: tuple[str, ...]
    port: int
    token: str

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
        pin = bundle_pin(bundle)
        host_values, port, token = (data[k] for k in ("hosts", "port", "token"))
        if not isinstance(host_values, list) or len(host_values) > 12:
            raise ValueError("Invalid Direct Link addresses")
        hosts = tuple(str(ipaddress.IPv4Address(value)) for value in host_values)
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid Direct Link port")
        if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{48}", token):
            raise ValueError("Invalid Direct Link token")
        return cls(ssid, password, security, bundle, pin, hosts, port, token)

    def pair(self, local_bundle, *, timeout=24, fallback=None):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.check_hostname = False
        context.load_verify_locations(cadata=import_bundle(self.bundle, self.pin).decode("ascii"))
        deadline = time.monotonic() + timeout
        endpoints = [(host, self.port) for host in self.hosts]
        if fallback is not None:
            try:
                endpoint = fallback()
                if endpoint not in endpoints:
                    endpoints.insert(0, endpoint)
            except (OSError, RuntimeError):
                pass
        while time.monotonic() < deadline and endpoints:
            for endpoint in endpoints:
                try:
                    with socket.create_connection(endpoint, timeout=0.8) as raw:
                        local_address = raw.getsockname()[0]
                        raw.settimeout(3)
                        with context.wrap_socket(raw) as tls:
                            verify_connected_peer(tls, self.pin)
                            send_frame(tls, {"type": "direct-pair", "token": self.token,
                                             "bundle": local_bundle})
                            if receive_frame(tls).get("type") == "paired":
                                return endpoint[0], local_address
                except (OSError, EOFError, ValueError):
                    continue
            time.sleep(0.25)
        raise TimeoutError("Could not reach the phone. Keep its QR open and try again.")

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
