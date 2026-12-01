"""Out-of-band certificate verification primitives, not a pairing UI."""
import hashlib
import hmac
import re
import ssl

def fingerprint(der_certificate):
    if not isinstance(der_certificate, bytes) or not der_certificate:
        raise ValueError("Certificate required")
    return hashlib.sha256(der_certificate).hexdigest()

def normalize(value):
    if not isinstance(value, str):
        raise ValueError("Invalid fingerprint")
    value = value.replace(":", "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Expected SHA-256 fingerprint")
    return value

def verify_certificate(der_certificate, expected):
    return hmac.compare_digest(fingerprint(der_certificate), normalize(expected))

def verify_connected_peer(tls_socket, expected):
    certificate = tls_socket.getpeercert(binary_form=True)
    if not certificate or not verify_certificate(certificate, expected):
        tls_socket.close()
        raise ssl.SSLError("Peer fingerprint mismatch")
    return True

def qr_payload(der_certificate):
    return "zshare:pair:v1:" + fingerprint(der_certificate)

def parse_qr(payload):
    prefix = "zshare:pair:v1:"
    if not isinstance(payload, str) or not payload.startswith(prefix):
        raise ValueError("Invalid pairing payload")
    return normalize(payload[len(prefix):])
