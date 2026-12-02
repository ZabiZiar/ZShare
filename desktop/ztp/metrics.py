"""Cumulative byte counters for transfer UI."""
from dataclasses import dataclass
import time

@dataclass(frozen=True)
class Snapshot:
    transferred: int
    bytes_per_second: float
    eta_seconds: float | None

class TransferMetrics:
    def __init__(self, total, clock=time.monotonic):
        if total < 0:
            raise ValueError("Invalid total")
        self.total = total
        self.clock = clock
        self.start = clock()
        self.previous = 0

    def update(self, transferred):
        if not self.previous <= transferred <= self.total:
            raise ValueError("Invalid progress")
        self.previous = transferred
        elapsed = max(0, self.clock() - self.start)
        speed = transferred / elapsed if elapsed else 0.0
        eta = 0.0 if transferred == self.total else ((self.total - transferred) / speed if speed else None)
        return Snapshot(transferred, speed, eta)
