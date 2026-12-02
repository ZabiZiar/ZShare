"""Authenticated single-transfer sessions for provisioned peers."""
import socket
from .security import authenticate
from .pairing import verify_connected_peer
from .transfer import prepare_file, send_prepared, receive_file

def send_to(endpoint, context, hostname, fingerprint, path, progress=None, *, on_prepared=None):
    with prepare_file(path) as prepared:
        if on_prepared is not None:
            on_prepared(prepared[1], prepared[2])
        with socket.create_connection(endpoint, timeout=10) as raw:
            with authenticate(context, raw, peer_hostname=hostname) as tls:
                verify_connected_peer(tls, fingerprint)
                return send_prepared(tls, prepared, progress)

def receive_from(raw, context, fingerprint, directory, approve, progress=None):
    with authenticate(context, raw, server_side=True) as tls:
        verify_connected_peer(tls, fingerprint)
        return receive_file(tls, directory, approve, progress)
