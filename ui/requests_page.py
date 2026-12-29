"""Employee container requests management page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.request import ContainerRequest, RequestStatus
from ui.widgets.cards import StatusBadge
from ui.widgets.dialogs import RequestDetailDialog


class RequestsPage(QWidget):
    """Displays employee requests with search, filter, pagination, and actions."""

    allocate_requested = Signal(object)  # ContainerRequest
    reject_requested = Signal(str, str)  # request_id, admin_notes

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._all_requests: list[ContainerRequest] = []
        self._filtered: list[ContainerRequest] = []
        self._page = 1
        self._page_size = 15

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        header = QLabel("Container Requests")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        # Toolbar
        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by Employee ID, Name, Email, or Purpose...")
        self.search_input.textChanged.connect(self._apply_filters)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All", "Pending", "Approved", "Rejected", "Cancelled"])
        self.status_filter.currentTextChanged.connect(self._apply_filters)

        toolbar.addWidget(self.search_input, 2)
        toolbar.addWidget(self.status_filter, 1)
        root.addLayout(toolbar)

        # Table
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            [
                "Emp ID",
                "Name",
                "Email",
                "RAM Req",
                "Storage",
                "GPU Req",
                "Dates",
                "Status",
                "Actions",
            ]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().setVisible(False)
        root.addWidget(self.table, 1)

        # Pagination
        pager = QHBoxLayout()
        self.page_label = QLabel("Page 1 of 1")
        self.prev_btn = QPushButton("Previous")
        self.next_btn = QPushButton("Next")
        self.prev_btn.clicked.connect(self._prev_page)
        self.next_btn.clicked.connect(self._next_page)
        pager.addStretch()
        pager.addWidget(self.prev_btn)
        pager.addWidget(self.page_label)
        pager.addWidget(self.next_btn)
        root.addLayout(pager)

    def set_requests(self, requests: list[ContainerRequest]) -> None:
        self._all_requests = list(requests)
        self._apply_filters()

    def _apply_filters(self) -> None:
        q = self.search_input.text().strip().lower()
        status_sel = self.status_filter.currentText().strip().lower()
        self._filtered = [
            r
            for r in self._all_requests
            if (status_sel == "all" or r.status.value == status_sel)
            and (
                not q
                or q in r.employee_id.lower()
                or q in r.full_name.lower()
                or q in r.institutional_email.lower()
                or q in r.purpose_of_usage.lower()
            )
        ]
        self._page = 1
        self._render_page()

    def _render_page(self) -> None:
        total = len(self._filtered)
        total_pages = max(1, (total + self._page_size - 1) // self._page_size)
        self._page = min(self._page, total_pages)
        start = (self._page - 1) * self._page_size
        page_rows = self._filtered[start : start + self._page_size]

        self.page_label.setText(f"Page {self._page} of {total_pages} ({total} total)")
        self.prev_btn.setEnabled(self._page > 1)
        self.next_btn.setEnabled(self._page < total_pages)

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(page_rows))
        for row_idx, req in enumerate(page_rows):
            self.table.setItem(row_idx, 0, QTableWidgetItem(req.employee_id))
            self.table.setItem(row_idx, 1, QTableWidgetItem(req.full_name))
            self.table.setItem(row_idx, 2, QTableWidgetItem(req.institutional_email))
            self.table.setItem(row_idx, 3, QTableWidgetItem(req.ram_required))
            self.table.setItem(row_idx, 4, QTableWidgetItem(req.storage_required))
            self.table.setItem(row_idx, 5, QTableWidgetItem(req.gpu_performance_required))
            self.table.setItem(row_idx, 6, QTableWidgetItem(f"{req.start_date} → {req.end_date}"))
            self.table.setCellWidget(row_idx, 7, StatusBadge(req.status.value.upper(), req.status.value))

            actions_w = QWidget()
            actions_l = QHBoxLayout(actions_w)
            actions_l.setContentsMargins(2, 2, 2, 2)
            actions_l.setSpacing(4)

            details_btn = QPushButton("Details")
            details_btn.clicked.connect(lambda _=False, r=req: RequestDetailDialog(r, self).exec())
            actions_l.addWidget(details_btn)

            if req.status == RequestStatus.PENDING:
                alloc_btn = QPushButton("Allocate")
                alloc_btn.setObjectName("PrimaryButton")
                alloc_btn.clicked.connect(lambda _=False, r=req: self.allocate_requested.emit(r))
                reject_btn = QPushButton("Reject")
                reject_btn.setObjectName("DangerButton")
                reject_btn.clicked.connect(lambda _=False, r=req: self._on_reject(r))
                actions_l.addWidget(alloc_btn)
                actions_l.addWidget(reject_btn)

            self.table.setCellWidget(row_idx, 8, actions_w)
        self.table.setSortingEnabled(True)

    def _on_reject(self, req: ContainerRequest) -> None:
        notes, ok = QInputDialog.getText(
            self,
            "Reject Request",
            f"Enter administrative notes for rejecting {req.employee_id} ({req.full_name}):",
        )
        if ok:
            self.reject_requested.emit(req.id, notes)

    def _prev_page(self) -> None:
        if self._page > 1:
            self._page -= 1
            self._render_page()

    def _next_page(self) -> None:
        self._page += 1
        self._render_page()
