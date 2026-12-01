"""TLS contexts for explicitly provisioned trusted peer certificates.
Pairing and certificate provisioning are separate, not implemented here.
"""
import ssl

def server_context(certfile, keyfile, trusted_peers):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(certfile, keyfile)
    context.load_verify_locations(cafile=trusted_peers)
    context.verify_mode = ssl.CERT_REQUIRED
    context.set_alpn_protocols(["ztp/1"])
    return context

def client_context(certfile, keyfile, trusted_peers):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(certfile, keyfile)
    context.load_verify_locations(cafile=trusted_peers)
    context.set_alpn_protocols(["ztp/1"])
    return context

def authenticate(context, sock, *, server_side=False, peer_hostname=None):
    if not server_side and not peer_hostname:
        raise ValueError("Verified peer hostname required")
    sock.settimeout(30)
    secure = context.wrap_socket(sock, server_side=server_side,
                                 server_hostname=None if server_side else peer_hostname)
    if secure.selected_alpn_protocol() != "ztp/1":
        secure.close()
        raise ssl.SSLError("ZTP protocol negotiation failed")
    return secure
