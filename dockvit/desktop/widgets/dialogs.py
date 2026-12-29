"""Confirmation, rejection, inspection, and log dialogs."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QPlainTextEdit,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from dockvit.desktop.formatting import (
    format_cores,
    format_date,
    format_datetime,
    format_gpu,
    format_mb,
    format_memory_spec,
    format_relative_days,
    humanize,
)
from dockvit.desktop.widgets.buttons import make_button
from dockvit.desktop.widgets.cards import KeyValueGrid, StatusBadge, make_label
from dockvit.models.container import ContainerInfo
from dockvit.models.provisioning_job import ActivityLogEntry
from dockvit.models.request import ContainerRequest


class _BaseDialog(QDialog):
    """Dialog with consistent margins, a heading, and a right-aligned button row."""

    def __init__(self, title: str, heading: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(24, 20, 24, 20)
        self.body.setSpacing(14)
        self.heading_row = QHBoxLayout()
        self.heading_row.addWidget(make_label(heading, "PageTitle"))
        self.heading_row.addStretch()
        self.body.addLayout(self.heading_row)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(8)
        self.buttons.addStretch()

    def _finish(self) -> None:
        self.body.addLayout(self.buttons)

    def _add_close_button(self) -> None:
        close = make_button("Close")
        close.clicked.connect(self.accept)
        close.setDefault(True)
        self.buttons.addWidget(close)


def _code_view(text: str) -> QPlainTextEdit:
    view = QPlainTextEdit(text)
    view.setObjectName("CodeView")
    view.setReadOnly(True)
    view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    return view


def _scrollable(*widgets: QWidget) -> QScrollArea:
    content = QWidget()
    content.setObjectName("PageBody")
    layout = QVBoxLayout(content)
    layout.setContentsMargins(0, 8, 10, 8)
    layout.setSpacing(10)
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch()
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(content)
    return area


def _grid(items: list[tuple[str, str]]) -> KeyValueGrid:
    grid = KeyValueGrid(label_width=150)
    grid.set_items(items)
    return grid


class ConfirmActionDialog(_BaseDialog):
    """Explicit confirmation for destructive or disruptive operations; Cancel is the default."""

    def __init__(
        self,
        title: str,
        message: str,
        confirm_label: str = "Confirm",
        danger: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, title, parent)
        self.setFixedWidth(440)
        self.body.addWidget(make_label(message, wrap=True))
        cancel = make_button("Cancel")
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        confirm = make_button(confirm_label, "danger" if danger else "primary")
        confirm.setAutoDefault(False)
        confirm.clicked.connect(self.accept)
        self.buttons.addWidget(cancel)
        self.buttons.addWidget(confirm)
        self._finish()
        cancel.setFocus()


class RejectRequestDialog(_BaseDialog):
    """Collects the administrative notes stored with a rejection."""

    def __init__(self, request: ContainerRequest, parent: QWidget | None = None) -> None:
        super().__init__("Reject request", "Reject request", parent)
        self.setFixedWidth(480)
        self.body.addWidget(make_label(f"{request.full_name} ({request.employee_id})", "FieldLabel"))
        self.notes_input = QPlainTextEdit()
        self.notes_input.setPlaceholderText("Reason for rejecting (optional)")
        self.notes_input.setTabChangesFocus(True)
        self.notes_input.setFixedHeight(96)
        self.body.addWidget(self.notes_input)
        cancel = make_button("Cancel")
        cancel.clicked.connect(self.reject)
        confirm = make_button("Reject request", "danger")
        confirm.clicked.connect(self.accept)
        self.buttons.addWidget(cancel)
        self.buttons.addWidget(confirm)
        self._finish()
        self.notes_input.setFocus()

    def notes(self) -> str:
        return self.notes_input.toPlainText().strip()


class ContainerLogsDialog(_BaseDialog):
    """Displays recent container logs, scrolled to the newest line."""

    def __init__(self, container_name: str, logs: str, parent: QWidget | None = None) -> None:
        super().__init__(f"Container logs: {container_name}", f"Logs for {container_name}", parent)
        self.resize(860, 560)
        view = _code_view(logs or "This container has not logged anything.")
        self.body.addWidget(view, 1)
        copy = make_button("Copy all")
        copy.setEnabled(bool(logs))
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(logs))
        self.buttons.addWidget(copy)
        self._add_close_button()
        self._finish()
        view.verticalScrollBar().setValue(view.verticalScrollBar().maximum())


class ContainerInspectDialog(_BaseDialog):
    """Structured container details, with the raw record on a second tab."""

    def __init__(self, info: ContainerInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Container {info.name}", f"Container {info.name}", parent)
        self.resize(640, 640)
        self.heading_row.addWidget(StatusBadge(humanize(info.status), info.status))
        expiry = format_date(info.end_date)
        if info.days_until_expiry is not None:
            expiry += f" ({format_relative_days(info.days_until_expiry)})"
        cpu_usage = f"{info.cpu_usage_percent:.1f}%" if info.cpu_usage_percent is not None else ""
        overview = _scrollable(
            make_label("Identity", "SectionTitle"),
            _grid(
                [
                    ("Docker ID", info.docker_id),
                    ("Image", info.image),
                    ("Request ID", info.request_id or ""),
                    ("Created", format_datetime(info.created_at)),
                    ("Expires", expiry),
                ]
            ),
            make_label("Allocation", "SectionTitle"),
            _grid(
                [
                    ("CPU limit", format_cores(info.cpu_cores)),
                    ("Memory limit", format_memory_spec(info.memory_limit)),
                    ("Shared memory", format_memory_spec(info.shm_size)),
                    ("GPU", format_gpu(info.gpu_assignment)),
                ]
            ),
            make_label("Live usage", "SectionTitle"),
            _grid([("CPU", cpu_usage), ("Memory", format_mb(info.memory_usage_mb))]),
            make_label("Access and storage", "SectionTitle"),
            _grid(
                [
                    ("SSH port", str(info.ssh_port or "")),
                    ("Volumes", "\n".join(info.volumes)),
                    ("Labels", "\n".join(f"{k} = {v}" for k, v in info.labels.items())),
                ]
            ),
        )
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.addTab(overview, "Overview")
        tabs.addTab(_code_view(json.dumps(info.model_dump(mode="json"), indent=2)), "Raw JSON")
        self.body.addWidget(tabs, 1)
        self._add_close_button()
        self._finish()


class RequestDetailDialog(_BaseDialog):
    """Displays every employee-submitted field and the review outcome."""

    def __init__(self, req: ContainerRequest, parent: QWidget | None = None) -> None:
        super().__init__(f"Request from {req.full_name}", req.full_name, parent)
        self.resize(640, 680)
        self.heading_row.addWidget(StatusBadge(humanize(req.status.value), req.status.value))
        days = (req.end_date - req.start_date).days
        self.body.addWidget(
            _scrollable(
                make_label("Requester", "SectionTitle"),
                _grid(
                    [
                        ("Employee ID", req.employee_id),
                        ("Email", req.institutional_email),
                        ("Mobile", req.mobile_number),
                    ]
                ),
                make_label("Requested resources", "SectionTitle"),
                _grid(
                    [
                        ("Memory", req.ram_required),
                        ("Storage", req.storage_required),
                        ("GPU performance", req.gpu_performance_required),
                        ("Python packages", req.python_packages),
                        ("Period", f"{format_date(req.start_date)} to {format_date(req.end_date)} ({days} days)"),
                    ]
                ),
                make_label("Justification", "SectionTitle"),
                _grid([("Purpose", req.purpose_of_usage), ("Expected outcome", req.expected_outcome)]),
                make_label("Review", "SectionTitle"),
                _grid(
                    [
                        ("Request ID", req.id),
                        ("Submitted", format_datetime(req.created_at)),
                        ("Reviewed", format_datetime(req.reviewed_at)),
                        ("Admin notes", req.admin_notes),
                    ]
                ),
            ),
            1,
        )
        self._add_close_button()
        self._finish()


class LogEntryDialog(_BaseDialog):
    """Displays one activity log entry with its full structured details."""

    def __init__(self, entry: ActivityLogEntry, parent: QWidget | None = None) -> None:
        super().__init__("Activity log entry", humanize(entry.action), parent)
        self.resize(560, 460)
        self.heading_row.addWidget(StatusBadge(humanize(entry.severity), entry.severity))
        self.body.addWidget(
            _grid(
                [
                    ("Time", format_datetime(entry.created_at)),
                    ("Actor", entry.actor_email or entry.actor_role or "system"),
                    ("Entity", f"{humanize(entry.entity_type)} {entry.entity_id or ''}".strip()),
                ]
            )
        )
        self.body.addWidget(make_label("Details", "SectionTitle"))
        self.body.addWidget(_code_view(json.dumps(entry.details, indent=2, default=str)), 1)
        self._add_close_button()
        self._finish()
