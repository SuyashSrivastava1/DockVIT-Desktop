"""Activity log and audit trail page."""

from __future__ import annotations

import csv
import json

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QWidget

from dockvit.desktop.formatting import format_datetime, format_details, humanize
from dockvit.desktop.statistics import count_log_severities
from dockvit.desktop.widgets.buttons import SegmentedControl, make_button
from dockvit.desktop.widgets.data_table import Cell, Column, DataTable, TableFooter
from dockvit.desktop.widgets.dialogs import LogEntryDialog
from dockvit.desktop.widgets.page import Page, make_search_field
from dockvit.models.provisioning_job import ActivityLogEntry

_SEVERITIES = ("info", "warning", "error")


def _actor(entry: ActivityLogEntry) -> str:
    return entry.actor_email or entry.actor_role or "system"


class LogsPage(Page):
    """Displays searchable, filterable administrative activity with CSV export."""

    export_finished = Signal(str, str)  # message, toast level

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Activity log", "Who did what, and when. Double-click an entry for its details.", parent)
        self._logs: list[ActivityLogEntry] = []
        self._filtered: list[ActivityLogEntry] = []

        self.export_button = make_button("Export CSV")
        self.export_button.clicked.connect(self._choose_export_path)
        self.actions.addWidget(self.export_button)

        self.search_input = make_search_field("Search by action, actor, or entity")
        self.search_input.textChanged.connect(lambda _text: self._apply_filters(reset_page=True))
        self.severity_filter = SegmentedControl([("all", "All"), *((s, humanize(s)) for s in _SEVERITIES)])
        self.severity_filter.changed.connect(lambda _key: self._apply_filters(reset_page=True))
        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)
        toolbar.addWidget(self.severity_filter)
        toolbar.addWidget(self.search_input, 1)
        self.body.addLayout(toolbar)

        self.table = DataTable(
            [
                Column("Time", 150, sort_key=lambda e: e.created_at),
                Column("Severity", 108, sort_key=lambda e: e.severity),
                Column("Action", 190, sort_key=lambda e: e.action),
                Column("Actor", 190, sort_key=_actor),
                Column("Entity", 170, sort_key=lambda e: e.entity_type),
                Column("Details"),
            ],
            self._render_row,
            empty_text="No activity matches these filters.",
            row_height=50,
            page_size=25,
        )
        self.table.row_activated.connect(lambda entry: LogEntryDialog(entry, self).exec())
        self.table.setMinimumHeight(260)
        self.body.addWidget(self.table, 1)
        self.body.addWidget(TableFooter(self.table))
        self._apply_filters()

    def set_logs(self, logs: list[ActivityLogEntry]) -> None:
        self._logs = list(logs)
        self._apply_filters()

    def show_unavailable(self, reason: str) -> None:
        self.severity_filter.clear_counts()
        self.table.set_empty_text(f"{reason}. The activity log is synced from Supabase.")

    @staticmethod
    def _render_row(entry: ActivityLogEntry) -> list[Cell]:
        details = format_details(entry.details)
        return [
            Cell(format_datetime(entry.created_at)),
            Cell(humanize(entry.severity), tone=entry.severity),
            Cell(humanize(entry.action)),
            Cell(_actor(entry)),
            Cell(humanize(entry.entity_type), secondary=entry.entity_id or ""),
            Cell(details, tooltip=details),
        ]

    def _apply_filters(self, reset_page: bool = False) -> None:
        query = self.search_input.text().strip().lower()
        matching = [
            e
            for e in self._logs
            if not query
            or any(
                query in value.lower()
                for value in (
                    e.action,
                    humanize(e.action),
                    _actor(e),
                    e.entity_type,
                    humanize(e.entity_type),
                    e.entity_id or "",
                )
            )
        ]
        counts = count_log_severities(matching)
        self.severity_filter.set_counts({"all": len(matching), **{s: counts[s] for s in _SEVERITIES}})
        severity = self.severity_filter.current()
        self._filtered = [e for e in matching if severity == "all" or e.severity.lower() == severity]
        self.export_button.setEnabled(bool(self._filtered))
        self.table.set_rows(self._filtered, reset_page=reset_page)

    def _choose_export_path(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export activity log", "dockvit_activity.csv", "CSV (*.csv)")
        if path:
            self.export_csv(path)

    def export_csv(self, path: str) -> None:
        """Write every entry matching the current filters, not only the visible page."""
        try:
            with open(path, "w", newline="", encoding="utf-8") as fp:
                writer = csv.writer(fp)
                writer.writerow(["timestamp", "severity", "actor", "action", "entity_type", "entity_id", "details"])
                for e in self._filtered:
                    writer.writerow(
                        [
                            e.created_at.isoformat() if e.created_at else "",
                            e.severity,
                            _actor(e),
                            e.action,
                            e.entity_type,
                            e.entity_id or "",
                            json.dumps(e.details),
                        ]
                    )
        except OSError as exc:
            self.export_finished.emit(f"Could not export the activity log: {exc}", "error")
            return
        count = len(self._filtered)
        self.export_finished.emit(f"Exported {count} {'entry' if count == 1 else 'entries'}.", "success")
