"""Development preview; transfer actions intentionally unavailable until pairing."""
import sys
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QPushButton, QFileDialog

def main():
    app = QApplication(sys.argv)
    window = QWidget()
    window.setWindowTitle("ZShare — Development Preview")
    window.resize(800, 500)
    window.setStyleSheet("QWidget { background: #0f172a; color: #f8fafc; font-size: 16px; } QPushButton { background: #2563eb; padding: 12px; border-radius: 8px; }")
    layout = QVBoxLayout(window)
    heading = QLabel("ZShare")
    heading.setStyleSheet("font-size: 36px; font-weight: bold;")
    layout.addWidget(heading)
    layout.addWidget(QLabel("Offline file sharing • Development preview"))
    status = QLabel("Secure pairing and transfer integration pending.")
    status.setWordWrap(True)
    button = QPushButton("Select file")
    def select():
        path, _ = QFileDialog.getOpenFileName(window, "Select file")
        if path:
            status.setText("File selected. Transfer is not available in this preview.")
    button.clicked.connect(select)
    layout.addWidget(button)
    layout.addWidget(status)
    layout.addStretch()
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
