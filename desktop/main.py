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
    QFileDialog, QScrollArea, QListWidget, QFrame, QHBoxLayout, QStyle, QMenu)
from ztp.device_insights import connection_status, storage_snapshot
from ztp.insight_widgets import TransferPanel, storage_card
from ztp.direct_link import DirectLink, remove_profile
from ztp.qr_camera import scan_camera
from ztp.lan_pairing import LanPairing
from ztp.pc_qr import encode_pc_qr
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
    data = Signal(object)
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
    window.resize(830, 705)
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
        QFrame#insight {background:#151a2c;border:1px solid #2a3147;border-radius:14px}
        QFrame#insight QLabel {background:transparent}
        QProgressBar {min-height:8px;max-height:8px;border:0;border-radius:4px;background:#303851}
        QProgressBar::chunk {background:#a9f5d6;border-radius:4px}
        QLabel#sectionTitle {font-size:20px;font-weight:750;background:transparent}
        QFrame#driveCard {background:#1b2236;border:1px solid #35415a;border-radius:15px}
        QFrame#driveCard QLabel {background:transparent}
        QLabel#driveTitle {font-size:16px;font-weight:750;color:#edf5ff}
        QMenu {background:#182034;border:1px solid #35415a;padding:6px;border-radius:9px}
        QMenu::item {padding:8px 25px 8px 12px;border-radius:5px}
        QMenu::item:selected {background:#2d3a57;color:#a9f5d6}
        QPushButton#menu {background:#27324c;color:#ecefff;font-weight:700}
        QPushButton#menu::menu-indicator {image:none}
        QLabel#qrSurface {background:#ffffff;border:0;padding:0}
        QListWidget {background:#12192a;border:1px solid #303b53;border-radius:9px;padding:4px}
        QListWidget::item {padding:10px;border-radius:7px}
        QListWidget::item:alternate {background:#192338}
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
    menu_button = QPushButton("Menu  ▾")
    menu_button.setObjectName("menu")
    menu = QMenu(menu_button)
    menu_button.setMenu(menu)
    header.addWidget(menu_button)
    outer.insertLayout(0, header)
    header.setContentsMargins(25, 15, 25, 8)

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

    qr_panel = QFrame()
    qr_panel.setObjectName("insight")
    qr_box = QVBoxLayout(qr_panel)
    qr_box.setContentsMargins(16, 13, 16, 13)
    qr_title = QLabel("PC connection QR")
    qr_title.setObjectName("sectionTitle")
    qr_box.addWidget(qr_title)
    qr_instructions = QLabel()
    qr_instructions.setWordWrap(True)
    qr_box.addWidget(qr_instructions)
    qr_image = QLabel()
    qr_image.setObjectName("qrSurface")
    qr_image.setAccessibleName("ZShare PC connection QR")
    qr_box.addWidget(qr_image, alignment=Qt.AlignmentFlag.AlignHCenter)
    qr_cancel = QPushButton("Close QR")
    qr_box.addWidget(qr_cancel, alignment=Qt.AlignmentFlag.AlignRight)
    qr_panel.hide()
    layout.addWidget(qr_panel)

    section = QLabel("Transfer files")
    section.setObjectName("section")
    layout.addWidget(section)
    actions = QHBoxLayout()
    layout.addLayout(actions)
    activity = QLabel("Activity")
    activity.setObjectName("section")
    layout.addWidget(activity)
    telemetry = TransferPanel()
    telemetry.hide()
    layout.addWidget(telemetry)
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

    inspector_stop = Event()
    inspection = None
    connection_check = None
    last_connection = {}

    def reveal(widget):
        widget.show()
        QTimer.singleShot(0, lambda: scroll.ensureWidgetVisible(widget, 0, 14))

    def section_card(title):
        panel = QFrame()
        panel.setObjectName("insight")
        box = QVBoxLayout(panel)
        box.setContentsMargins(16, 13, 16, 14)
        label = QLabel(title)
        label.setObjectName("sectionTitle")
        box.addWidget(label)
        panel.hide()
        return panel, box

    storage_panel, storage_box = section_card("Device storage")
    storage_notice = QLabel()
    storage_notice.setWordWrap(True)
    storage_notice.setObjectName("subtle")
    storage_box.addWidget(storage_notice)
    storage_rows = QVBoxLayout()
    storage_box.addLayout(storage_rows)
    storage_refresh = QPushButton("Refresh storage")
    storage_box.addWidget(storage_refresh, alignment=Qt.AlignmentFlag.AlignLeft)
    layout.addWidget(storage_panel)

    def show_storage():
        nonlocal inspection
        reveal(storage_panel)
        if inspection is not None and inspection.isRunning():
            return
        inspector_stop.clear()
        while storage_rows.count():
            storage_rows.takeAt(0).widget().deleteLater()
        storage_notice.setText("Checking local drives…")
        storage_refresh.setEnabled(False)

        def display(volumes):
            storage_notice.setText("Used and free space on each local drive." if volumes else
                                   "No local storage volumes were reported.")
            for drive in volumes:
                storage_rows.addWidget(storage_card(*drive))

        def read_storage(_):
            inspection.data.emit(storage_snapshot(inspector_stop))
            return ""

        inspection = Job(read_storage)
        inspection.data.connect(display)
        inspection.result.connect(lambda message: storage_notice.setText(message) if message else None)
        inspection.finished.connect(lambda: storage_refresh.setEnabled(True))
        inspection.start()

    storage_refresh.clicked.connect(show_storage)
    connection_panel = QFrame()
    connection_panel.setObjectName("insight")
    connection_box = QVBoxLayout(connection_panel)
    connection_hint = QLabel("Checking Wi-Fi and Windows services…")
    connection_hint.setWordWrap(True)
    connection_title = QLabel("Connection checks")
    connection_title.setObjectName("sectionTitle")
    connection_box.addWidget(connection_title)
    connection_box.addWidget(connection_hint)
    connection_actions = QHBoxLayout()
    connection_box.addLayout(connection_actions)

    def update_connection_status(result):
        last_connection.update(result)
        connection_hint.setText("  ·  ".join(f"{name}: {value}" for name, value in result.items()))
        if result.get("Wi-Fi") in ("Off", "Disabled") or result.get("WLAN AutoConfig") != "Running":
            connection_hint.setStyleSheet("color:#ffcc9b")
        else:
            connection_hint.setStyleSheet("")
        connection_hint.setToolTip("Wi-Fi and WLAN AutoConfig support Direct Link. Bluetooth is optional.")

    def refresh_connections():
        nonlocal connection_check
        if connection_check is not None and connection_check.isRunning():
            return

        def check(_):
            connection_check.data.emit(connection_status(root / "ZShare.Hotspot.exe"))
            return ""

        connection_check = Job(check)
        connection_check.data.connect(update_connection_status)
        connection_check.start()

    if sys.platform == "win32":
        layout.addWidget(connection_panel)
        connection_panel.hide()
        for label, uri in (("Wi-Fi settings", "ms-settings:network-wifi"),
                           ("Bluetooth settings", "ms-settings:bluetooth")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, target=uri: os.startfile(target))
            connection_actions.addWidget(button)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(refresh_connections)
        connection_actions.addWidget(refresh)
        if smoke_directory is None:
            QTimer.singleShot(0, refresh_connections)
            app.applicationStateChanged.connect(
                lambda state: refresh_connections() if state == Qt.ApplicationState.ApplicationActive else None)

    def show_connection_checks():
        reveal(connection_panel)
        refresh_connections()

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
        direct.setText("Scan phone QR")
        hero_layout.addWidget(direct, alignment=Qt.AlignmentFlag.AlignLeft)

    def show_pc_qr(use_hotspot):
        nonlocal job
        if job is not None and job.isRunning():
            return
        if use_hotspot and last_connection.get("Wi-Fi") in ("Off", "Disabled"):
            status.setText("Wi-Fi is off. Turn it on in Wi-Fi settings and try again.")
            show_connection_checks()
            return
        if use_hotspot and last_connection.get("WLAN AutoConfig") == "Stopped":
            status.setText("WLAN AutoConfig is stopped. Start it in Windows Services, then try again.")
            show_connection_checks()
            return
        qr_stopped.clear()
        qr_image.clear()
        qr_image.hide()
        qr_instructions.setText("Starting the PC hotspot…" if use_hotspot else
                                "Getting the PC connection code ready…")

        def display_qr(payload):
            if qr_stopped.is_set():
                return
            code = QPixmap()
            screen = window.screen()
            available = screen.availableGeometry()
            target = min(380, max(180, min(available.width(), available.height()) - 140),
                         max(180, scroll.viewport().width() - 110))
            density = screen.devicePixelRatio()
            try:
                if not code.loadFromData(render_pc_qr(payload, int(target * density)), "PNG"):
                    raise ValueError("Could not render the QR.")
            except (OSError, ValueError) as error:
                qr_stopped.set()
                status.setText(str(error))
                return
            code.setDevicePixelRatio(density)
            qr_image.setPixmap(code)
            qr_image.show()
            qr_instructions.setText("Open Scan PC QR on your phone. Keep all four corners visible." if use_hotspot else
                                    "On the same local network, open Scan PC QR on your phone.")
            reveal(qr_panel)

        def listen(report):
            hotspot = None
            try:
                if use_hotspot:
                    try:
                        hotspot = WindowsHotspot(root / "ZShare.Hotspot.exe")
                    except (OSError, ValueError) as error:
                        return f"{error} Try Scan phone QR or Use existing Wi-Fi."
                if qr_stopped.is_set():
                    return "QR closed."
                server = LanPairing(cert, key, local_bundle,
                                    credentials=hotspot.credentials if hotspot else None)
                try:
                    job.qr_ready.emit(server.payload)
                    peer = server.await_peer(qr_stopped)
                finally:
                    server.close()
                if peer is None:
                    return "QR closed." if qr_stopped.is_set() else "QR expired. Open a new QR to connect."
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
        job.finished.connect(qr_panel.hide)
        job.finished.connect(sync_controls)
        reveal(qr_panel)
        job.start()

    qr_stopped = Event()

    def cancel_qr():
        qr_stopped.set()
        qr_panel.hide()

    qr_cancel.clicked.connect(cancel_qr)
    pc_qr = QPushButton("Show connection QR")
    pc_qr.setObjectName("primary")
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

    history_panel, history_box = section_card("Recent transfers")
    items = QListWidget()
    items.setAlternatingRowColors(True)
    items.setMinimumHeight(140)
    history_box.addWidget(items)
    layout.addWidget(history_panel)

    def show_history():
        items.clear()
        try:
            for date, direction, name in history.recent():
                items.addItem(f"{date}  ·  {direction}  ·  {name}")
            if items.count() == 0:
                items.addItem("No completed transfers yet.")
        except sqlite3.Error as error:
            items.addItem(f"Cannot read history: {error}")
        reveal(history_panel)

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
            pending_bytes = 0
            previous_bytes = 0
            speed = 0.0

            def begin(name, size):
                nonlocal meter, last_update, pending_bytes, previous_bytes, speed
                meter = Progress(size)
                pending_bytes = previous_bytes = 0
                speed = 0.0
                last_update = time.monotonic()
                job.data.emit((0, size, 0.0, None, True))
                return True

            def progress(delta):
                nonlocal last_update, pending_bytes, previous_bytes, speed
                pending_bytes += delta
                now = time.monotonic()
                elapsed = now - last_update
                if elapsed < 0.2 and meter.done + pending_bytes != meter.total:
                    return
                meter.advance(pending_bytes)
                pending_bytes = 0
                last_update = now
                snap = meter.snapshot()
                if elapsed > 0:
                    sample = (snap.transferred - previous_bytes) / elapsed
                    speed = 0.65 * speed + 0.35 * sample if speed else sample
                previous_bytes = snap.transferred
                remaining = snap.total - snap.transferred
                eta = remaining / speed if speed > 0 else None
                job.data.emit((snap.transferred, snap.total, speed, eta, False))
                report(f"File {completed + 1}/{count}  ·  {snap.percent:.0f}%")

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
        job.data.connect(telemetry.update_snapshot)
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
    menu.addAction("Connection", lambda: reveal(hero))
    menu.addAction("Transfer files", lambda: reveal(section))
    menu.addAction("Storage", show_storage)
    if sys.platform == "win32":
        menu.addAction("Connection checks", show_connection_checks)
    menu.addAction("Recent transfers", show_history)
    layout.addStretch()
    sync_controls()
    app.aboutToQuit.connect(stopping.set)
    app.aboutToQuit.connect(inspector_stop.set)
    app.aboutToQuit.connect(qr_stopped.set)
    window.show()
    if smoke_directory is not None:
        image = smoke_directory / "certificate.png"
        image.write_bytes(render_bundle(export_bundle(cert.read_bytes())))
        if import_bundle(read_bundle(image), own_fp) != cert.read_bytes():
            raise RuntimeError("Packaged pairing check failed")
        from io import BytesIO
        from types import SimpleNamespace
        pc_payload = encode_pc_qr(local_bundle, ["192.168.137.1"], 8766, "ab" * 24,
                                  {"ssid": "DIRECT-ZShare-123ABC", "passphrase": "AB" * 12})
        if read_bundle(BytesIO(render_pc_qr(pc_payload, 290))) != pc_payload:
            raise RuntimeError("Compact PC QR check failed")
        if sys.platform == "win32":
            import subprocess
            subprocess.run([str(root / "ZShare.Hotspot.exe"), "--smoke-test"],
                           check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        telemetry.update_snapshot((0, 1024, 0.0, None, True))
        telemetry.update_snapshot((512, 1024, 2048.0, 0.25, False))
        if "2.0 KiB/s" not in telemetry.headline.text():
            raise RuntimeError("Transfer dashboard check failed")
        storage_panel.show()
        storage_rows.addWidget(storage_card("C:\\", SimpleNamespace(total=40, used=20, free=20),
                                            {"Photos": 10, "Other / unclassified": 10}, True))
        if (storage_panel.window() is not window or qr_panel.window() is not window or
                [action.text() for action in menu.actions()].count("Storage") != 1):
            raise RuntimeError("Single-window dashboard check failed")
        QTimer.singleShot(250, app.quit)
    result = app.exec()
    if job is not None:
        job.wait()
    for background in (inspection, connection_check):
        if background is not None:
            background.wait()
    disconnect()
    return result

if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        with tempfile.TemporaryDirectory() as temp:
            sys.exit(main(Path(temp)))
    sys.exit(main())
