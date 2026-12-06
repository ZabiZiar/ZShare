"""Loopback peer for PythonInteropTest. Run as a module from the repository root."""
import hashlib
import socket
import ssl
import subprocess
import sys
from pathlib import Path

from desktop.ztp.security import client_context, server_context
from desktop.ztp.session import receive_from, send_to


def main(directory):
    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=directory, check=True,
                       stdout=subprocess.DEVNULL, timeout=15)

    for name in ("python", "jvm"):
        openssl("req", "-new", "-x509", "-newkey", "ec", "-pkeyopt",
                "ec_paramgen_curve:P-256", "-nodes", "-days", "1",
                "-subj", f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}",
                "-keyout", name + ".key", "-out", name + ".pem")
    openssl("pkcs12", "-export", "-in", "jvm.pem", "-inkey", "jvm.key",
            "-out", "jvm.p12", "-passout", "pass:ephemeral")
    cert = directory / "jvm.pem"
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
    credentials = directory / "python.pem", directory / "python.key", cert
    with socket.socket() as listener:
        listener.settimeout(20)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        print(listener.getsockname()[1], flush=True)
        java_port = int(input())
        conn, _ = listener.accept()
        with conn:
            received = receive_from(conn, server_context(*credentials), fingerprint,
                                    directory, lambda name, size: True)
    if received is None or not send_to(("127.0.0.1", java_port), client_context(*credentials),
                                       "jvm", fingerprint, received):
        raise RuntimeError("Round trip did not complete")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
