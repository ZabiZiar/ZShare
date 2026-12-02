"""Public certificate exchange; fingerprint must be verified independently."""
import base64
import json
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from .peer_certificate import verified_pem

def export_bundle(pem):
    cert = x509.load_pem_x509_certificate(pem)
    der = cert.public_bytes(serialization.Encoding.DER)
    return json.dumps({"version": 1, "certificate": base64.b64encode(der).decode("ascii")}, separators=(",", ":"))

def import_bundle(payload, expected):
    if not isinstance(payload, str) or len(payload) > 24000:
        raise ValueError("Invalid pairing bundle")
    data = json.loads(payload)
    if not isinstance(data, dict) or set(data) != {"version", "certificate"} or type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("Unsupported pairing bundle")
    if not isinstance(data["certificate"], str):
        raise ValueError("Invalid certificate")
    return verified_pem(base64.b64decode(data["certificate"], validate=True), expected)
