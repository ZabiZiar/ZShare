import tempfile
import unittest
from pathlib import Path
from desktop.ztp.trust import TrustStore

class TrustTests(unittest.TestCase):
    def test_persistence_and_revocation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "peers.json"
            store = TrustStore(path)
            self.assertIsNone(store.lookup("phone"))
            store.remember_verified("phone", "ab" * 32)
            self.assertEqual(TrustStore(path).lookup("phone"), "ab" * 32)
            with self.assertRaises(ValueError):
                store.remember_verified("phone", "cd" * 32)
            store.revoke("phone")
            self.assertIsNone(store.lookup("phone"))
