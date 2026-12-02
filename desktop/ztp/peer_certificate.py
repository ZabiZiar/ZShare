"""Import a peer certificate only after independent fingerprint verification."""
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from datetime import datetime, timezone
import hmac
from .pairing import normalize

def verified_pem(der, expected):
    if not isinstance(der, bytes) or not 1 <= len(der) <= 16384:
        raise ValueError("Invalid certificate size")
    cert = x509.load_der_x509_certificate(der)
    if not hmac.compare_digest(cert.fingerprint(hashes.SHA256()).hex(), normalize(expected)):
        raise ValueError("Certificate fingerprint mismatch")
    now = datetime.now(timezone.utc)
    if not cert.not_valid_before_utc <= now <= cert.not_valid_after_utc:
        raise ValueError("Certificate expired or not yet valid")
    return cert.public_bytes(serialization.Encoding.PEM)
