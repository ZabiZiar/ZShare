"""Payload progress metrics; UI adapters can poll snapshot()."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic

@dataclass(frozen=True)
class Snapshot:
    transferred: int
    total: int
    percent: float
    bytes_per_second: float
    eta_seconds: float | None

class Progress:
    def __init__(self, total):
        if type(total) is not int or total < 0:
            raise ValueError("Invalid total")
        self.total = total
        self.done = 0
        self.started = monotonic()
        self.lock = Lock()

    def advance(self, count):
        with self.lock:
            if type(count) is not int or not 0 <= count <= self.total - self.done:
                raise ValueError("Invalid progress increment")
            self.done += count

    def snapshot(self):
        with self.lock:
            elapsed = max(monotonic() - self.started, 1e-9)
            rate = self.done / elapsed
            remaining = self.total - self.done
            return Snapshot(self.done, self.total,
                            100 * self.done / self.total if self.total else 100.0,
                            rate, 0.0 if not remaining else remaining / rate if rate else None)
