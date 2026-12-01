"""Store only fingerprints explicitly verified out of band."""
import json
import os
import tempfile
from pathlib import Path
from threading import RLock
from .pairing import normalize

class TrustStore:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = RLock()

    def _read(self):
        if not self.path.exists():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid trust store")
        return {key: normalize(value) for key, value in data.items()}

    def lookup(self, peer_id):
        with self.lock:
            return self._read().get(peer_id)

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        finally:
            Path(name).unlink(missing_ok=True)

    def remember_verified(self, peer_id, fingerprint):
        if not isinstance(peer_id, str) or not 1 <= len(peer_id) <= 128:
            raise ValueError("Invalid peer ID")
        value = normalize(fingerprint)
        with self.lock:
            data = self._read()
            if peer_id in data and data[peer_id] != value:
                raise ValueError("Peer identity changed; revoke and verify again")
            data[peer_id] = value
            self._save(data)

    def revoke(self, peer_id):
        with self.lock:
            data = self._read()
            data.pop(peer_id, None)
            self._save(data)
