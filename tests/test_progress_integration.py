from contextlib import contextmanager

@contextmanager
def socket_pair():
    a, b = socket.socketpair()
    with a, b:
        yield a, b

import io
import socket
import unittest
from desktop.ztp.framing import send_payload, receive_payload
from desktop.ztp.progress import Progress

class IntegrationTests(unittest.TestCase):
    def test_callbacks(self):
        payload = b"zshare" * 100
        sent, received = Progress(len(payload)), Progress(len(payload))
        with socket_pair() as (a,b):
            a.settimeout(2)
            b.settimeout(2)
            expected = send_payload(a, io.BytesIO(payload), len(payload), sent.advance)
            output = io.BytesIO()
            actual = receive_payload(b, output, len(payload), received.advance)
        self.assertEqual(expected, actual)
        self.assertEqual(output.getvalue(), payload)
        self.assertEqual(sent.snapshot().percent, 100)
        self.assertEqual(received.snapshot().percent, 100)
