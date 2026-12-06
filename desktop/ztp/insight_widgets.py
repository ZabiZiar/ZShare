"""Small dashboard charts rendered by Qt."""
from collections import deque
from html import escape

from PySide6.QtCore import QPointF, QPropertyAnimation, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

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


class CapacityChart(QWidget):
    def __init__(self, total, categories):
        super().__init__()
        self.total = max(1, total)
        self.categories = categories
        self.setFixedHeight(13)
        self.setAccessibleName("Storage capacity chart")

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 6, 6)
        painter.setClipPath(clip)
        painter.fillRect(bounds, QColor("#253447"))
        left = 0.0
        for _, amount, color in self.categories:
            width = amount * bounds.width() / self.total
            painter.fillRect(QRectF(left, 0, width, bounds.height()), QColor(color))
            left += width


def storage_card(drive, size, categories, partial):
    card = QFrame()
    card.setObjectName("driveCard")
    body = QVBoxLayout(card)
    body.setContentsMargins(17, 14, 17, 14)
    body.setSpacing(8)
    drive_name = drive.rstrip("\\")
    name = QLabel(f"Drive {drive_name}")
    name.setObjectName("driveTitle")
    body.addWidget(name)
    if size is None:
        body.addWidget(QLabel("Storage unavailable"))
        return card

    figures = QHBoxLayout()
    for caption, amount in (("Used", size.used), ("Free", size.free), ("Total", size.total)):
        group = QVBoxLayout()
        group.setSpacing(2)
        value = QLabel(format_bytes(amount))
        value.setObjectName("driveTitle")
        group.addWidget(value)
        label = QLabel(caption)
        label.setObjectName("subtle")
        group.addWidget(label)
        figures.addLayout(group, 1)
    body.addLayout(figures)
    colors = ("#94e7cf", "#ada2ec", "#76b8e3", "#ffc78c", "#db9ad5", "#687796")
    segments = [(label, amount, color) for (label, amount), color in zip(categories.items(), colors) if amount]
    body.addWidget(CapacityChart(size.total, segments))
    if segments:
        legend = QLabel(" &nbsp; ".join(
            f'<span style="color:{color}">●</span> {escape(label)} {format_bytes(amount)}'
            for label, amount, color in segments
        ))
        legend.setWordWrap(True)
        legend.setObjectName("subtle")
        body.addWidget(legend)
    if partial:
        hint = QLabel("Protected or unscanned files are grouped in Other.")
        hint.setWordWrap(True)
        hint.setObjectName("subtle")
        body.addWidget(hint)
    return card
