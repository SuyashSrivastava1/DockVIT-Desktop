"""Button helpers and the segmented filter control."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QSizePolicy, QWidget


def make_button(text: str, variant: str = "default", compact: bool = False) -> QPushButton:
    """Create a button; `variant` is `default`, `primary`, or `danger`."""
    button = QPushButton(text.replace("&", "&&"))
    button.setProperty("variant", variant)
    button.setProperty("compact", compact)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if compact:
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return button


def make_cell_actions(*buttons: QPushButton) -> QWidget:
    """Lay out compact buttons for use as a table cell."""
    container = QWidget()
    container.setObjectName("CellContainer")
    layout = QHBoxLayout(container)
    layout.setContentsMargins(12, 0, 12, 0)
    layout.setSpacing(6)
    for button in buttons:
        layout.addWidget(button)
    layout.addStretch()
    return container


class SegmentedControl(QFrame):
    """Single-choice control whose segments can carry a count, doubling as summary statistics."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SegmentedControl")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._labels = dict(options)
        self._buttons: dict[str, QPushButton] = {}
        for key, label in options:
            button = QPushButton(label)
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(button)
            self._buttons[key] = button
            layout.addWidget(button)
        self._current = options[0][0]
        self._buttons[self._current].setChecked(True)
        for key, button in self._buttons.items():
            button.toggled.connect(lambda checked, k=key: self._on_toggled(k, checked))

    def current(self) -> str:
        return self._current

    def set_current(self, key: str) -> None:
        self._buttons[key].setChecked(True)

    def set_counts(self, counts: dict[str, int]) -> None:
        for key, count in counts.items():
            self._buttons[key].setText(f"{self._labels[key]}  {count}")

    def clear_counts(self) -> None:
        for key, button in self._buttons.items():
            button.setText(self._labels[key])

    def _on_toggled(self, key: str, checked: bool) -> None:
        if checked:
            self._current = key
            self.changed.emit(key)
