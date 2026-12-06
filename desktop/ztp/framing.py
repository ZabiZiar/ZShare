"""ZTP/1 transport primitives. Call only over an authenticated TLS socket."""
import hashlib
import json
import struct

MAX_FRAME = 65536
MAX_FILE = (1 << 63) - 1
BUFFER = 256 * 1024

def read_exact(stream, length):
    if not 0 <= length <= MAX_FRAME:
        raise ValueError("Invalid control length")
    data = bytearray()
    while len(data) < length:
        part = stream.recv(length - len(data))
        if not part:
            raise EOFError("Connection closed")
        data.extend(part)
    return bytes(data)

def send_frame(stream, message):
    if not isinstance(message, dict):
        raise ValueError("Expected object")
    data = json.dumps(message, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")
    if not 0 < len(data) <= MAX_FRAME:
        raise ValueError("Invalid frame size")
    stream.sendall(struct.pack("!I", len(data)) + data)

def receive_frame(stream):
    size = struct.unpack("!I", read_exact(stream, 4))[0]
    if not 0 < size <= MAX_FRAME:
        raise ValueError("Invalid frame size")
    message = json.loads(read_exact(stream, size).decode("utf-8"))
    if not isinstance(message, dict):
        raise ValueError("Expected object")
    return message

def validate_length(length):
    if type(length) is not int or not 0 <= length <= MAX_FILE:
        raise ValueError("Invalid file length")

def send_payload(stream, source, length, progress=None):
    validate_length(length)
    digest = hashlib.sha256()
    remaining = length
    readinto = getattr(source, "readinto", None)
    buffer = memoryview(bytearray(min(BUFFER, length))) if readinto else None
    while remaining:
        limit = min(BUFFER, remaining)
        if readinto:
            count = readinto(buffer[:limit])
            chunk = buffer[:count] if count else b""
        else:
            chunk = source.read(limit)
        if not chunk:
            raise EOFError("Source truncated")
        stream.sendall(chunk)
        digest.update(chunk)
        remaining -= len(chunk)
        if progress is not None:
            progress(len(chunk))
    return digest.hexdigest()

def receive_payload(stream, destination, length, progress=None):
    validate_length(length)
    digest = hashlib.sha256()
    remaining = length
    recv_into = getattr(stream, "recv_into", None)
    buffer = memoryview(bytearray(min(BUFFER, length))) if recv_into else None
    while remaining:
        limit = min(BUFFER, remaining)
        if recv_into:
            count = recv_into(buffer, limit)
            chunk = buffer[:count]
        else:
            chunk = stream.recv(limit)
        if not chunk:
            raise EOFError("Transfer interrupted")
        if destination.write(chunk) != len(chunk):
            raise IOError("Incomplete disk write")
        digest.update(chunk)
        remaining -= len(chunk)
        if progress is not None:
            progress(len(chunk))
    return digest.hexdigest()
