"""Lightweight QPainter sparkline chart widget for resource trends."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class SparklineChart(QWidget):
    """Renders a rolling time-series sparkline."""

    def __init__(
        self,
        color: str = "#3B82F6",
        max_points: int = 40,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self._values: deque[float] = deque(maxlen=max_points)
        self.setMinimumHeight(48)
        self.setMaximumHeight(64)

    def add_point(self, value: float) -> None:
        self._values.append(max(0.0, min(100.0, float(value))))
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()

        painter.fillRect(0, 0, w, h, QColor("#0B0F17"))
        if len(self._values) < 2:
            return

        pen = QPen(self._color, 2.0)
        painter.setPen(pen)

        pts: list[QPointF] = []
        n = len(self._values)
        for idx, val in enumerate(self._values):
            x = (idx / max(1, n - 1)) * (w - 8) + 4
            y = h - 4 - (val / 100.0) * (h - 8)
            pts.append(QPointF(x, y))

        for i in range(len(pts) - 1):
            painter.drawLine(pts[i], pts[i + 1])
