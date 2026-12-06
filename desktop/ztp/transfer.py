"""Single-file ZTP transfer over an already authenticated TLS connection."""
from contextlib import contextmanager
import hashlib
import hmac
import os
import re
import tempfile
import uuid
from pathlib import Path
from .framing import send_frame, receive_frame, send_payload, receive_payload, validate_length, BUFFER

def safe_name(name):
    if not isinstance(name, str) or not name or len(name.encode("utf-8")) > 240:
        raise ValueError("Invalid filename")
    if name in (".", "..") or name.endswith((" ", ".")) or any(ord(c)<32 or c in '/\\:*?"<>|' for c in name):
        raise ValueError("Unsafe filename")
    if re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", name.split(".")[0]):
        raise ValueError("Reserved filename")
    return name

@contextmanager
def prepare_file(path):
    path = Path(path)
    name = safe_name(path.name)
    with path.open("rb") as source:
        length = os.fstat(source.fileno()).st_size
        validate_length(length)
        digest = hashlib.sha256()
        remaining = length
        while remaining:
            chunk = source.read(min(BUFFER, remaining))
            if not chunk:
                raise EOFError("Source truncated during preparation")
            digest.update(chunk)
            remaining -= len(chunk)
        if source.read(1):
            raise ValueError("Source grew during preparation")
        source.seek(0)
        yield source, name, length, digest.hexdigest()


def send_file(stream, path, progress=None):
    with prepare_file(path) as prepared:
        return send_prepared(stream, prepared, progress)


def send_prepared(stream, prepared, progress=None, *, more=0):
    if type(more) is not int or not 0 <= more < 100:
        raise ValueError("Invalid batch count")
    source, name, length, expected = prepared
    transfer_id = str(uuid.uuid4())
    send_frame(stream, {"type":"offer", "id":transfer_id, "name":name,
                        "length":str(length), "sha256":expected, "more":more})
    response = receive_frame(stream)
    if response.get("type") != "accept" or response.get("id") != transfer_id:
        return False
    actual = send_payload(stream, source, length, progress)
    response = receive_frame(stream)
    return (hmac.compare_digest(actual, expected) and
            response.get("type") == "complete" and response.get("id") == transfer_id)

def receive_file(stream, directory, approve, progress=None, *, on_offer=None):
    offer = receive_frame(stream)
    if offer.get("type") != "offer":
        raise ValueError("Expected offer")
    transfer_id = str(uuid.UUID(offer["id"]))
    name = safe_name(offer["name"])
    raw = offer["length"]
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,19}", raw):
        raise ValueError("Invalid length")
    length = int(raw)
    validate_length(length)
    expected = offer["sha256"]
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Invalid digest")
    more = offer.get("more", 0)
    if type(more) is not int or not 0 <= more < 100:
        raise ValueError("Invalid batch count")
    if on_offer is not None:
        on_offer(more)
    directory = Path(directory).resolve(strict=True)
    target = directory / name
    if target.exists() or not approve(name, length):
        send_frame(stream, {"type":"reject","id":transfer_id})
        return None
    import shutil
    if shutil.disk_usage(directory).free < length:
        send_frame(stream, {"type":"reject","id":transfer_id})
        return None
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".zshare-", delete=False) as output:
            temporary = Path(output.name)
            send_frame(stream, {"type":"accept","id":transfer_id})
            actual = receive_payload(stream, output, length, progress)
            if not hmac.compare_digest(actual, expected):
                send_frame(stream, {"type":"error","id":transfer_id})
                raise ValueError("Integrity mismatch")
            output.flush()
            os.fsync(output.fileno())
        # Windows rename is atomic and refuses to replace an existing destination.
        if os.name == "nt":
            os.rename(temporary, target)
        else:
            os.link(temporary, target)
        send_frame(stream, {"type":"complete","id":transfer_id})
        return target
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
