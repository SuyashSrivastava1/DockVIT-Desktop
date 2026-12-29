"""Confirmation, inspection, logs, and request detail dialogs."""

from __future__ import annotations

import json

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from models.container import ContainerInfo
from models.request import ContainerRequest


class ConfirmActionDialog(QDialog):
    """Explicit confirmation dialog for destructive or privileged operations."""

    def __init__(
        self,
        title: str,
        message: str,
        confirm_label: str = "Confirm",
        danger: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        lbl = QLabel(message)
        lbl.setWordWrap(True)
        layout.addWidget(lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText(confirm_label)
        if danger:
            ok_btn.setObjectName("DangerButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class ContainerLogsDialog(QDialog):
    """Displays recent container logs."""

    def __init__(self, container_name: str, logs: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Container Logs — {container_name}")
        self.resize(780, 520)
        layout = QVBoxLayout(self)
        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText(logs or "(No log output)")
        layout.addWidget(editor)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class ContainerInspectDialog(QDialog):
    """Displays structured container inspection details."""

    def __init__(self, info: ContainerInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Inspect Container — {info.name}")
        self.resize(640, 480)
        layout = QVBoxLayout(self)
        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText(json.dumps(info.model_dump(mode="json"), indent=2))
        layout.addWidget(editor)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class RequestDetailDialog(QDialog):
    """Displays all 12 employee-submitted request fields."""

    def __init__(self, req: ContainerRequest, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Request Details — {req.employee_id} ({req.full_name})")
        self.resize(600, 500)
        layout = QVBoxLayout(self)
        lines = [
            f"Request ID: {req.id}",
            f"Status: {req.status.value.upper()}",
            f"Employee ID: {req.employee_id}",
            f"Full Name: {req.full_name}",
            f"Institutional Email: {req.institutional_email}",
            f"Mobile Number: {req.mobile_number}",
            f"From Date: {req.start_date}",
            f"To Date: {req.end_date}",
            f"RAM Required: {req.ram_required}",
            f"Storage Required: {req.storage_required}",
            f"GPU Performance Required: {req.gpu_performance_required}",
            f"Python Packages: {req.python_packages}",
            "",
            "Purpose of Usage:",
            req.purpose_of_usage,
            "",
            "Expected Outcome:",
            req.expected_outcome,
            "",
            f"Admin Notes: {req.admin_notes or '(none)'}",
        ]
        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText("\n".join(lines))
        layout.addWidget(editor)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)
