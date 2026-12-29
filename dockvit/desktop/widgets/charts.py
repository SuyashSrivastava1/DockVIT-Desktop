"""QPainter trend chart for utilisation percentages."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from dockvit.desktop.formatting import format_time
from dockvit.desktop.theme import tokens
from dockvit.desktop.widgets.cards import Card


class TrendChart(QWidget):
    """Rolling time series on a fixed 0-100% scale, with a hover readout."""

    _GUTTER = 38
    _FOOTER = 18

    def __init__(self, max_points: int = 60, height: int = 110, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._points: deque[tuple[datetime, float]] = deque(maxlen=max_points)
        self._hover: int | None = None
        self.setFixedHeight(height)
        self.setMouseTracking(True)

    @property
    def values(self) -> list[float]:
        return [value for _, value in self._points]

    def add_point(self, value: float, at: datetime | None = None) -> None:
        self._points.append((at or datetime.now(timezone.utc), max(0.0, min(100.0, float(value)))))
        self._hover = None
        self.update()

    def _plot_rect(self) -> QRectF:
        return QRectF(self._GUTTER, 6, self.width() - self._GUTTER - 7, self.height() - self._FOOTER - 8)

    def _positions(self) -> list[QPointF]:
        plot = self._plot_rect()
        start = self._points[0][0]
        span = (self._points[-1][0] - start).total_seconds()
        return [
            QPointF(
                plot.left() + plot.width() * ((at - start).total_seconds() / span if span > 0 else 1.0),
                plot.bottom() - plot.height() * value / 100.0,
            )
            for at, value in self._points
        ]

    def paintEvent(self, event: object) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = painter.font()
        font.setPixelSize(10)
        painter.setFont(font)
        plot = self._plot_rect()

        for tick in (0, 50, 100):
            y = round(plot.bottom() - plot.height() * tick / 100.0) + 0.5
            painter.setPen(QPen(QColor(tokens.BORDER), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(tokens.TEXT_MUTED))
            painter.drawText(
                QRectF(0, y - 7, self._GUTTER - 8, 14),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{tick}%",
            )

        if len(self._points) < 2:
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, "Collecting data…")
            return

        footer = QRectF(plot.left(), self.height() - self._FOOTER + 2, plot.width(), self._FOOTER - 2)
        painter.drawText(footer, Qt.AlignmentFlag.AlignLeft, format_time(self._points[0][0]))
        painter.drawText(footer, Qt.AlignmentFlag.AlignRight, format_time(self._points[-1][0]))

        points = self._positions()
        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)
        area = QPainterPath(line)
        area.lineTo(points[-1].x(), plot.bottom())
        area.lineTo(points[0].x(), plot.bottom())
        area.closeSubpath()
        accent = QColor(tokens.ACCENT)
        wash = QColor(accent)
        wash.setAlphaF(0.12)
        painter.fillPath(area, wash)
        painter.setPen(
            QPen(accent, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        )
        painter.drawPath(line)

        marker = points[-1]
        if self._hover is not None:
            marker = points[self._hover]
            painter.setPen(QPen(QColor(tokens.TEXT_MUTED), 1))
            painter.drawLine(QPointF(marker.x(), plot.top()), QPointF(marker.x(), plot.bottom()))
        painter.setPen(QPen(QColor(tokens.SURFACE), 2))
        painter.setBrush(accent)
        painter.drawEllipse(marker, 5, 5)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if len(self._points) < 2:
            return
        x = event.position().x()
        positions = self._positions()
        self._hover = min(range(len(positions)), key=lambda i: abs(positions[i].x() - x))
        at, value = self._points[self._hover]
        QToolTip.showText(event.globalPosition().toPoint(), f"{format_time(at)}   {value:.1f}%", self)
        self.update()

    def leaveEvent(self, event: QEvent) -> None:
        self._hover = None
        self.update()
        super().leaveEvent(event)


class TrendCard(Card):
    """Trend chart with a title and the average and peak of the visible window."""

    def __init__(self, title: str, height: int = 110, parent: QWidget | None = None) -> None:
        super().__init__(title, parent=parent)
        self.chart = TrendChart(height=height)
        self.chart.setAccessibleName(title)
        self.body.addWidget(self.chart)

    def add_point(self, value: float, at: datetime | None = None) -> None:
        self.chart.add_point(value, at)
        values = self.chart.values
        summary = f"Avg {sum(values) / len(values):.0f}%  ·  Peak {max(values):.0f}%"
        self.caption_label.setText(summary)
        self.chart.setAccessibleDescription(summary)
