"""Inline loading indicator banner."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QWidget


class LoadingBanner(QWidget):
    """Compact indeterminate progress banner."""

    def __init__(self, text: str = "Loading...", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        self.label = QLabel(text)
        self.label.setStyleSheet("color: #93C5FD; font-size: 12px;")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setMaximumWidth(180)
        self.bar.setMaximumHeight(10)
        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        layout.addStretch()
        self.hide()

    def start(self, text: str = "Loading...") -> None:
        self.label.setText(text)
        self.show()

    def stop(self) -> None:
        self.hide()
