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
from desktop.ztp.lan_pairing import LanPairing, PREFIX
from desktop.ztp.pairing_bundle import export_bundle


class LanPairingTests(unittest.TestCase):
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
                offer = json.loads(pairing.payload.removeprefix(PREFIX))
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
