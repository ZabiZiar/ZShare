import tempfile
import unittest
from pathlib import Path
from desktop.ztp.history import History


class HistoryTests(unittest.TestCase):
    def test_recent_survives_reopen_and_is_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "history.db"
            history = History(path)
            for index in range(102):
                history.record(f"ازموینه-{index}", "Received")
            entries = History(path).recent()
            self.assertEqual(len(entries), 100)
            self.assertEqual(entries[0][1:], ("Received", "ازموینه-101"))
            self.assertEqual(entries[-1][2], "ازموینه-2")
