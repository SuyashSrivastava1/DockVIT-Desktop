"""Page scaffold: consistent header, margins, scrolling, and search field."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from dockvit.desktop.widgets.cards import make_label
from dockvit.desktop.widgets.icons import icon


class Page(QWidget):
    """Base page. Add content to `body`; put page-level controls in `actions`."""

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(24, 20, 24, 14)
        header.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.subtitle_label = make_label(subtitle, "PageSubtitle")
        titles.addWidget(make_label(title, "PageTitle"))
        titles.addWidget(self.subtitle_label)
        header.addLayout(titles)
        header.addStretch()
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        header.addLayout(self.actions)
        outer.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("PageBody")
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(24, 2, 24, 24)
        self.body.setSpacing(16)
        scroll.setWidget(content)
        scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(scroll, 1)

    def add_row(self, *widgets: QWidget, stretch: tuple[int, ...] | None = None) -> QHBoxLayout:
        """Add widgets side by side, equal width unless `stretch` is given."""
        row = QHBoxLayout()
        row.setSpacing(12)
        for i, widget in enumerate(widgets):
            row.addWidget(widget, stretch[i] if stretch else 1)
        self.body.addLayout(row)
        return row


def make_search_field(placeholder: str) -> QLineEdit:
    field = QLineEdit()
    field.setPlaceholderText(placeholder)
    field.setClearButtonEnabled(True)
    field.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
    return field
