"""Activity logs and audit trail page."""

from __future__ import annotations

import csv
import json

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.provisioning_job import ActivityLogEntry
from ui.widgets.cards import StatusBadge


class LogsPage(QWidget):
    """Displays searchable, filterable administrative activity logs with CSV export."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._logs: list[ActivityLogEntry] = []
        self._filtered: list[ActivityLogEntry] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        header = QLabel("Activity Logs")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search action, actor, or entity...")
        self.search_input.textChanged.connect(self._apply_filters)

        self.severity_filter = QComboBox()
        self.severity_filter.addItems(["All", "info", "warning", "error"])
        self.severity_filter.currentTextChanged.connect(self._apply_filters)

        export_btn = QPushButton("Export CSV")
        export_btn.clicked.connect(self._export_csv)

        toolbar.addWidget(self.search_input, 2)
        toolbar.addWidget(self.severity_filter, 1)
        toolbar.addWidget(export_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Timestamp", "Severity", "Actor", "Action", "Entity", "Details"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        root.addWidget(self.table, 1)

    def set_logs(self, logs: list[ActivityLogEntry]) -> None:
        self._logs = list(logs)
        self._apply_filters()

    def _apply_filters(self) -> None:
        q = self.search_input.text().strip().lower()
        sev = self.severity_filter.currentText().strip().lower()
        self._filtered = [
            e
            for e in self._logs
            if (sev == "all" or e.severity.lower() == sev)
            and (
                not q
                or q in e.action.lower()
                or q in (e.actor_email or "").lower()
                or q in e.entity_type.lower()
                or q in (e.entity_id or "").lower()
            )
        ]
        self.table.setRowCount(len(self._filtered))
        for row_idx, e in enumerate(self._filtered):
            ts = e.created_at.strftime("%Y-%m-%d %H:%M:%S") if e.created_at else "—"
            self.table.setItem(row_idx, 0, QTableWidgetItem(ts))
            self.table.setCellWidget(row_idx, 1, StatusBadge(e.severity.upper(), e.severity))
            self.table.setItem(row_idx, 2, QTableWidgetItem(e.actor_email or e.actor_role or "system"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(e.action))
            self.table.setItem(row_idx, 4, QTableWidgetItem(f"{e.entity_type}:{e.entity_id or ''}"))
            self.table.setItem(row_idx, 5, QTableWidgetItem(json.dumps(e.details)))

    def _export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Activity Logs", "dockvit_logs.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as fp:
            writer = csv.writer(fp)
            writer.writerow(["timestamp", "severity", "actor", "action", "entity_type", "entity_id", "details"])
            for e in self._filtered:
                writer.writerow([
                    e.created_at.isoformat() if e.created_at else "",
                    e.severity,
                    e.actor_email or e.actor_role or "system",
                    e.action,
                    e.entity_type,
                    e.entity_id or "",
                    json.dumps(e.details),
                ])
