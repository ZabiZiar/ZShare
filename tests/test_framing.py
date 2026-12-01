from contextlib import contextmanager

@contextmanager
def socket_pair():
    a, b = socket.socketpair()
    with a, b:
        yield a, b

import hashlib
import io
import socket
import threading
import unittest
from desktop.ztp.framing import send_frame, receive_frame, send_payload, receive_payload

class FramingTests(unittest.TestCase):
    def test_control(self):
        with socket_pair() as (a, b):
            message = {"type": "offer", "name": "ازموینه.zip"}
            send_frame(a, message)
            self.assertEqual(receive_frame(b), message)

    def test_binary(self):
        payload = bytes(range(256)) * 4096
        output = io.BytesIO()
        with socket_pair() as (a, b):
            worker = threading.Thread(target=send_payload,
                                      args=(a, io.BytesIO(payload), len(payload)))
            worker.start()
            digest = receive_payload(b, output, len(payload))
            worker.join()
        self.assertEqual(output.getvalue(), payload)
        self.assertEqual(digest, hashlib.sha256(payload).hexdigest())

    def test_invalid_frame(self):
        with socket_pair() as (a, b):
            a.sendall(b"\xff\xff\xff\xff")
            with self.assertRaises(ValueError):
                receive_frame(b)

    def test_interrupted(self):
        with socket_pair() as (a, b):
            a.sendall(b"x")
            a.shutdown(socket.SHUT_WR)
            with self.assertRaises(EOFError):
                receive_payload(b, io.BytesIO(), 2)

if __name__ == "__main__":
    unittest.main()
