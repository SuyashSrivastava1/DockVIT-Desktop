"""Cards, statistic tiles, meters, badges, and key/value blocks."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from dockvit.desktop.formatting import EMPTY
from dockvit.desktop.theme import tokens


def make_label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    """Create a plain-text label; `role` is a text role defined in the stylesheet."""
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    if role:
        label.setObjectName(role)
    return label


def set_tone(widget: QWidget, tone: str) -> None:
    """Set the `tone` style property, restyling only when it changes."""
    if widget.property("tone") != tone:
        widget.setProperty("tone", tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class StatusBadge(QLabel):
    """Status pill. The dot and wording carry the state along with the colour."""

    def __init__(self, text: str = EMPTY, status: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusBadge")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_status(text, status)

    def set_status(self, text: str, status: str) -> None:
        self.setText(f"●  {text}")
        set_tone(self, tokens.tone_for(status))


class Card(QFrame):
    """Bordered surface with an optional title row and a vertical `body` layout."""

    def __init__(self, title: str = "", caption: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 16)
        self.body.setSpacing(10)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        self.title_label = make_label(title, "SectionTitle")
        self.caption_label = make_label(caption, "Caption")
        if title:
            self.header.addWidget(self.title_label)
            self.header.addStretch()
            self.header.addWidget(self.caption_label)
            self.body.addLayout(self.header)


class Meter(QWidget):
    """Thin horizontal meter whose colour reflects severity."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._percent: float | None = None
        self._severity = "normal"
        self.setFixedHeight(6)

    def set_percent(self, percent: float | None, severity: str | None = None) -> None:
        self._percent = None if percent is None else max(0.0, min(100.0, percent))
        self._severity = severity or tokens.severity_for(percent or 0.0)
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802
        fill, track = tokens.METER_COLORS[self._severity]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        rect = QRectF(self.rect())
        radius = rect.height() / 2
        painter.setBrush(QColor(track if self._percent is not None else tokens.RAISED))
        painter.drawRoundedRect(rect, radius, radius)
        if self._percent:
            rect.setWidth(max(rect.height(), rect.width() * self._percent / 100.0))
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(rect, radius, radius)


class MeterRow(QWidget):
    """Labelled meter: name on the left, value on the right, bar underneath."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(5)
        self.detail_label = make_label("", "Caption")
        self.value_label = make_label(EMPTY, "MeterValue")
        self.meter = Meter()
        layout.addWidget(make_label(label, "FieldLabel"), 0, 0)
        layout.addWidget(self.detail_label, 0, 1, Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.value_label, 0, 2, Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.meter, 1, 0, 1, 3)
        layout.setColumnStretch(1, 1)

    def set_value(self, percent: float, detail: str = "") -> None:
        self.value_label.setText(f"{percent:.0f}%")
        self.detail_label.setText(detail)
        self.meter.set_percent(percent)

    def clear(self) -> None:
        self.value_label.setText(EMPTY)
        self.detail_label.setText("")
        self.meter.set_percent(None)


class StatTile(QFrame):
    """One headline number with a label, a caption, and an optional meter."""

    clicked = Signal()

    def __init__(
        self,
        label: str,
        caption: str = "",
        with_meter: bool = False,
        clickable: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._clickable = clickable
        if clickable:
            self.setProperty("clickable", True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.setAccessibleName(label)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(3)
        self.value_label = make_label(EMPTY, "StatValue")
        self.caption_label = make_label(caption, "Caption")
        layout.addWidget(make_label(label, "StatLabel"))
        layout.addWidget(self.value_label)
        self.meter = Meter() if with_meter else None
        if self.meter is not None:
            layout.addWidget(self.meter)
            layout.addSpacing(3)
        layout.addWidget(self.caption_label)
        layout.addStretch()

    def set_value(
        self, value: str, caption: str | None = None, tone: str = "", percent: float | None = None
    ) -> None:
        self.value_label.setText(value)
        set_tone(self.value_label, tone)
        if caption is not None:
            self.caption_label.setText(caption)
        if self.meter is not None:
            self.meter.set_percent(percent)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._clickable and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if self._clickable and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class KeyValueGrid(QWidget):
    """Aligned label/value pairs with selectable, plain-text values."""

    def __init__(self, label_width: int = 130, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setHorizontalSpacing(12)
        self._layout.setVerticalSpacing(9)
        self._layout.setColumnMinimumWidth(0, label_width)
        self._layout.setColumnStretch(1, 1)
        self._values: dict[str, QLabel] = {}

    def set_items(self, items: list[tuple[str, str]]) -> None:
        """Update values in place when the labels are unchanged, else rebuild the rows."""
        if [label for label, _ in items] != list(self._values):
            while (item := self._layout.takeAt(0)) is not None:
                if (widget := item.widget()) is not None:
                    widget.hide()
                    widget.deleteLater()
            self._values = {}
            for row, (label, _) in enumerate(items):
                value_label = make_label(wrap=True)
                value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                self._layout.addWidget(make_label(label, "FieldLabel"), row, 0, Qt.AlignmentFlag.AlignTop)
                self._layout.addWidget(value_label, row, 1)
                self._values[label] = value_label
        for label, value in items:
            self._values[label].setText(value or EMPTY)
