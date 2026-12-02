"""Manual provisioning alpha CLI. Run python -m desktop.ztp.cli."""
import argparse
import socket
from pathlib import Path
from .identity import create_identity
from .pairing_bundle import export_bundle, import_bundle
from .pairing import normalize
from .security import client_context, server_context
from .session import send_to, receive_from

def main():
    parser = argparse.ArgumentParser(description="ZShare authenticated transfer alpha")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("identity", type=Path)
    export = sub.add_parser("export")
    export.add_argument("identity", type=Path)
    export.add_argument("bundle", type=Path)
    pair = sub.add_parser("import")
    pair.add_argument("bundle", type=Path)
    pair.add_argument("fingerprint", help="Independently verified SHA-256 fingerprint")
    pair.add_argument("certificate", type=Path)
    for command in ("send", "receive"):
        p = sub.add_parser(command)
        p.add_argument("identity", type=Path)
        p.add_argument("certificate", type=Path)
        p.add_argument("fingerprint")
        p.add_argument("host")
        p.add_argument("port", type=int)
        p.add_argument("path", type=Path)
        if command == "send":
            p.add_argument("hostname", help="Verified certificate hostname")
    a = parser.parse_args()
    if a.command == "init":
        print(*create_identity(a.identity), sep="\n")
    elif a.command == "export":
        with a.bundle.open("x", encoding="utf-8") as out:
            out.write(export_bundle((a.identity / "device.pem").read_bytes()))
    elif a.command == "import":
        with a.bundle.open("rb") as stream:
            payload = stream.read(24001).decode("utf-8")
        pem = import_bundle(payload, a.fingerprint)
        with a.certificate.open("xb") as out:
            out.write(pem)
    else:
        fingerprint = normalize(a.fingerprint)
        args = (a.identity / "device.pem", a.identity / "device.key", a.certificate)
        if a.command == "send":
            if not send_to((a.host, a.port), client_context(*args), a.hostname, fingerprint, a.path):
                raise SystemExit("Transfer rejected or incomplete")
        else:
            context = server_context(*args)
            with socket.socket() as listener:
                listener.bind((a.host, a.port))
                listener.listen(1)
                listener.settimeout(120)
                conn, _ = listener.accept()
                with conn:
                    result = receive_from(conn, context, fingerprint, a.path,
                        lambda name, size: input(f"Accept {name!r} ({size} bytes)? [y/N] ").lower() == "y")
                if result is None:
                    raise SystemExit("Transfer rejected")
                print(result)

if __name__ == "__main__":
    main()
