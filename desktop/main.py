"""Functional desktop alpha with manual verified pairing."""
import sys
import os
import socket
import tempfile
import time
from pathlib import Path
from PySide6.QtCore import QObject, Signal, QThread
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel, QPushButton,
    QFileDialog, QLineEdit, QPlainTextEdit, QMessageBox)
from ztp.progress import Progress
from ztp.identity import create_identity
from ztp.pairing_bundle import export_bundle, import_bundle
from ztp.pairing import fingerprint, normalize
from ztp.security import client_context, server_context
from ztp.session import send_to, receive_from
from cryptography import x509
from cryptography.hazmat.primitives import serialization

class Job(QThread):
    progress = Signal(str)
    result = Signal(str)
    def __init__(self, action):
        super().__init__()
        self.action = action
    def run(self):
        try:
            self.result.emit(self.action(self.progress.emit))
        except Exception as exc:
            self.result.emit(f"Failed: {exc}")

def main():
    app = QApplication(sys.argv)
    window = QWidget()
    window.setWindowTitle("ZShare V7 — Functional Alpha")
    window.resize(760, 650)
    window.setStyleSheet("QWidget { background:#0f172a;color:#f8fafc;font-size:15px; } QPushButton { background:#2563eb;padding:10px;border-radius:6px; } QLineEdit,QPlainTextEdit { background:#1e293b;padding:6px; }")
    layout = QVBoxLayout(window)
    layout.addWidget(QLabel("ZShare • Secure offline transfer"))
    identity = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ZShare" / "identity"
    if not identity.exists():
        create_identity(identity)
    cert = identity / "device.pem"
    key = identity / "device.key"
    own = x509.load_pem_x509_certificate(cert.read_bytes())
    own_fp = fingerprint(own.public_bytes(serialization.Encoding.DER))
    own_text = QPlainTextEdit(own_fp + "\n" + export_bundle(cert.read_bytes()))
    own_text.setReadOnly(True)
    own_text.setMaximumHeight(110)
    layout.addWidget(QLabel("My public identity — share with your peer"))
    layout.addWidget(own_text)
    host = QLineEdit()
    host.setPlaceholderText("Peer IP address (send)")
    port = QLineEdit("8765")
    peer = QPlainTextEdit()
    peer.setPlaceholderText("Peer public certificate bundle")
    peer.setMaximumHeight(110)
    pin = QLineEdit()
    pin.setPlaceholderText("Independently verified peer fingerprint")
    for widget in (host, port, peer, pin):
        layout.addWidget(widget)
    status = QLabel("Ready")
    status.setWordWrap(True)
    buttons = []
    job = None
    def start(receiving):
        nonlocal job
        if job is not None and job.isRunning():
            return
        try:
            expected = normalize(pin.text().strip().removeprefix("zshare:pair:v1:"))
            pem = import_bundle(peer.toPlainText(), expected)
            p = int(port.text())
            if not 1 <= p <= 65535:
                raise ValueError("Invalid port")
            address = host.text().strip()
            if not receiving and not address:
                raise ValueError("Peer IP required")
        except Exception as exc:
            status.setText(str(exc))
            return
        if receiving:
            selected = QFileDialog.getExistingDirectory(window, "Receive into folder")
            if not selected:
                return
            if QMessageBox.question(window, "Receive one file", "Allow one file from this verified peer into the selected folder?") != QMessageBox.StandardButton.Yes:
                return
        else:
            selected, _ = QFileDialog.getOpenFileName(window, "Select file")
            if not selected:
                return
        def action(report):
            meter = None
            last_update = 0.0

            def begin(name, size):
                nonlocal meter
                meter = Progress(size)
                return True

            def progress(count):
                nonlocal last_update
                meter.advance(count)
                now = time.monotonic()
                if now - last_update < 0.2 and meter.done != meter.total:
                    return
                last_update = now
                snap = meter.snapshot()
                eta = f"{snap.eta_seconds:.0f}s" if snap.eta_seconds is not None else "…"
                report(f"{snap.percent:.1f}%  •  {snap.transferred:,} bytes  •  "
                       f"{snap.bytes_per_second / 1048576:.1f} MiB/s  •  ETA {eta}")

            with tempfile.TemporaryDirectory() as temp:
                trust = Path(temp) / "peer.pem"
                trust.write_bytes(pem)
                if receiving:
                    ctx = server_context(cert, key, trust)
                    with socket.socket() as listener:
                        listener.bind(("0.0.0.0", p))
                        listener.listen(1)
                        listener.settimeout(120)
                        conn, _ = listener.accept()
                        with conn:
                            result = receive_from(conn, ctx, expected, selected, begin, progress)
                    return f"Saved: {result}" if result else "Rejected"
                ctx = client_context(cert, key, trust)
                # Trust is restricted to the independently verified certificate;
                # session also checks its exact fingerprint before sending data.
                ctx.check_hostname = False
                ok = send_to((address,p), ctx, address, expected, selected, progress, on_prepared=begin)
                return "Transfer complete" if ok else "Rejected or incomplete"
        for button in buttons:
            button.setEnabled(False)
        status.setText("Waiting for peer…" if receiving else "Preparing file…")
        job = Job(action)
        job.progress.connect(status.setText)
        job.result.connect(status.setText)
        job.finished.connect(lambda: [b.setEnabled(True) for b in buttons])
        job.start()
    for label, receiving in (("Send file", False), ("Receive one file", True)):
        button = QPushButton(label)
        button.clicked.connect(lambda checked=False, r=receiving: start(r))
        buttons.append(button)
        layout.addWidget(button)
    layout.addWidget(status)
    window.show()
    result = app.exec()
    if job is not None:
        job.wait()
    return result

if __name__ == "__main__":
    sys.exit(main())
