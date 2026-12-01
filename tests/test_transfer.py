from contextlib import contextmanager

@contextmanager
def socket_pair():
    a, b = socket.socketpair()
    with a, b:
        yield a, b

import socket
import tempfile
import threading
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from desktop.ztp.transfer import send_file, receive_file, safe_name

class TransferTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as dst:
            source = Path(src) / "test.bin"
            source.write_bytes(bytes(range(256)) * 4096)
            with socket_pair() as (a,b), ThreadPoolExecutor(max_workers=1) as pool:
                a.settimeout(5)
                b.settimeout(5)
                future = pool.submit(receive_file,b,dst,lambda name,size: True)
                self.assertTrue(send_file(a,source))
                self.assertEqual(future.result().read_bytes(),source.read_bytes())

    def test_rejection(self):
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as dst:
            source = Path(src) / "test.bin"
            source.write_bytes(b"test")
            with socket_pair() as (a,b), ThreadPoolExecutor(max_workers=1) as pool:
                a.settimeout(5)
                b.settimeout(5)
                future = pool.submit(receive_file,b,dst,lambda name,size: False)
                self.assertFalse(send_file(a,source))
                self.assertIsNone(future.result())
                self.assertEqual(list(Path(dst).iterdir()),[])

    def test_names(self):
        for name in ("../test","CON","a/b","bad."):
            with self.assertRaises(ValueError):
                safe_name(name)
