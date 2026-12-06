import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from desktop.ztp.identity import create_identity
from desktop.ztp.security import client_context, server_context
from desktop.ztp.session import send_to, receive_from

class TLSTransferTests(unittest.TestCase):
    def test_invalid_source_never_opens_connection(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as root, patch("socket.create_connection") as connect:
            with self.assertRaises(FileNotFoundError):
                send_to(("localhost", 1), None, "unused", "", Path(root) / "missing")
            connect.assert_not_called()

    def test_authenticated_transfer(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            a, b = root / "a", root / "b"
            _, af = create_identity(a)
            bh, bf = create_identity(b)
            client = client_context(a / "device.pem", a / "device.key", b / "device.pem")
            server = server_context(b / "device.pem", b / "device.key", a / "device.pem")
            source = root / "sample.bin"
            source.write_bytes(bytes(range(256)) * 4096)
            destination = root / "received"
            destination.mkdir()
            with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
                listener.bind(("127.0.0.1", 0))
                listener.listen(1)
                listener.settimeout(10)
                def receive():
                    conn, _ = listener.accept()
                    with conn:
                        return receive_from(conn, server, af, destination, lambda n, s: True)
                future = pool.submit(receive)
                self.assertTrue(send_to(listener.getsockname(), client, bh, bf, source))
                self.assertEqual(future.result(timeout=35).read_bytes(), source.read_bytes())
