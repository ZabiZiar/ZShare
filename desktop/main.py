"""ZShare Direct Link desktop dashboard."""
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
    QFileDialog, QScrollArea, QDialog, QListWidget, QFrame, QHBoxLayout, QStyle)
from ztp.direct_link import DirectLink, remove_profile
from ztp.qr_camera import scan_camera
from ztp.lan_pairing import LanPairing
from ztp.windows_hotspot import WindowsHotspot
from ztp.discovery import find_direct_receiver
from ztp.qr_image import render_bundle, read_bundle, render_pc_qr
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
    qr_ready = Signal(str)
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
    window.setWindowTitle("ZShare Studio")
    window.resize(720, 615)
    window.setMinimumWidth(390)
    window.setStyleSheet("""
        QWidget {background:#0b0e18;color:#f4f4ff;font-family:'Segoe UI';font-size:14px}
        QScrollArea {border:0}
        QFrame#hero {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 #262b4e,stop:.58 #192846,stop:1 #183b43);border:1px solid #3a4168;border-radius:22px}
        QFrame#hero QLabel {background:transparent}
        QLabel#brand {font-size:24px;font-weight:800}
        QLabel#headline {font-size:32px;font-weight:800}
        QLabel#subtle {color:#b4bfd7}
        QLabel#badge {background:#151a2c;border:1px solid #2a3147;border-radius:13px;padding:6px 11px;color:#c2cceb}
        QLabel#status {background:#111626;border:1px solid #222940;border-radius:12px;padding:11px 13px;color:#c7cfe5}
        QLabel#section {font-weight:750}
        QPushButton {border:1px solid #2a3147;padding:10px 14px;border-radius:12px;background:#151a2c;color:#f4f4ff}
        QPushButton:hover {background:#232b46;border-color:#586586}
        QPushButton:focus {border:2px solid #cec4ff}
        QPushButton:disabled {background:#121626;color:#818ba5}
        QPushButton#primary {background:#a9f5d6;color:#0a3027;font-weight:750;border:0}
        QPushButton#primary:disabled {background:#405b59;color:#cfdfdc}
        QPushButton#tile {padding:17px 15px;min-height:44px;text-align:left;font-size:17px;font-weight:750}
        QPushButton#text {background:transparent;color:#cec4ff;border:0}
    """)
    outer = QVBoxLayout(window)
    outer.setContentsMargins(0, 0, 0, 0)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    outer.addWidget(scroll)
    content = QWidget()
    scroll.setWidget(content)
    layout = QVBoxLayout(content)
    layout.setContentsMargins(25, 22, 25, 20)
    layout.setSpacing(11)
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    logo = QPixmap(str(root / "shared/res/drawable-nodpi/zshare_logo.png"))
    window.setWindowIcon(QIcon(logo))
    header = QHBoxLayout()
    mark = QLabel()
    mark.setPixmap(logo.scaledToHeight(28, Qt.TransformationMode.SmoothTransformation))
    header.addWidget(mark)
    brand = QLabel("ZShare")
    brand.setObjectName("brand")
    header.addWidget(brand)
    header.addStretch()
    badge = QLabel("Disconnected")
    badge.setObjectName("badge")
    header.addWidget(badge)
    layout.addLayout(header)

    hero = QFrame()
    hero.setObjectName("hero")
    hero_layout = QVBoxLayout(hero)
    hero_layout.setContentsMargins(21, 21, 21, 20)
    headline = QLabel("Connect to your phone")
    headline.setWordWrap(True)
    headline.setObjectName("headline")
    hero_layout.addWidget(headline)
    hint = QLabel("Open Connect to PC on your phone, then scan its QR.")
    hint.setWordWrap(True)
    hint.setObjectName("subtle")
    hero_layout.addWidget(hint)
    layout.addWidget(hero)

    section = QLabel("Transfer files")
    section.setObjectName("section")
    layout.addWidget(section)
    actions = QHBoxLayout()
    layout.addLayout(actions)
    activity = QLabel("Activity")
    activity.setObjectName("section")
    layout.addWidget(activity)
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
    status.setObjectName("status")
    layout.addWidget(status)
    direct_profile = None
    active_hotspot = None
    paired = None
    job = None
    transfer_buttons = []
    footer = QHBoxLayout()
    layout.addLayout(footer)

    def sync_controls(working=False):
        connected = paired is not None
        badge.setText("Connected" if connected else ("Connecting" if working else "Disconnected"))
        headline.setText("Phone connected" if connected else "Connect to your phone")
        hint.setText("Send or receive files over Direct Link." if connected else
                     "Show a QR here, then scan it from ZShare on your phone.")
        pc_qr.setVisible(not connected)
        pc_qr.setEnabled(not working)
        lan_qr.setVisible(sys.platform == "win32" and not connected)
        lan_qr.setEnabled(not working)
        if direct:
            direct.setVisible(not connected)
            direct.setEnabled(not working)
        close_link.setVisible(connected and not working)
        for button in transfer_buttons:
            button.setEnabled(connected and not working)


    def save_connection(connection):
        nonlocal direct_profile, active_hotspot, paired
        new_profile, hotspot, bundle, pin, address, local_address = connection
        if direct_profile:
            remove_profile(direct_profile)
        if active_hotspot:
            active_hotspot.close()
        direct_profile = new_profile
        active_hotspot = hotspot
        paired = bundle, pin, address, local_address

    def join_direct():
        nonlocal job
        if job is not None and job.isRunning():
            return
        try:
            value = scan_camera(window)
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
            job.paired.emit((profile, None, link.bundle, link.pin, address, local_address))
            return "Connected to your phone"

        sync_controls(working=True)
        job = Job(connect)
        job.paired.connect(save_connection)
        job.progress.connect(status.setText)
        job.result.connect(status.setText)
        job.finished.connect(sync_controls)
        job.start()

    direct = None
    if sys.platform == "win32":
        direct = QPushButton("Connect to phone")
        direct.clicked.connect(join_direct)
        direct.setObjectName("primary")
        hero_layout.addWidget(direct, alignment=Qt.AlignmentFlag.AlignLeft)

    def show_pc_qr(use_hotspot):
        nonlocal job
        if job is not None and job.isRunning():
            return
        cancel = Event()
        dialog = QDialog(window)
        dialog.setWindowTitle("ZShare PC connection QR")
        dialog.setMaximumWidth(390)
        box = QVBoxLayout(dialog)
        instructions = QLabel("Starting the PC hotspot…" if use_hotspot else
                              "On your phone, open ZShare and tap Scan PC QR. Use the same Wi-Fi on both devices.")
        instructions.setWordWrap(True)
        box.addWidget(instructions)
        qr = QLabel()
        qr.setAccessibleName("ZShare PC connection QR")
        qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(qr)

        def display_qr(payload):
            if cancel.is_set():
                return
            code = QPixmap()
            screen = window.screen()
            available = screen.availableGeometry()
            target = min(290, max(150, min(available.width(), available.height()) - 180))
            density = screen.devicePixelRatio()
            if not code.loadFromData(render_pc_qr(payload, int(target * density)), "PNG"):
                cancel.set()
                return
            code.setDevicePixelRatio(density)
            qr.setPixmap(code)
            if use_hotspot:
                instructions.setText("Open Scan PC QR on your phone and approve the connection when Android asks.")
            dialog.adjustSize()

        button = QPushButton("Cancel")
        button.clicked.connect(dialog.reject)
        box.addWidget(button)
        dialog.finished.connect(lambda _: cancel.set())

        def listen(report):
            hotspot = None
            try:
                if use_hotspot:
                    try:
                        hotspot = WindowsHotspot(root / "ZShare.Hotspot.exe")
                    except (OSError, ValueError) as error:
                        return f"{error} Try Scan phone QR or Use existing Wi-Fi."
                if cancel.is_set():
                    return "QR closed."
                server = LanPairing(cert, key, local_bundle,
                                    credentials=hotspot.credentials if hotspot else None)
                try:
                    job.qr_ready.emit(server.payload)
                    peer = server.await_peer(cancel)
                finally:
                    server.close()
                if peer is None:
                    return "QR closed." if cancel.is_set() else "QR expired. Open a new QR to connect."
                job.paired.emit((None, hotspot, *peer))
                hotspot = None
                return "Connected to your phone"
            finally:
                if hotspot:
                    hotspot.close()

        sync_controls(working=True)
        status.setText("Waiting for your phone to scan…")
        job = Job(listen)
        job.qr_ready.connect(display_qr)
        job.paired.connect(save_connection)
        job.result.connect(status.setText)
        job.finished.connect(dialog.accept)
        job.finished.connect(sync_controls)
        job.finished.connect(dialog.deleteLater)
        job.start()
        dialog.open()

    pc_qr = QPushButton("Show connection QR")
    pc_qr.clicked.connect(lambda: show_pc_qr(sys.platform == "win32"))
    hero_layout.addWidget(pc_qr, alignment=Qt.AlignmentFlag.AlignLeft)

    lan_qr = QPushButton("Use existing Wi-Fi")
    lan_qr.clicked.connect(lambda: show_pc_qr(False))
    if sys.platform == "win32":
        hero_layout.addWidget(lan_qr, alignment=Qt.AlignmentFlag.AlignLeft)
    else:
        lan_qr.hide()

    def disconnect():
        nonlocal paired, direct_profile, active_hotspot
        paired = None
        if active_hotspot:
            active_hotspot.close()
            active_hotspot = None
        if direct_profile:
            remove_profile(direct_profile)
            direct_profile = None

    def disconnect_clicked():
        disconnect()
        status.setText("Disconnected")
        sync_controls()

    close_link = QPushButton("Disconnect")
    close_link.clicked.connect(disconnect_clicked)
    close_link.setObjectName("text")
    footer.addWidget(close_link)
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
    history_button.setObjectName("text")
    footer.insertWidget(0, history_button)
    footer.addStretch()
    stop = QPushButton("Stop after current file")
    stop.setObjectName("text")
    stop.setVisible(False)
    footer.addWidget(stop)
    stopping = Event()
    stop.clicked.connect(stopping.set)
    def start(receiving):
        nonlocal job
        if job is not None and job.isRunning():
            return
        if paired is None:
            status.setText("Connect to your phone first.")
            return
        bundle, expected, address, local_address = paired
        pem = import_bundle(bundle, expected)
        p = 8765
        if receiving:
            selected = QFileDialog.getExistingDirectory(window, "Receive into folder")
            if not selected:
                return
            count = 1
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
            nonlocal count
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
                        def on_offer(more):
                            nonlocal count
                            if completed == 0:
                                count = more + 1
                            if more != count - completed - 1:
                                raise ValueError("Unexpected batch count")

                        while completed < count:
                            if completed:
                                report(f"Waiting for file {completed + 1}/{count}…")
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
                                    saved = receive_from(conn, ctx, expected, selected, begin, progress, on_offer=on_offer)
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
                        ok = send_to(endpoint, ctx, endpoint[0], expected, path, progress, on_prepared=begin,
                                     more=count - completed - 1, source_address=(local_address, 0))
                    except (OSError, EOFError, ValueError) as error:
                        return f"Sent {completed}/{count}. Stopped: {error}"
                    if not ok:
                        return f"Sent {completed}/{count}. File rejected or incomplete."
                    record(Path(path).name, "Sent")
                    completed += 1
                return f"Sent {completed} file(s)"
        sync_controls(working=True)
        status.setText("Waiting for peer…" if receiving else "Preparing file…")
        job = Job(action)
        job.progress.connect(status.setText)
        job.result.connect(status.setText)
        job.finished.connect(sync_controls)
        stop.show()
        job.finished.connect(stop.hide)
        job.start()
    for label, receiving, icon in (("Send", False, QStyle.StandardPixmap.SP_ArrowUp),
                                  ("Receive", True, QStyle.StandardPixmap.SP_ArrowDown)):
        button = QPushButton(label)
        button.clicked.connect(lambda checked=False, r=receiving: start(r))
        button.setIcon(window.style().standardIcon(icon))
        button.setObjectName("tile")
        transfer_buttons.append(button)
        actions.addWidget(button, 1)
    layout.addStretch()
    sync_controls()
    app.aboutToQuit.connect(stopping.set)
    app.aboutToQuit.connect(lambda: [dialog.reject() for dialog in window.findChildren(QDialog) if dialog.isVisible()])
    window.show()
    if smoke_directory is not None:
        image = smoke_directory / "certificate.png"
        image.write_bytes(render_bundle(export_bundle(cert.read_bytes())))
        if import_bundle(read_bundle(image), own_fp) != cert.read_bytes():
            raise RuntimeError("Packaged pairing check failed")
        from io import BytesIO
        pc_payload = "zshare:pc:v1:" + local_bundle
        if read_bundle(BytesIO(render_pc_qr(pc_payload, 290))) != pc_payload:
            raise RuntimeError("Compact PC QR check failed")
        if sys.platform == "win32":
            import subprocess
            subprocess.run([str(root / "ZShare.Hotspot.exe"), "--smoke-test"],
                           check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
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
