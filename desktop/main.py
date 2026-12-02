"""Functional desktop alpha with manual verified pairing."""
import sys
import os
import socket
import sqlite3
import tempfile
import time
from pathlib import Path
from threading import Event
from PySide6.QtCore import Qt, Signal, QThread, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel, QPushButton,
    QFileDialog, QMessageBox, QScrollArea, QDialog, QInputDialog, QListWidget)
from ztp.direct_link import DirectLink, remove_profile
from ztp.qr_camera import scan_camera
from ztp.discovery import find_direct_receiver
from ztp.qr_image import render_bundle, read_bundle
from ztp.progress import Progress
from ztp.history import History
from ztp.identity import create_identity
from ztp.pairing_bundle import export_bundle, import_bundle
from ztp.pairing import fingerprint
from ztp.security import client_context, server_context
from ztp.session import send_to, receive_from
from cryptography import x509
from cryptography.hazmat.primitives import serialization

class Job(QThread):
    progress = Signal(str)
    result = Signal(str)
    paired = Signal(object)
    def __init__(self, action):
        super().__init__()
        self.action = action
    def run(self):
        try:
            self.result.emit(self.action(self.progress.emit))
        except Exception as exc:
            self.result.emit(f"Failed: {exc}")

def main(smoke_directory=None):
    app = QApplication(sys.argv)
    window = QWidget()
    window.setWindowTitle("ZShare V7 — Functional Alpha")
    window.resize(760, 650)
    window.setStyleSheet("QWidget { background:#131f2a;color:#ecf4f8;font-size:15px; } QPushButton { background:#244254;padding:10px;border-radius:6px; } QLineEdit,QPlainTextEdit { background:#1e293b;padding:6px; }")
    outer = QVBoxLayout(window)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    outer.addWidget(scroll)
    content = QWidget()
    scroll.setWidget(content)
    layout = QVBoxLayout(content)
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    logo = QPixmap(str(root / "shared/res/drawable-nodpi/zshare_logo.png"))
    window.setWindowIcon(QIcon(logo))
    brand = QLabel()
    brand.setAccessibleName("ZShare")
    brand.setPixmap(logo.scaledToHeight(60, Qt.TransformationMode.SmoothTransformation))
    layout.addWidget(brand)
    identity = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ZShare" / "identity"
    if smoke_directory is not None:
        identity = smoke_directory / "identity"
    if not identity.exists():
        create_identity(identity)
    cert = identity / "device.pem"
    key = identity / "device.key"
    own = x509.load_pem_x509_certificate(cert.read_bytes())
    own_fp = fingerprint(own.public_bytes(serialization.Encoding.DER))
    local_bundle = export_bundle(cert.read_bytes())
    status = QLabel("Connect to your phone to get started.")
    status.setWordWrap(True)
    layout.addWidget(status)
    direct_profile = None
    paired = None
    job = None
    buttons = []

    def save_connection(connection):
        nonlocal direct_profile, paired
        new_profile, link, address, local_address = connection
        if direct_profile:
            remove_profile(direct_profile)
        direct_profile = new_profile
        paired = link, address, local_address

    def join_direct():
        nonlocal job
        if job is not None and job.isRunning():
            return
        mode = QMessageBox.question(window, "Connect to phone",
            "Scan the phone QR with this PC camera? Choose No to open a QR image.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
        try:
            if mode == QMessageBox.StandardButton.Yes:
                value = scan_camera(window)
            elif mode == QMessageBox.StandardButton.No:
                path, _ = QFileDialog.getOpenFileName(window, "Open connection QR", "",
                                                     "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
                value = read_bundle(path) if path else None
            else:
                return
            if not value:
                return
            link = DirectLink.parse(value)
        except Exception as error:
            status.setText(f"Connection failed: {error}")
            return

        def connect(report):
            report("Joining the phone’s temporary Wi-Fi…")
            profile = link.join()
            try:
                address, local_address = link.pair(local_bundle, fallback=lambda:
                    find_direct_receiver(link.pin, timeout=4, prefix="zshare-pair-"))
            except Exception:
                remove_profile(profile)
                raise
            job.paired.emit((profile, link, address, local_address))
            return "Connected to your phone"

        for button in buttons:
            button.setEnabled(False)
        job = Job(connect)
        job.paired.connect(save_connection)
        job.progress.connect(status.setText)
        job.result.connect(status.setText)
        job.finished.connect(lambda: [button.setEnabled(True) for button in buttons])
        job.start()

    if sys.platform == "win32":
        direct = QPushButton("Connect to phone")
        direct.clicked.connect(join_direct)
        layout.addWidget(direct)
        buttons.append(direct)

    def disconnect():
        nonlocal paired, direct_profile
        paired = None
        if direct_profile:
            remove_profile(direct_profile)
            direct_profile = None

    def disconnect_clicked():
        disconnect()
        status.setText("Disconnected")

    close_link = QPushButton("Disconnect")
    close_link.clicked.connect(disconnect_clicked)
    layout.addWidget(close_link)
    buttons.append(close_link)
    history = History(identity.parent / "transfers.sqlite3")

    def record(name, direction):
        try:
            history.record(name, direction)
        except sqlite3.Error:
            # The transfer has already committed on the receiver.
            pass

    def show_history():
        dialog = QDialog(window)
        dialog.resize(530, 360)
        dialog.setWindowTitle("Recent transfers")
        box = QVBoxLayout(dialog)
        items = QListWidget()
        try:
            for date, direction, name in history.recent():
                items.addItem(f"{date}  •  {direction}  •  {name}")
            if items.count() == 0:
                items.addItem("No completed transfers yet.")
        except sqlite3.Error as error:
            items.addItem(f"Cannot read history: {error}")
        box.addWidget(items)
        dialog.exec()

    history_button = QPushButton("Recent transfers")
    history_button.clicked.connect(show_history)
    layout.addWidget(history_button)
    stop = QPushButton("Stop after current file")
    stop.setEnabled(False)
    layout.addWidget(stop)
    stopping = Event()
    stop.clicked.connect(stopping.set)
    def start(receiving):
        nonlocal job
        if job is not None and job.isRunning():
            return
        if paired is None:
            status.setText("Connect to your phone first.")
            return
        link, address, local_address = paired
        expected = link.pin
        pem = import_bundle(link.bundle, expected)
        p = 8765
        if receiving:
            selected = QFileDialog.getExistingDirectory(window, "Receive into folder")
            if not selected:
                return
            count, approved = QInputDialog.getInt(window, "Receive files",
                "How many files may this verified peer save in the selected folder?", 1, 1, 100)
            if not approved:
                return
        else:
            selected, _ = QFileDialog.getOpenFileNames(window, "Select files")
            if not selected:
                return
            count = len(selected)
            if count > 100:
                status.setText("Select at most 100 files per batch.")
                return

        stopping.clear()

        def action(report):
            completed = 0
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
                report(f"File {completed + 1}/{count}  •  {snap.percent:.1f}%  •  {snap.transferred:,} bytes  •  "
                       f"{snap.bytes_per_second / 1048576:.1f} MiB/s  •  ETA {eta}")

            with tempfile.TemporaryDirectory() as temp:
                trust = Path(temp) / "peer.pem"
                trust.write_bytes(pem)
                if receiving:
                    ctx = server_context(cert, key, trust)
                    with socket.socket() as listener:
                        listener.bind((local_address, p))
                        listener.listen(1)
                        listener.settimeout(0.5)
                        report("Waiting for the phone to send…")
                        for index in range(count):
                            if index:
                                report(f"Waiting for file {index + 1}/{count}…")
                            try:
                                deadline = time.monotonic() + 120
                                while not stopping.is_set():
                                    try:
                                        conn, _ = listener.accept()
                                        break
                                    except TimeoutError:
                                        if time.monotonic() >= deadline:
                                            raise TimeoutError("No incoming file within 120 seconds")
                                else:
                                    return f"Stopped. Saved {completed}/{count}."

                                with conn:
                                    saved = receive_from(conn, ctx, expected, selected, begin, progress)
                            except (OSError, EOFError, ValueError) as error:
                                return f"Saved {completed}/{count}. Stopped: {error}"
                            if saved is None:
                                return f"Saved {completed}/{count}. File rejected."
                            record(saved.name, "Received")
                            completed += 1
                    return f"Saved {completed} file(s) to {selected}"
                ctx = client_context(cert, key, trust)
                # Trust is restricted to the independently verified certificate;
                # session also checks its exact fingerprint before sending data.
                ctx.check_hostname = False
                endpoint = (address, p)
                for path in selected:
                    if stopping.is_set():
                        return f"Stopped. Sent {completed}/{count}."
                    report(f"Preparing {Path(path).name} ({completed + 1}/{count})…")
                    try:
                        ok = send_to(endpoint, ctx, endpoint[0], expected, path, progress, on_prepared=begin)
                    except (OSError, EOFError, ValueError) as error:
                        return f"Sent {completed}/{count}. Stopped: {error}"
                    if not ok:
                        return f"Sent {completed}/{count}. File rejected or incomplete."
                    record(Path(path).name, "Sent")
                    completed += 1
                return f"Sent {completed} file(s)"
        for button in buttons:
            button.setEnabled(False)
        status.setText("Waiting for peer…" if receiving else "Preparing file…")
        job = Job(action)
        job.progress.connect(status.setText)
        job.result.connect(status.setText)
        job.finished.connect(lambda: [b.setEnabled(True) for b in buttons])
        stop.setEnabled(True)
        job.finished.connect(lambda: stop.setEnabled(False))
        job.start()
    for label, receiving in (("Send files", False), ("Receive files", True)):
        button = QPushButton(label)
        button.clicked.connect(lambda checked=False, r=receiving: start(r))
        buttons.append(button)
        layout.addWidget(button)
    layout.addWidget(status)
    app.aboutToQuit.connect(stopping.set)
    window.show()
    if smoke_directory is not None:
        image = smoke_directory / "certificate.png"
        image.write_bytes(render_bundle(export_bundle(cert.read_bytes())))
        if import_bundle(read_bundle(image), own_fp) != cert.read_bytes():
            raise RuntimeError("Packaged pairing check failed")
        QTimer.singleShot(100, app.quit)
    result = app.exec()
    if job is not None:
        job.wait()
    disconnect()
    return result

if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        with tempfile.TemporaryDirectory() as temp:
            sys.exit(main(Path(temp)))
    sys.exit(main())
