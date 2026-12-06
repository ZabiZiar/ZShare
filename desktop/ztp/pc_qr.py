"""Compact Windows pairing code encoded in QR alphanumeric mode."""
import base64
from ipaddress import IPv4Address
import json
import struct

PREFIX = "ZSHARE3:"
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"


def _base45(data):
    symbols = []
    for index in range(0, len(data), 2):
        block = data[index:index + 2]
        value = int.from_bytes(block, "big")
        for _ in range(len(block) + 1):
            value, digit = divmod(value, 45)
            symbols.append(ALPHABET[digit])
    return "".join(symbols)


def encode_pc_qr(bundle, addresses, port, token, wifi=None):
    addresses = tuple(addresses)
    if len(addresses) > 12 or (not addresses and wifi is None):
        raise ValueError("Invalid number of PC addresses")
    token_bytes = bytes.fromhex(token)
    if len(token_bytes) != 24 or not 1 <= port <= 65535:
        raise ValueError("Invalid pairing session")
    certificate = base64.b64decode(json.loads(bundle)["certificate"], validate=True)
    if not 1 <= len(certificate) <= 1024:
        raise ValueError("PC certificate is too large to show in a compact QR")
    header = struct.pack("!BH", len(addresses) | (128 if wifi else 0), port)
    network = b"".join(IPv4Address(host).packed for host in addresses)
    credentials = b""
    if wifi:
        ssid = wifi["ssid"]
        if not ssid.startswith("DIRECT-ZShare-"):
            raise ValueError("Unexpected hotspot name")
        suffix = bytes.fromhex(ssid.removeprefix("DIRECT-ZShare-"))
        secret = bytes.fromhex(wifi["passphrase"])
        if len(suffix) != 3 or len(secret) != 12:
            raise ValueError("Unexpected hotspot credentials")
        credentials = suffix + secret
    # The delimiter protects a trailing Base45 space from scanners that trim text.
    return PREFIX + _base45(header + token_bytes + network + credentials + certificate) + ":"
