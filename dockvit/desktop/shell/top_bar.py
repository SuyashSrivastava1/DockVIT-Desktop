"""Top bar: service connectivity on the left, data freshness and refresh on the right."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QWidget

from dockvit.desktop.widgets.buttons import make_button
from dockvit.desktop.widgets.cards import StatusBadge, make_label
from dockvit.desktop.widgets.icons import icon


class TopBar(QFrame):
    """Connectivity summary shown above every page."""

    refresh_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TopBar")
        self.setFixedHeight(54)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(8)
        self.agent_badge = StatusBadge("Agent: checking")
        self.docker_badge = StatusBadge("Docker: checking")
        self.supabase_badge = StatusBadge("Supabase: checking")
        for badge in (self.agent_badge, self.docker_badge, self.supabase_badge):
            layout.addWidget(badge)
        layout.addStretch()
        self.freshness_label = make_label("", "Caption")
        self.refresh_button = make_button(" Refresh")
        self.refresh_button.setIcon(icon("refresh"))
        self.refresh_button.setIconSize(QSize(15, 15))
        self.refresh_button.setToolTip("F5")
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        layout.addWidget(self.freshness_label)
        layout.addSpacing(4)
        layout.addWidget(self.refresh_button)

    @staticmethod
    def set_connected(badge: StatusBadge, name: str, connected: bool) -> None:
        badge.set_status(f"{name}: {'connected' if connected else 'offline'}", "ok" if connected else "error")

    def show_updated(self) -> None:
        self.freshness_label.setText(f"Updated {datetime.now():%H:%M:%S}")

    def show_refreshing(self) -> None:
        self.freshness_label.setText("Refreshing…")

    def show_failed(self) -> None:
        self.freshness_label.setText(f"Refresh failed at {datetime.now():%H:%M:%S}")
