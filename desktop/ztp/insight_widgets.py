"""Small dashboard charts rendered by Qt."""
from collections import deque

from PySide6.QtCore import QPointF, QPropertyAnimation
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QLabel, QProgressBar, QVBoxLayout, QWidget

from .device_insights import format_bytes


class SpeedTrace(QWidget):
    def __init__(self):
        super().__init__()
        self.samples = deque(maxlen=36)
        self.setMinimumHeight(48)
        self.setAccessibleName("Transfer speed history")

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#303851"), 1))
        painter.drawLine(0, self.height() - 5, self.width(), self.height() - 5)
        if len(self.samples) < 2:
            return
        scale = max(1, max(self.samples))
        dx = (self.width() - 4) / (self.samples.maxlen - 1)
        points = [QPointF(2 + index * dx, self.height() - 5 - value * (self.height() - 10) / scale)
                  for index, value in enumerate(self.samples)]
        painter.setPen(QPen(QColor("#a9f5d6"), 2))
        painter.drawPolyline(QPolygonF(points))


class TransferPanel(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("insight")
        box = QVBoxLayout(self)
        self.headline = QLabel()
        self.headline.setWordWrap(True)
        self.headline.setObjectName("section")
        box.addWidget(self.headline)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Current file progress")
        box.addWidget(self.progress)
        self.trace = SpeedTrace()
        box.addWidget(self.trace)
        self.animate = QPropertyAnimation(self.progress, b"value", self)
        self.animate.setDuration(175)

    def update_snapshot(self, snapshot):
        transferred, total, speed, eta, reset = snapshot
        self.animate.stop()
        if reset:
            self.trace.samples.clear()
            self.progress.setValue(0)
        else:
            target = min(1000, round(transferred * 1000 / total)) if total else 0
            self.animate.setStartValue(self.progress.value())
            self.animate.setEndValue(target)
            self.animate.start()
        self.trace.samples.append(speed)
        self.trace.update()
        detail = f"  ·  {eta:.0f}s remaining" if eta is not None and eta > 0 else ""
        self.headline.setText(f"{format_bytes(speed)}/s  ·  {format_bytes(transferred)} of {format_bytes(total)}{detail}")
        self.show()
