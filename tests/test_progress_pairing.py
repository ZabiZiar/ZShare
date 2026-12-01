import unittest
from desktop.ztp.progress import Progress
from desktop.ztp.pairing import fingerprint, verify_certificate, qr_payload, parse_qr

class ProgressTests(unittest.TestCase):
    def test_progress(self):
        p = Progress(100)
        p.advance(25)
        self.assertEqual(p.snapshot().percent, 25)
        p.advance(75)
        self.assertEqual(p.snapshot().eta_seconds, 0)
        with self.assertRaises(ValueError):
            p.advance(1)

    def test_empty(self):
        self.assertEqual(Progress(0).snapshot().percent, 100)

class PairingTests(unittest.TestCase):
    def test_fingerprint_roundtrip(self):
        data = b"synthetic certificate bytes"
        self.assertEqual(parse_qr(qr_payload(data)), fingerprint(data))
        self.assertTrue(verify_certificate(data, fingerprint(data)))
        self.assertFalse(verify_certificate(b"different", fingerprint(data)))

    def test_invalid_payload(self):
        with self.assertRaises(ValueError):
            parse_qr("zshare:pair:v1:invalid")

if __name__ == "__main__":
    unittest.main()
