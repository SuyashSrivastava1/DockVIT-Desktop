"""Non-blocking toast notification overlay."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget


class ToastManager:
    """Displays transient toast notifications at the bottom-right of a parent widget."""

    def __init__(self, parent: QWidget) -> None:
        self._parent = parent
        self._label = QLabel(parent)
        self._label.setWordWrap(True)
        self._label.hide()
        self._timer = QTimer(parent)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._label.hide)

    def show(self, message: str, level: str = "info", duration_ms: int = 3500) -> None:
        colors = {
            "info": ("#1E3A8A", "#DBEAFE"),
            "success": ("#065F46", "#D1FAE5"),
            "warning": ("#78350F", "#FEF3C7"),
            "error": ("#7F1D1D", "#FEE2E2"),
        }
        bg, fg = colors.get(level, colors["info"])
        self._label.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 8px; "
            "padding: 10px 14px; font-weight: 600; font-size: 12px;"
        )
        self._label.setText(message)
        self._label.adjustSize()
        pw = self._parent.width()
        ph = self._parent.height()
        lw = min(380, max(220, self._label.sizeHint().width() + 24))
        self._label.setFixedWidth(lw)
        self._label.adjustSize()
        self._label.move(max(12, pw - lw - 20), max(12, ph - self._label.height() - 20))
        self._label.raise_()
        self._label.show()
        self._timer.start(duration_ms)
