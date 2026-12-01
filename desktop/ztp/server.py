"""Bounded, explicitly configured TLS transfer listener."""
import socket
from concurrent.futures import ThreadPoolExecutor
from threading import Event, BoundedSemaphore
from .session import receive_from

def serve(endpoint, context, fingerprint, directory, approve, stop: Event,
          on_error, workers=2):
    if not 1 <= workers <= 8:
        raise ValueError("Invalid worker count")
    slots = BoundedSemaphore(workers)
    def handle(conn):
        try:
            with conn:
                receive_from(conn, context, fingerprint, directory, approve)
        except Exception as exc:
            on_error(exc)
        finally:
            slots.release()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(endpoint)
        listener.listen(workers)
        listener.settimeout(0.5)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while not stop.is_set():
                try:
                    conn, _ = listener.accept()
                except socket.timeout:
                    continue
                if not slots.acquire(blocking=False):
                    conn.close()
                    continue
                pool.submit(handle, conn)
