"""One-use QR pairing hosted by the desktop on the existing local network."""
import ipaddress
import json
import secrets
import socket
import ssl
import time

from .direct_link import bundle_pin
from .framing import receive_frame, send_frame

PREFIX = "zshare:pc:v1:"
DIRECT_PREFIX = "zshare:pc:v2:"
LOCAL_NETWORKS = tuple(map(ipaddress.IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


class LanPairing:
    def __init__(self, cert, key, bundle, *, credentials=None):
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_3
        self.context.load_cert_chain(cert, key)
        try:
            interfaces = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        except OSError:
            if credentials is None:
                raise
            interfaces = []
        hosts = sorted({entry[4][0] for entry in interfaces
                        if any(ipaddress.IPv4Address(entry[4][0]) in network for network in LOCAL_NETWORKS)})
        if not hosts and credentials is None:
            raise OSError("Connect this PC to the same local network as the phone first.")
        self.token = secrets.token_hex(24)
        self.listener = socket.socket()
        try:
            self.listener.bind(("0.0.0.0", 0))
            self.listener.listen(4)
            self.listener.settimeout(0.4)
            payload = {"bundle": bundle, "hosts": hosts[:12], "port": self.listener.getsockname()[1],
                       "token": self.token}
            if credentials is not None:
                payload["wifi"] = credentials
            self.payload = (DIRECT_PREFIX if credentials is not None else PREFIX) + json.dumps(
                payload, separators=(",", ":"))
        except Exception:
            self.listener.close()
            raise

    def await_peer(self, stopped):
        deadline = time.monotonic() + 120
        while not stopped.is_set() and time.monotonic() < deadline:
            try:
                raw, remote = self.listener.accept()
            except TimeoutError:
                continue
            try:
                with raw:
                    local = raw.getsockname()[0]
                    raw.settimeout(3)
                    with self.context.wrap_socket(raw, server_side=True) as tls:
                        request = receive_frame(tls)
                        token = request.get("token")
                        if (request.get("type") != "direct-pair" or not isinstance(token, str)
                                or not secrets.compare_digest(token.encode("utf-8"), self.token.encode("ascii"))):
                            continue
                        bundle = request["bundle"]
                        pin = bundle_pin(bundle)
                        if stopped.is_set():
                            return None
                        send_frame(tls, {"type": "paired"})
                        return bundle, pin, remote[0], local
            except (OSError, EOFError, KeyError, TypeError, ValueError):
                continue
        return None

    def close(self):
        self.listener.close()
