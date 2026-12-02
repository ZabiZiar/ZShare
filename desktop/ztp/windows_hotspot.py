"""Lifetime of a Windows Wi-Fi Direct legacy access point."""
import json
from queue import Empty, Queue
import subprocess
from threading import Thread


class WindowsHotspot:
    def __init__(self, helper):
        self.process = subprocess.Popen(
            [str(helper)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
        )
        result = Queue(1)
        Thread(target=lambda: result.put(self.process.stdout.readline()), daemon=True).start()
        try:
            line = result.get(timeout=16)
            if not line:
                raise OSError("Windows closed the Wi-Fi Direct helper.")
            data = json.loads(line)
            if "error" in data:
                raise OSError(f"Windows Wi-Fi Direct: {data['error']}")
            self.credentials = {name: data[name] for name in ("ssid", "passphrase")}
        except Empty as error:
            self.close()
            raise TimeoutError("Windows did not start Wi-Fi Direct in time.") from error
        except Exception:
            self.close()
            raise

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()
