"""Resource allocation, direct local container creation, and provisioning queue page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.container import ContainerInfo
from models.provisioning_job import ProvisioningJob
from models.request import ContainerRequest, RequestStatus
from ui.widgets.cards import StatusBadge
from utils.validation import ProvisioningConfig


class AllocationsPage(QWidget):
    """Allows approving pending Supabase requests OR directly provisioning a local container."""

    approve_submitted = Signal(str, str, int, str, str, str, str)
    # (request_id, employee_id, cpu_cores, ram, shm, gpu_id, admin_notes)
    direct_provision_submitted = Signal(str, int, str, str, str)
    # (employee_id, cpu_cores, ram, shm, gpu_id)

    def __init__(self, max_cpu_cores: int = 128, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pending_requests: list[ContainerRequest] = []
        self._containers: list[ContainerInfo] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        header = QLabel("Resource Allocations & Provisioning")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        # Left: Mode selector (Pending Request vs Direct Local Container)
        req_card = QFrame()
        req_card.setObjectName("Card")
        req_layout = QVBoxLayout(req_card)
        req_layout.setContentsMargins(16, 14, 16, 14)
        req_layout.setSpacing(8)

        req_title = QLabel("1. Provisioning Source")
        req_title.setObjectName("SectionHeader")
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Pending Request (Supabase)", "request")
        self.mode_combo.addItem("Direct Local Container (Manual)", "direct")
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)

        self.req_combo = QComboBox()
        self.req_combo.currentIndexChanged.connect(self._on_request_selected)
        self.req_summary = QLabel("No pending requests.")
        self.req_summary.setWordWrap(True)
        self.req_summary.setStyleSheet("color: #9CA3AF;")

        self.manual_emp_label = QLabel("Employee ID / SSH Port (1024–65535):")
        self.manual_emp_input = QLineEdit()
        self.manual_emp_input.setPlaceholderText("e.g. 53661")
        self.manual_emp_input.textChanged.connect(self._update_preview)
        self.manual_hint = QLabel(
            "Creates a Docker container directly on this machine via the local Agent "
            "using the professor's provisioning script (no Supabase request required)."
        )
        self.manual_hint.setWordWrap(True)
        self.manual_hint.setStyleSheet("color: #9CA3AF; font-size: 12px;")

        req_layout.addWidget(req_title)
        req_layout.addWidget(self.mode_combo)
        req_layout.addWidget(self.req_combo)
        req_layout.addWidget(self.req_summary)
        req_layout.addWidget(self.manual_emp_label)
        req_layout.addWidget(self.manual_emp_input)
        req_layout.addWidget(self.manual_hint)
        req_layout.addStretch()
        top_row.addWidget(req_card, 1)

        # Right: Admin-controlled allocation form
        form_card = QFrame()
        form_card.setObjectName("Card")
        form_outer = QVBoxLayout(form_card)
        form_outer.setContentsMargins(16, 14, 16, 14)
        form_title = QLabel("2. Configure Container Resources")
        form_title.setObjectName("SectionHeader")
        form_outer.addWidget(form_title)

        form = QFormLayout()
        self.cpu_spin = QSpinBox()
        self.cpu_spin.setRange(1, max_cpu_cores)
        self.cpu_spin.setValue(32)
        self.cpu_spin.valueChanged.connect(self._update_preview)

        self.ram_input = QLineEdit("128g")
        self.ram_input.textChanged.connect(self._update_preview)

        self.shm_input = QLineEdit("2g")
        self.shm_input.textChanged.connect(self._update_preview)

        self.gpu_combo = QComboBox()
        self.gpu_combo.addItem("GPU 0", "0")
        self.gpu_combo.addItem("GPU 1", "1")
        self.gpu_combo.currentIndexChanged.connect(self._update_preview)

        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText("Optional administrative notes...")

        form.addRow("CPU Cores:", self.cpu_spin)
        form.addRow("RAM Limit (e.g. 128g):", self.ram_input)
        form.addRow("SHM Size (e.g. 2g):", self.shm_input)
        form.addRow("GPU Assignment:", self.gpu_combo)
        form.addRow("Admin Notes:", self.notes_input)
        form_outer.addLayout(form)

        self.preview_label = QLabel("Batch Line Preview: —")
        self.preview_label.setStyleSheet("color: #93C5FD; font-family: monospace; padding: 4px 0;")
        self.validation_label = QLabel("")
        self.validation_label.setStyleSheet("color: #FCA5A5; font-size: 12px;")
        self.approve_btn = QPushButton("Approve & Queue Provisioning")
        self.approve_btn.setObjectName("PrimaryButton")
        self.approve_btn.clicked.connect(self._on_submit)

        form_outer.addWidget(self.preview_label)
        form_outer.addWidget(self.validation_label)
        form_outer.addWidget(self.approve_btn)
        top_row.addWidget(form_card, 1)

        root.addLayout(top_row)

        # Bottom: Provisioning Jobs table
        jobs_lbl = QLabel("Provisioning Jobs Queue")
        jobs_lbl.setObjectName("SectionHeader")
        root.addWidget(jobs_lbl)

        self.jobs_table = QTableWidget(0, 6)
        self.jobs_table.setHorizontalHeaderLabels(
            ["Job ID", "Container", "Type", "Status", "Outcome", "Error / Details"]
        )
        self.jobs_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.jobs_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.jobs_table.verticalHeader().setVisible(False)
        root.addWidget(self.jobs_table, 1)

        self._on_mode_changed()

    def is_direct_mode(self) -> bool:
        return self.mode_combo.currentData() == "direct"

    def set_direct_mode(self, enabled: bool) -> None:
        idx = self.mode_combo.findData("direct" if enabled else "request")
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)

    def _on_mode_changed(self) -> None:
        direct = self.is_direct_mode()
        self.req_combo.setVisible(not direct)
        self.req_summary.setVisible(not direct)
        self.manual_emp_label.setVisible(direct)
        self.manual_emp_input.setVisible(direct)
        self.manual_hint.setVisible(direct)
        self.notes_input.setEnabled(not direct)
        self.approve_btn.setText("Create Container Locally" if direct else "Approve & Queue Provisioning")
        self._update_preview()

    def set_data(
        self,
        requests: list[ContainerRequest],
        jobs: list[ProvisioningJob],
        containers: list[ContainerInfo],
    ) -> None:
        self._containers = list(containers)
        self._pending_requests = [r for r in requests if r.status == RequestStatus.PENDING]

        current_id = self.req_combo.currentData()
        self.req_combo.blockSignals(True)
        self.req_combo.clear()
        for r in self._pending_requests:
            self.req_combo.addItem(f"{r.employee_id} — {r.full_name}", r.id)
        if current_id:
            idx = self.req_combo.findData(current_id)
            if idx >= 0:
                self.req_combo.setCurrentIndex(idx)
        self.req_combo.blockSignals(False)
        self._on_request_selected()

        # Informational co-located container counts; manual co-allocation on same GPU is always permitted
        g0_count = sum(1 for c in self._containers if c.gpu_assignment == "0")
        g1_count = sum(1 for c in self._containers if c.gpu_assignment == "1")
        self.gpu_combo.setItemText(0, f"GPU 0 ({g0_count} containers assigned)")
        self.gpu_combo.setItemText(1, f"GPU 1 ({g1_count} containers assigned)")

        self.jobs_table.setRowCount(len(jobs))
        for row_idx, job in enumerate(jobs):
            self.jobs_table.setItem(row_idx, 0, QTableWidgetItem(job.id[:12]))
            self.jobs_table.setItem(row_idx, 1, QTableWidgetItem(job.container_name))
            self.jobs_table.setItem(row_idx, 2, QTableWidgetItem(job.job_type.value))
            self.jobs_table.setCellWidget(
                row_idx, 3, StatusBadge(job.status.value, job.status.value)
            )
            self.jobs_table.setItem(row_idx, 4, QTableWidgetItem(job.outcome_state.value))
            self.jobs_table.setItem(row_idx, 5, QTableWidgetItem(job.error_message or "—"))

    def select_request(self, req: ContainerRequest) -> None:
        self.set_direct_mode(False)
        idx = self.req_combo.findData(req.id)
        if idx >= 0:
            self.req_combo.setCurrentIndex(idx)

    def _current_request(self) -> ContainerRequest | None:
        req_id = self.req_combo.currentData()
        return next((r for r in self._pending_requests if r.id == req_id), None)

    def _on_request_selected(self) -> None:
        req = self._current_request()
        if req is None:
            self.req_summary.setText(
                "No pending Supabase requests. Switch to 'Direct Local Container (Manual)' to create one locally."
            )
            self._update_preview()
            return
        self.req_summary.setText(
            f"Employee ID: {req.employee_id}\n"
            f"Name: {req.full_name} ({req.institutional_email})\n"
            f"Requested RAM: {req.ram_required} | Storage: {req.storage_required}\n"
            f"GPU Perf: {req.gpu_performance_required}\n"
            f"Duration: {req.start_date} → {req.end_date}\n"
            f"Purpose: {req.purpose_of_usage}"
        )
        self._update_preview()

    def _update_preview(self) -> None:
        if self.is_direct_mode():
            emp_id = self.manual_emp_input.text().strip()
        else:
            req = self._current_request()
            emp_id = req.employee_id if req is not None else ""

        if not emp_id:
            self.preview_label.setText("Batch Line Preview: —")
            self.validation_label.setText("")
            self.approve_btn.setEnabled(False)
            return

        try:
            cfg = ProvisioningConfig(
                employee_id=emp_id,
                cpu_cores=self.cpu_spin.value(),
                ram=self.ram_input.text(),
                shm=self.shm_input.text(),
                gpu_id=self.gpu_combo.currentData(),
            )
            self.preview_label.setText(f"Batch Line Preview: {cfg.to_batch_line()}")
            self.validation_label.setText("")
            self.approve_btn.setEnabled(True)
        except Exception as exc:
            self.preview_label.setText("Batch Line Preview: (invalid)")
            self.validation_label.setText(str(exc))
            self.approve_btn.setEnabled(False)

    def _on_submit(self) -> None:
        cpu = self.cpu_spin.value()
        ram = self.ram_input.text().strip().lower()
        shm = self.shm_input.text().strip().lower()
        gpu_id = str(self.gpu_combo.currentData())

        if self.is_direct_mode():
            emp_id = self.manual_emp_input.text().strip()
            if emp_id:
                self.direct_provision_submitted.emit(emp_id, cpu, ram, shm, gpu_id)
            return

        req = self._current_request()
        if req is None:
            return
        self.approve_submitted.emit(
            req.id,
            req.employee_id,
            cpu,
            ram,
            shm,
            gpu_id,
            self.notes_input.text().strip(),
        )
