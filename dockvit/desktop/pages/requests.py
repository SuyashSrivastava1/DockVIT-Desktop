"""Employee container requests management page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from dockvit.desktop.formatting import format_date, format_datetime, humanize
from dockvit.desktop.statistics import count_requests
from dockvit.desktop.widgets.buttons import SegmentedControl, make_button, make_cell_actions
from dockvit.desktop.widgets.data_table import Cell, Column, DataTable, TableFooter
from dockvit.desktop.widgets.dialogs import RejectRequestDialog, RequestDetailDialog
from dockvit.desktop.widgets.page import Page, make_search_field
from dockvit.models.request import ContainerRequest, RequestStatus


class RequestsPage(Page):
    """Displays employee requests with search, status filter, sorting, paging, and actions."""

    allocate_requested = Signal(object)  # ContainerRequest
    reject_requested = Signal(str, str)  # request_id, admin_notes

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Requests", "Container requests submitted by employees.", parent)
        self._requests: list[ContainerRequest] = []

        self.search_input = make_search_field("Search by employee ID, name, email, or purpose")
        self.search_input.textChanged.connect(lambda _text: self._apply_filters(reset_page=True))
        self.status_filter = SegmentedControl(
            [("all", "All"), *((status.value, humanize(status.value)) for status in RequestStatus)]
        )
        self.status_filter.changed.connect(lambda _key: self._apply_filters(reset_page=True))
        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)
        toolbar.addWidget(self.status_filter)
        toolbar.addWidget(self.search_input, 1)
        self.body.addLayout(toolbar)

        self.table = DataTable(
            [
                Column("Employee", sort_key=lambda r: r.full_name.lower()),
                Column("ID", 68, sort_key=lambda r: r.employee_id),
                Column("Memory", 78),
                Column("Storage", 78),
                Column("GPU", 150),
                Column("Period", 116, sort_key=lambda r: r.start_date),
                Column("Status", 110, sort_key=lambda r: r.status.value),
                Column("Actions", 220),
            ],
            self._render_row,
            empty_text="No requests match these filters.",
            row_height=54,
            page_size=15,
        )
        self.table.row_activated.connect(self._show_details)
        self.table.setMinimumHeight(260)
        self.body.addWidget(self.table, 1)
        self.body.addWidget(TableFooter(self.table))
        self._apply_filters()

    def set_requests(self, requests: list[ContainerRequest]) -> None:
        """Replace the data while keeping the administrator's page, sorting, and filters."""
        self._requests = list(requests)
        self._apply_filters()

    def show_unavailable(self, reason: str) -> None:
        self.status_filter.clear_counts()
        self.table.set_empty_text(f"{reason}. Employee requests are synced from Supabase.")

    def _apply_filters(self, reset_page: bool = False) -> None:
        query = self.search_input.text().strip().lower()
        matching = [
            r
            for r in self._requests
            if not query
            or any(
                query in value.lower()
                for value in (r.employee_id, r.full_name, r.institutional_email, r.purpose_of_usage)
            )
        ]
        counts = count_requests(matching)
        self.status_filter.set_counts(
            {"all": len(matching), **{status.value: counts[status.value] for status in RequestStatus}}
        )
        status = self.status_filter.current()
        self.table.set_rows(
            [r for r in matching if status == "all" or r.status.value == status], reset_page=reset_page
        )

    def _render_row(self, req: ContainerRequest) -> list[Cell | QWidget]:
        details = make_button("Details", compact=True)
        details.clicked.connect(lambda: self._show_details(req))
        buttons = [details]
        if req.status == RequestStatus.PENDING:
            allocate = make_button("Allocate", "primary", compact=True)
            allocate.clicked.connect(lambda: self.allocate_requested.emit(req))
            reject = make_button("Reject", compact=True)
            reject.clicked.connect(lambda: self._on_reject(req))
            buttons = [allocate, reject, details]
        return [
            Cell(
                req.full_name,
                secondary=req.institutional_email,
                tooltip=f"{req.purpose_of_usage} (submitted {format_datetime(req.created_at)})",
            ),
            Cell(req.employee_id),
            Cell(req.ram_required),
            Cell(req.storage_required),
            Cell(req.gpu_performance_required, tooltip=req.gpu_performance_required),
            Cell(format_date(req.start_date), secondary=f"to {format_date(req.end_date)}"),
            Cell(humanize(req.status.value), tone=req.status.value, tooltip=req.admin_notes),
            make_cell_actions(*buttons),
        ]

    def _show_details(self, req: ContainerRequest) -> None:
        RequestDetailDialog(req, self).exec()

    def _on_reject(self, req: ContainerRequest) -> None:
        dialog = RejectRequestDialog(req, self)
        if dialog.exec():
            self.reject_requested.emit(req.id, dialog.notes())
