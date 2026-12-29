"""Non-blocking toast notification overlay."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget

from dockvit.desktop.theme import tokens
from dockvit.desktop.widgets.cards import make_label, set_tone


class ToastManager:
    """Displays transient toast notifications at the bottom-right of a parent widget."""

    _MARGIN = 24

    def __init__(self, parent: QWidget) -> None:
        self._parent = parent
        self._label = make_label(role="Toast", wrap=True)
        self._label.setParent(parent)
        self._label.hide()
        self._timer = QTimer(parent)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._label.hide)

    def show(self, message: str, level: str = "info", duration_ms: int = 4500) -> None:
        """Show `message`; `level` is `info`, `success`, `warning`, or `error`."""
        set_tone(self._label, tokens.tone_for(level))
        self._label.setText(message)
        text_width = self._label.fontMetrics().horizontalAdvance(message)
        width = min(420, max(240, text_width + 44))
        self._label.setFixedWidth(width)
        self._label.setFixedHeight(self._label.heightForWidth(width))
        self._label.move(
            max(12, self._parent.width() - width - self._MARGIN),
            max(12, self._parent.height() - self._label.height() - self._MARGIN),
        )
        self._label.raise_()
        self._label.show()
        self._timer.start(duration_ms)
