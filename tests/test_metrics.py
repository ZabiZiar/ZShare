import unittest
from desktop.ztp.metrics import TransferMetrics

class MetricsTests(unittest.TestCase):
    def test_rate(self):
        now = [0.0]
        metrics = TransferMetrics(1000, lambda: now[0])
        self.assertIsNone(metrics.update(0).eta_seconds)
        now[0] = 2.0
        result = metrics.update(500)
        self.assertEqual(result.bytes_per_second, 250)
        self.assertEqual(result.eta_seconds, 2)
        with self.assertRaises(ValueError):
            metrics.update(499)
        self.assertEqual(metrics.update(1000).eta_seconds, 0)
