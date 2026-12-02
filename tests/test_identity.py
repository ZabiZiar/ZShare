import tempfile
import unittest
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from desktop.ztp.identity import create_identity
from desktop.ztp.peer_certificate import verified_pem

class IdentityTests(unittest.TestCase):
    def test_certificate_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "identity"
            _, fingerprint = create_identity(path)
            pem = (path / "device.pem").read_bytes()
            der = x509.load_pem_x509_certificate(pem).public_bytes(serialization.Encoding.DER)
            self.assertEqual(verified_pem(der, fingerprint), pem)
            with self.assertRaises(ValueError):
                verified_pem(der, "00" * 32)
            with self.assertRaises(FileExistsError):
                create_identity(path)
