"""SVG icon loading with per-state tinting."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from dockvit.desktop.theme import ICONS_DIR, tokens

_RENDER_SIZE = 64  # rendered large so icons stay crisp on high-DPI displays


def _render(name: str, color: str) -> QPixmap:
    svg = (ICONS_DIR / f"{name}.svg").read_text(encoding="utf-8").replace(tokens.TEXT_SECONDARY, color)
    pixmap = QPixmap(_RENDER_SIZE, _RENDER_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter)
    painter.end()
    return pixmap


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    """Return a tinted icon; checked buttons show it in the accent colour."""
    result = QIcon(_render(name, tokens.TEXT_SECONDARY))
    result.addPixmap(_render(name, tokens.LINK), QIcon.Mode.Normal, QIcon.State.On)
    return result
