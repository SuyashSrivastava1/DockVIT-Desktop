"""Application settings and local connection diagnostics page (no login required)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from utils.config import DockVITSettings


class SettingsPage(QWidget):
    """Displays and tests DockVIT local controller configuration."""

    test_agent_requested = Signal()
    test_supabase_requested = Signal()

    def __init__(self, settings: DockVITSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        header = QLabel("Settings & Diagnostics")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(16, 14, 16, 14)

        self.access_mode_input = QLineEdit("Local Machine Only (No Login Required)")
        self.access_mode_input.setReadOnly(True)
        self.supabase_url_input = QLineEdit(settings.supabase_url or "(Not configured — local Docker mode)")
        self.supabase_url_input.setReadOnly(True)
        self.controller_secret_status = QLineEdit(
            "Configured (masked)" if settings.controller_secret.strip() else "Not set"
        )
        self.controller_secret_status.setReadOnly(True)
        self.socket_input = QLineEdit(settings.agent_socket_path)
        self.socket_input.setReadOnly(True)
        self.lock_input = QLineEdit(str(settings.lock_file_path))
        self.lock_input.setReadOnly(True)
        self.image_input = QLineEdit(settings.docker_image)
        self.image_input.setReadOnly(True)
        self.volume_input = QLineEdit(settings.shared_volume)
        self.volume_input.setReadOnly(True)
        self.expiry_spin = QSpinBox()
        self.expiry_spin.setRange(1, 90)
        self.expiry_spin.setValue(settings.expiry_warning_days)
        self.expiry_spin.setReadOnly(True)

        form.addRow("Access Mode:", self.access_mode_input)
        form.addRow("Supabase URL:", self.supabase_url_input)
        form.addRow("Controller Secret:", self.controller_secret_status)
        form.addRow("Agent Unix Socket:", self.socket_input)
        form.addRow("Provisioning Lock File:", self.lock_input)
        form.addRow("Docker Image:", self.image_input)
        form.addRow("Shared Volume:", self.volume_input)
        form.addRow("Expiry Warning (days):", self.expiry_spin)
        root.addWidget(card)

        btn_row = QHBoxLayout()
        test_agent_btn = QPushButton("Test Agent IPC")
        test_agent_btn.clicked.connect(self.test_agent_requested.emit)
        test_sb_btn = QPushButton("Test Supabase")
        test_sb_btn.clicked.connect(self.test_supabase_requested.emit)

        btn_row.addWidget(test_agent_btn)
        btn_row.addWidget(test_sb_btn)
        btn_row.addStretch()
        root.addLayout(btn_row)
        root.addStretch()
