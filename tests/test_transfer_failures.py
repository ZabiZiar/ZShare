from contextlib import contextmanager
import hashlib
import socket
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from desktop.ztp.framing import receive_frame, send_frame
from desktop.ztp.transfer import receive_file, send_file


@contextmanager
def pair():
    a, b = socket.socketpair()
    with a, b:
        a.settimeout(5)
        b.settimeout(5)
        yield a, b


class ReceiveFailureTests(unittest.TestCase):
    def test_rejected_or_interrupted_payload_is_removed(self):
        for payload, error in [(b"bad", ValueError), (b"x", EOFError)]:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as directory:
                with ThreadPoolExecutor(1) as pool, pair() as sockets:
                    sender, receiver = sockets
                    future = pool.submit(receive_file, receiver, directory, lambda *_: True)
                    send_frame(sender, {"type": "offer", "id": str(uuid.uuid4()), "name": "partial.bin",
                                       "length": "3", "sha256": hashlib.sha256(b"xyz").hexdigest()})
                    self.assertEqual(receive_frame(sender)["type"], "accept")
                    sender.sendall(payload)
                    sender.shutdown(socket.SHUT_WR)
                    with self.assertRaises(error):
                        future.result(timeout=5)
                    self.assertEqual(list(Path(directory).iterdir()), [])

    def test_batch_keeps_completed_file_on_duplicate(self):
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "received"
            destination.mkdir()
            source = Path(root) / "تش.bin"
            source.touch()
            for expected in (True, False):
                with pair() as (a, b), ThreadPoolExecutor(1) as pool:
                    future = pool.submit(receive_file, b, destination, lambda *_: True)
                    self.assertEqual(send_file(a, source), expected)
                    self.assertEqual(future.result(timeout=5) is not None, expected)
            self.assertEqual((destination / source.name).read_bytes(), b"")
