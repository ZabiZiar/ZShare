import tempfile
import unittest
from pathlib import Path
from desktop.ztp.identity import create_identity
from desktop.ztp.pairing_bundle import export_bundle, import_bundle

class BundleTests(unittest.TestCase):
    def test_exchange(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "device"
            _, fingerprint = create_identity(path)
            pem = (path / "device.pem").read_bytes()
            bundle = export_bundle(pem)
            self.assertEqual(import_bundle(bundle, fingerprint), pem)
            with self.assertRaises(ValueError):
                import_bundle(bundle, "00" * 32)
            with self.assertRaises(ValueError):
                import_bundle("x" * 24001, fingerprint)
