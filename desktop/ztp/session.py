"""Authenticated single-transfer sessions for provisioned peers."""
import socket
from .security import authenticate
from .pairing import verify_connected_peer
from .transfer import send_file, receive_file

def send_to(endpoint, context, hostname, fingerprint, path, progress=None):
    with socket.create_connection(endpoint, timeout=10) as raw:
        with authenticate(context, raw, peer_hostname=hostname) as tls:
            verify_connected_peer(tls, fingerprint)
            return send_file(tls, path, progress)

def receive_from(raw, context, fingerprint, directory, approve, progress=None):
    with authenticate(context, raw, server_side=True) as tls:
        verify_connected_peer(tls, fingerprint)
        return receive_file(tls, directory, approve, progress)
