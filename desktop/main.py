"""Functional desktop alpha with manual verified pairing."""
import sys
import os
import socket
import sqlite3
import tempfile
import time
from pathlib import Path
from threading import Event
from PySide6.QtCore import Qt, Signal, QThread, QTimer, Slot
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel, QPushButton,
    QFileDialog, QLineEdit, QPlainTextEdit, QMessageBox, QScrollArea, QDialog, QInputDialog, QListWidget, QListWidgetItem)
from ztp.direct_link import DirectLink, remove_profile
from ztp.qr_camera import scan_camera
from ztp.discovery import Discovery, advertise_receiver, find_direct_receiver
from ztp.qr_image import render_bundle, read_bundle
from ztp.progress import Progress
from ztp.history import History
from ztp.identity import create_identity
from ztp.pairing_bundle import export_bundle, import_bundle
from ztp.pairing import fingerprint, normalize
from ztp.security import client_context, server_context
from ztp.session import send_to, receive_from
from cryptography import x509
from cryptography.hazmat.primitives import serialization

class ReceiverPicker(QDialog):
    changed = Signal(str, list, int)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Nearby receivers")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Start Receive on the other device, then choose its address."))
        self.devices = QListWidget()
        layout.addWidget(self.devices)
        choose = QPushButton("Use selected address")
        choose.clicked.connect(self.pick)
        self.devices.itemDoubleClicked.connect(self.pick)
        layout.addWidget(choose)
        self.endpoint = None
        self.changed.connect(self.update_device)

    @Slot(str, list, int)
    def update_device(self, service, addresses, port):
        for row in reversed(range(self.devices.count())):
            if self.devices.item(row).data(Qt.ItemDataRole.UserRole)[0] == service:
                self.devices.takeItem(row)
        for address in addresses:
            item = QListWidgetItem(f"{service.split('.')[0]}  •  {address}  •  port {port}")
            item.setData(Qt.ItemDataRole.UserRole, (service, address, port))
            self.devices.addItem(item)

    def pick(self, *_):
        item = self.devices.currentItem()
        if item:
            _, address, port = item.data(Qt.ItemDataRole.UserRole)
            self.endpoint = address, port
            self.accept()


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
    def find_receiver():
        picker = ReceiverPicker(window)
        try:
            discovery = Discovery(picker.changed.emit)
            try:
                picker.exec()
            finally:
                discovery.close()
            if picker.endpoint:
                address, selected_port = picker.endpoint
                host.setText(address)
                port.setText(str(selected_port))
        except Exception as error:
            status.setText(f"Discovery unavailable: {error}. Enter the address manually.")
        finally:
            picker.deleteLater()

    direct_profile = None
    direct_pin = None

    def join_direct():
        nonlocal direct_profile, direct_pin
        mode = QMessageBox.question(window, "Direct Link",
            "Scan the phone's Direct Link QR with this PC camera? Choose No to open a QR image.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
        try:
            if mode == QMessageBox.StandardButton.Yes:
                value = scan_camera(window)
            elif mode == QMessageBox.StandardButton.No:
                path, _ = QFileDialog.getOpenFileName(window, "Open Direct Link QR", "",
                                                     "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
                value = read_bundle(path) if path else None
            else:
                return
            if not value:
                return
            link = DirectLink.parse(value)
            if QMessageBox.question(window, "Join phone",
                    "Switch this PC to the phone’s temporary ZShare Wi-Fi?") != QMessageBox.StandardButton.Yes:
                return
            new_profile = link.join()
            if direct_profile:
                remove_profile(direct_profile)
            direct_profile = new_profile
            direct_pin = link.pin
            peer.setPlainText(link.bundle)
            pin.setText(link.pin)
            host.clear()
            status.setText("Connecting to phone Wi-Fi. Exchange the PC pairing QR, then start Receive.")
        except Exception as error:
            status.setText(f"Direct Link failed: {error}")

    if sys.platform == "win32":
        direct = QPushButton("Direct Link • connect to phone")
        direct.clicked.connect(join_direct)
        layout.insertWidget(1, direct)
        app.aboutToQuit.connect(lambda: direct_profile and remove_profile(direct_profile))

    def show_code():
        dialog = QDialog(window)
        dialog.setWindowTitle("My public certificate")
        box = QVBoxLayout(dialog)
        picture = QLabel()
        pixmap = QPixmap()
        pixmap.loadFromData(render_bundle(export_bundle(cert.read_bytes())), "PNG")
        picture.setPixmap(pixmap)
        box.addWidget(picture)
        box.addWidget(QLabel("Verify this fingerprint on the receiving device:"))
        box.addWidget(QLabel(own_fp))
        dialog.exec()

    def import_code():
        filename, _ = QFileDialog.getOpenFileName(window, "Open peer QR image", "",
                                                  "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if filename:
            try:
                peer.setPlainText(read_bundle(filename))
                pin.clear()
                status.setText("Certificate loaded. Enter the independently verified fingerprint.")
            except Exception as error:
                status.setText(str(error))

    for title, handler in (("Show my pairing QR", show_code), ("Read peer QR image", import_code)):
        button = QPushButton(title)
        button.clicked.connect(handler)
        layout.addWidget(button)
    discover = QPushButton("Find nearby receiver")
    discover.clicked.connect(find_receiver)
    layout.addWidget(discover)
    buttons = [discover]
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
            automatic = direct_profile is not None and expected == direct_pin and not address
            if not receiving and not address and not automatic:
                raise ValueError("Peer IP required")
        except Exception as exc:
            status.setText(str(exc))
            return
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
                        listener.bind(("0.0.0.0", p))
                        listener.listen(1)
                        listener.settimeout(0.5)
                        with advertise_receiver(p, report):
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
                if automatic:
                    report("Finding your phone…")
                    endpoint = find_direct_receiver(expected)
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
    return result

if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        with tempfile.TemporaryDirectory() as temp:
            sys.exit(main(Path(temp)))
    sys.exit(main())
