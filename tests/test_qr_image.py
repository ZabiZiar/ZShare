import tempfile
import unittest
from pathlib import Path

from desktop.ztp.identity import create_identity
from desktop.ztp.pairing_bundle import export_bundle, import_bundle
from desktop.ztp.qr_image import read_bundle, render_bundle


class QrTests(unittest.TestCase):
    def test_import_public_certificate_from_image(self):
        with tempfile.TemporaryDirectory() as folder:
            identity = Path(folder) / "identity"
            _, fingerprint = create_identity(identity)
            pem = (identity / "device.pem").read_bytes()
            image = Path(folder) / "public.png"
            image.write_bytes(render_bundle(export_bundle(pem)))
            self.assertEqual(import_bundle(read_bundle(image), fingerprint), pem)
