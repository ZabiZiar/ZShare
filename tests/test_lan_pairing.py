import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import socket
import ssl
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from desktop.ztp.framing import receive_frame, send_frame
from desktop.ztp.identity import create_identity
from desktop.ztp.lan_pairing import LanPairing
from desktop.ztp.pc_qr import ALPHABET, PREFIX, encode_pc_qr
from desktop.ztp.pairing_bundle import export_bundle


COMPACT_FIXTURE = 'ZSHARE3:SEGN-7RVLRVLRVLRVLRVLRVLRVLRVLRVLRVLRVL3WLZDL4606J7RVLRVLRVLRVLRVLRVL636IB010:'


def decode_payload(payload):
    assert payload.startswith(PREFIX) and payload.endswith(":")
    text = payload[len(PREFIX):-1]
    out = bytearray()
    for index in range(0, len(text), 3):
        block = text[index:index + 3]
        number = sum(ALPHABET.index(char) * 45 ** position for position, char in enumerate(block))
        out.extend(number.to_bytes(len(block) - 1, "big"))
    return out


class LanPairingTests(unittest.TestCase):
    def test_direct_qr_does_not_require_existing_lan(self):
        with tempfile.TemporaryDirectory() as root:
            pc = Path(root) / "pc"
            create_identity(pc)
            cert = pc / "device.pem"
            credentials = {"ssid": "DIRECT-ZShare-ABC123", "passphrase": "AA" * 12}
            with patch("socket.getaddrinfo", side_effect=OSError("No LAN")):
                pairing = LanPairing(cert, pc / "device.key", export_bundle(cert.read_bytes()),
                                     credentials=credentials)
            try:
                qr = decode_payload(pairing.payload)
                self.assertEqual(qr[0], 0x80)
                self.assertEqual(int.from_bytes(qr[1:3], "big"), pairing.listener.getsockname()[1])
                self.assertEqual(qr[27:30].hex(), "abc123")
                self.assertEqual(qr[30:42].hex(), credentials["passphrase"].lower())
                self.assertEqual(qr[42:], ssl.PEM_cert_to_DER_cert(cert.read_text()))
            finally:
                pairing.close()


    def test_shared_android_qr_fixture(self):
        fixture = encode_pc_qr('{"version":1,"certificate":"MAMCAQE="}', ["192.168.137.1"],
                               8766, "ab" * 24,
                               {"ssid": "DIRECT-ZShare-123ABC", "passphrase": "AB" * 12})
        self.assertEqual(fixture, COMPACT_FIXTURE)

    def test_qr_token_authenticates_peer_over_tls(self):
        with tempfile.TemporaryDirectory() as root, ThreadPoolExecutor(1) as pool:
            pc = Path(root) / "pc"
            phone = Path(root) / "phone"
            create_identity(pc)
            _, pin = create_identity(phone)
            cert = pc / "device.pem"
            phone_bundle = export_bundle((phone / "device.pem").read_bytes())
            addresses = [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("192.168.1.20", 0))]
            with patch("socket.getaddrinfo", return_value=addresses):
                pairing = LanPairing(cert, pc / "device.key", export_bundle(cert.read_bytes()))
            cancel = Event()
            try:
                pending = pool.submit(pairing.await_peer, cancel)
                qr = decode_payload(pairing.payload)
                self.assertEqual(qr[0], 1)
                self.assertEqual(qr[27:31], socket.inet_aton("192.168.1.20"))
                offer = {"port": int.from_bytes(qr[1:3], "big"), "token": qr[3:27].hex()}
                legacy = "zshare:pc:v1:" + json.dumps({"hosts": ["192.168.1.20"],
                    "bundle": export_bundle(cert.read_bytes()), **offer}, separators=(",", ":"))
                self.assertLess(len(pairing.payload), len(legacy))
                context = ssl.create_default_context(cafile=str(cert))
                context.check_hostname = False
                for token in ("0" * 48, offer["token"]):
                    with socket.create_connection(("127.0.0.1", offer["port"]), timeout=3) as raw:
                        with context.wrap_socket(raw) as tls:
                            send_frame(tls, {"type": "direct-pair", "token": token, "bundle": phone_bundle})
                            if token != offer["token"]:
                                with self.assertRaises(EOFError):
                                    receive_frame(tls)
                            else:
                                self.assertEqual(receive_frame(tls), {"type": "paired"})
                self.assertEqual(pending.result(4), (phone_bundle, pin, "127.0.0.1", "127.0.0.1"))
            finally:
                cancel.set()
                pairing.close()
