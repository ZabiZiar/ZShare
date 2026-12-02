"""Read a QR directly from the Windows camera."""
import time

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtMultimedia import QCamera, QMediaCaptureSession
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QDialog, QFileDialog, QLabel, QPushButton, QVBoxLayout

from .direct_link import PREFIX
from .qr_image import read_bundle


def scan_camera(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Scan phone Direct Link QR")
    dialog.resize(620, 480)
    layout = QVBoxLayout(dialog)
    status = QLabel("Point your camera at the QR shown on your phone.")
    layout.addWidget(status)
    video = QVideoWidget()
    layout.addWidget(video)
    camera = QCamera(dialog)
    session = QMediaCaptureSession(dialog)
    session.setCamera(camera)
    session.setVideoOutput(video)
    value = None
    last_scan = 0.0

    def frame_changed(frame):
        nonlocal last_scan, value
        tick = time.monotonic()
        if value or tick - last_scan < 0.3 or not frame.isValid():
            return
        last_scan = tick
        image = frame.toImage()
        if image.isNull():
            return
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        from io import BytesIO
        try:
            result = read_bundle(BytesIO(bytes(buffer.data())))
        except ValueError:
            return
        if result.startswith(PREFIX):
            value = result
            dialog.accept()
        else:
            status.setText("Scan the QR under Direct Link on the phone.")

    def open_image():
        nonlocal value
        path, _ = QFileDialog.getOpenFileName(dialog, "Open connection QR", "",
                                             "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        try:
            result = read_bundle(path)
        except (OSError, ValueError) as error:
            status.setText(str(error))
            return
        if result.startswith(PREFIX):
            value = result
            dialog.accept()
        else:
            status.setText("Open the QR shown by ZShare on your phone.")

    choose = QPushButton("Open QR image")
    choose.clicked.connect(open_image)
    layout.addWidget(choose)
    video.videoSink().videoFrameChanged.connect(frame_changed)
    camera.errorOccurred.connect(lambda _, message: status.setText(message + " You can open a QR image instead."))
    camera.start()
    try:
        dialog.exec()
        return value
    finally:
        camera.stop()
        session.setCamera(None)
