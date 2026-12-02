"""Local discovery only. Discovered endpoints are not authenticated."""
from zeroconf import ServiceInfo, ServiceBrowser, ServiceListener, Zeroconf
from contextlib import contextmanager
import socket
import uuid

SERVICE = "_zshare._tcp.local."

class Listener(ServiceListener):
    def __init__(self, callback):
        self.callback = callback

    def add_service(self, zc, service_type, name):
        self.update_service(zc, service_type, name)

    def update_service(self, zc, service_type, name):
        info = zc.get_service_info(service_type, name, timeout=2000)
        if info and info.properties.get(b"version") == b"1":
            self.callback(name, info.parsed_addresses(), info.port)

    def remove_service(self, zc, service_type, name):
        self.callback(name, [], 0)

class Discovery:
    def __init__(self, callback):
        self.zc = Zeroconf()
        self.browser = ServiceBrowser(self.zc, SERVICE, Listener(callback))
        self.info = None

    def advertise(self, ipv4, port, device_id):
        if self.info is not None:
            raise RuntimeError("Already advertised")
        identity = str(uuid.UUID(device_id))
        info = ServiceInfo(SERVICE, identity + "." + SERVICE,
                           addresses=[socket.inet_aton(ip) for ip in ([ipv4] if isinstance(ipv4, str) else ipv4)], port=port,
                           properties={"version": "1", "device": socket.gethostname()[:60]},
                           server=identity + ".local.")
        self.zc.register_service(info)
        self.info = info

    def close(self):
        try:
            self.browser.cancel()
            if self.info:
                self.zc.unregister_service(self.info)
        finally:
            self.zc.close()

@contextmanager
def advertise_receiver(port, report):
    """Keep manual receiving available when multicast or name resolution fails."""
    discovery = None
    try:
        try:
            addresses = sorted({entry[4][0] for entry in socket.getaddrinfo(
                socket.gethostname(), None, socket.AF_INET)
                if not entry[4][0].startswith("127.")})
            if not addresses:
                raise OSError("No LAN IPv4 address")
            discovery = Discovery(lambda *_: None)
            discovery.advertise(addresses, port, uuid.uuid4())
            report("Waiting on " + ", ".join(addresses) + f" (port {port})")
        except Exception as error:
            report(f"Waiting on port {port}. Enter the IP manually ({error}).")
        yield
    finally:
        if discovery is not None:
            discovery.close()
