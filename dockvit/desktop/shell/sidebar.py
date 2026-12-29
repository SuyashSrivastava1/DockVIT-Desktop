"""Sidebar navigation."""

from __future__ import annotations

from enum import IntEnum

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from dockvit import __version__
from dockvit.desktop.theme import ICONS_DIR
from dockvit.desktop.widgets.cards import make_label
from dockvit.desktop.widgets.icons import icon


class PageId(IntEnum):
    """Pages in navigation order; values are indexes in the main window's page stack."""

    DASHBOARD = 0
    REQUESTS = 1
    ALLOCATIONS = 2
    CONTAINERS = 3
    GPU = 4
    SYSTEM = 5
    LOGS = 6
    SETTINGS = 7


_NAVIGATION: list[tuple[str, list[tuple[PageId, str, str]]]] = [
    ("Overview", [(PageId.DASHBOARD, "Dashboard", "dashboard")]),
    (
        "Workloads",
        [
            (PageId.REQUESTS, "Requests", "requests"),
            (PageId.ALLOCATIONS, "Allocations", "allocations"),
            (PageId.CONTAINERS, "Containers", "containers"),
        ],
    ),
    ("Monitoring", [(PageId.GPU, "GPUs", "gpu"), (PageId.SYSTEM, "System", "system")]),
    (
        "Administration",
        [(PageId.LOGS, "Activity log", "logs"), (PageId.SETTINGS, "Settings", "settings")],
    ),
]


class NavButton(QPushButton):
    """Navigation entry with an optional attention count."""

    def __init__(self, text: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(f"  {text}", parent)
        self.setObjectName("NavButton")
        self.setCheckable(True)
        self.setIcon(icon(icon_name))
        self.setIconSize(QSize(18, 18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.addStretch()
        self._count = make_label(role="NavCount")
        self._count.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._count.hide()
        layout.addWidget(self._count, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_count(self, count: int) -> None:
        self._count.setText(str(count))
        self._count.setVisible(count > 0)


class Sidebar(QFrame):
    """Brand block and grouped navigation."""

    page_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(216)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 14)
        layout.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(QIcon(str(ICONS_DIR / "dockvit.svg")).pixmap(QSize(32, 32), 2.0))
        logo.setFixedSize(32, 32)
        logo.setScaledContents(True)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(make_label("DockVIT", "BrandName"))
        names.addWidget(make_label("H100 server control", "BrandCaption"))
        brand.addWidget(logo)
        brand.addLayout(names)
        brand.addStretch()
        layout.addLayout(brand)
        layout.addSpacing(8)

        self._group = QButtonGroup(self)
        self.buttons: list[QPushButton] = []
        for group_title, entries in _NAVIGATION:
            layout.addWidget(make_label(group_title, "NavGroup"))
            for page, text, icon_name in entries:
                button = NavButton(text, icon_name)
                button.setToolTip(f"Ctrl+{page + 1}")
                button.clicked.connect(lambda _=False, p=page: self.page_selected.emit(int(p)))
                self._group.addButton(button)
                self.buttons.append(button)
                layout.addWidget(button)
        layout.addStretch()
        version = make_label(f"Version {__version__}", "BrandCaption")
        version.setContentsMargins(10, 0, 0, 0)
        layout.addWidget(version)

    def set_active(self, index: int) -> None:
        self.buttons[index].setChecked(True)

    def set_count(self, page: PageId, count: int) -> None:
        button = self.buttons[page]
        assert isinstance(button, NavButton)
        button.set_count(count)
