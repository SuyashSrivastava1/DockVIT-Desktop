"""Resource allocation, direct local container creation, and provisioning queue page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFormLayout, QLineEdit, QSpinBox, QWidget

from dockvit.core.validation import ProvisioningConfig
from dockvit.desktop.formatting import (
    EMPTY,
    container_uses_gpu,
    format_date,
    format_datetime,
    format_duration,
    humanize,
    pluralize,
)
from dockvit.desktop.widgets.buttons import SegmentedControl, make_button
from dockvit.desktop.widgets.cards import Card, KeyValueGrid, make_label
from dockvit.desktop.widgets.data_table import Cell, Column, DataTable
from dockvit.desktop.widgets.page import Page
from dockvit.models.container import ContainerInfo
from dockvit.models.provisioning_job import JobStatus, ProvisioningJob
from dockvit.models.request import ContainerRequest, RequestStatus


class AllocationsPage(Page):
    """Approves pending Supabase requests or provisions a local container directly."""

    approve_submitted = Signal(str, str, int, str, str, str, str)
    # (request_id, employee_id, cpu_cores, ram, shm, gpu_id, admin_notes)
    direct_provision_submitted = Signal(str, int, str, str, str)
    # (employee_id, cpu_cores, ram, shm, gpu_id)

    def __init__(self, max_cpu_cores: int = 128, parent: QWidget | None = None) -> None:
        super().__init__("Allocations", "Assign CPU, memory, and a GPU, then create the container.", parent)
        self._pending_requests: list[ContainerRequest] = []
        self.add_row(self._build_source_card(), self._build_resources_card(max_cpu_cores))

        self.body.addWidget(make_label("Provisioning jobs", "SectionTitle"))
        self.jobs_table = DataTable(
            [
                Column("Container", 150, sort_key=lambda j: j.container_name),
                Column("Type", 90, sort_key=lambda j: j.job_type.value),
                Column("Status", 124, sort_key=lambda j: j.status.value),
                Column("Outcome", 110),
                Column("Attempts", 84),
                Column("Created", 150, sort_key=lambda j: j.created_at),
                Column("Duration", 100),
                Column("Error"),
            ],
            self._render_job,
            empty_text="No provisioning jobs yet. Approving a request queues one here.",
            row_height=48,
        )
        self.jobs_table.setMinimumHeight(190)
        self.body.addWidget(self.jobs_table, 1)
        self._on_mode_changed()

    def _build_source_card(self) -> Card:
        card = Card("Container for")
        self.mode_control = SegmentedControl([("request", "Pending request"), ("direct", "Direct, no request")])
        self.mode_control.changed.connect(lambda _key: self._on_mode_changed())
        self.request_combo = QComboBox()
        self.request_combo.currentIndexChanged.connect(self._on_request_selected)
        self.request_details = KeyValueGrid(label_width=110)
        self.no_requests_label = make_label(
            "There are no pending requests. Choose “Direct, no request” to create a container without one.",
            "Caption",
            wrap=True,
        )
        self.manual_emp_label = make_label("Employee ID (also the SSH port, 1024–65535)", "FieldLabel")
        self.manual_emp_input = QLineEdit()
        self.manual_emp_input.setPlaceholderText("53661")
        self.manual_emp_input.textChanged.connect(self._update_preview)
        self.manual_hint = make_label(
            "The local agent creates the container on this machine with the provisioning script. "
            "Nothing is sent to Supabase.",
            "Caption",
            wrap=True,
        )
        for widget in (
            self.mode_control,
            self.request_combo,
            self.no_requests_label,
            self.request_details,
            self.manual_emp_label,
            self.manual_emp_input,
            self.manual_hint,
        ):
            card.body.addWidget(widget)
        card.body.addStretch()
        return card

    def _build_resources_card(self, max_cpu_cores: int) -> Card:
        card = Card("Resources")
        self.cpu_spin = QSpinBox()
        self.cpu_spin.setRange(1, max_cpu_cores)
        self.cpu_spin.setValue(min(32, max_cpu_cores))
        self.cpu_spin.setSuffix(" cores")
        self.cpu_spin.valueChanged.connect(self._update_preview)
        self.ram_input = QLineEdit("128g")
        self.ram_input.setToolTip("Whole number followed by g or m, for example 128g")
        self.ram_input.textChanged.connect(self._update_preview)
        self.shm_input = QLineEdit("2g")
        self.shm_input.setToolTip("Whole number followed by g or m; cannot exceed the memory limit")
        self.shm_input.textChanged.connect(self._update_preview)
        self.gpu_combo = QComboBox()
        for index in ("0", "1"):
            self.gpu_combo.addItem(f"GPU {index}", index)
        self.gpu_combo.currentIndexChanged.connect(self._update_preview)
        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText("Optional, stored with the approval")

        self.preview_label = make_label(EMPTY, "CommandPreview")
        self.preview_label.setToolTip("Line passed to the provisioning script: ID, CPU, memory, shared memory, GPU")

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for label, field in (
            ("CPU", self.cpu_spin),
            ("Memory limit", self.ram_input),
            ("Shared memory", self.shm_input),
            ("GPU", self.gpu_combo),
            ("Admin notes", self.notes_input),
            ("Script input", self.preview_label),
        ):
            field_label = make_label(label, "FieldLabel")
            field_label.setBuddy(field)
            form.addRow(field_label, field)
        card.body.addLayout(form)

        self.validation_label = make_label("", "ErrorText", wrap=True)
        self.approve_btn = make_button("Approve and create", "primary")
        self.approve_btn.clicked.connect(self._on_submit)
        card.body.addWidget(self.validation_label)
        card.body.addStretch()
        card.body.addWidget(self.approve_btn)
        return card

    # -- source ---------------------------------------------------------------

    def is_direct_mode(self) -> bool:
        return self.mode_control.current() == "direct"

    def set_direct_mode(self, enabled: bool) -> None:
        self.mode_control.set_current("direct" if enabled else "request")

    def select_request(self, req: ContainerRequest) -> None:
        self.set_direct_mode(False)
        idx = self.request_combo.findData(req.id)
        if idx >= 0:
            self.request_combo.setCurrentIndex(idx)

    def _on_mode_changed(self) -> None:
        direct = self.is_direct_mode()
        for widget in (self.manual_emp_label, self.manual_emp_input, self.manual_hint):
            widget.setVisible(direct)
        self.notes_input.setEnabled(not direct)
        self.approve_btn.setText("Create container" if direct else "Approve and create")
        self._on_request_selected()

    def _current_request(self) -> ContainerRequest | None:
        req_id = self.request_combo.currentData()
        return next((r for r in self._pending_requests if r.id == req_id), None)

    def _on_request_selected(self) -> None:
        direct = self.is_direct_mode()
        req = self._current_request()
        self.request_combo.setVisible(not direct and req is not None)
        self.request_details.setVisible(not direct and req is not None)
        self.no_requests_label.setVisible(not direct and req is None)
        if req is not None:
            self.request_details.set_items(
                [
                    ("Employee ID", req.employee_id),
                    ("Email", req.institutional_email),
                    ("Memory", req.ram_required),
                    ("Storage", req.storage_required),
                    ("GPU", req.gpu_performance_required),
                    ("Period", f"{format_date(req.start_date)} to {format_date(req.end_date)}"),
                    ("Purpose", req.purpose_of_usage),
                ]
            )
        self._update_preview()

    # -- data -----------------------------------------------------------------

    def set_requests(self, requests: list[ContainerRequest]) -> None:
        """Refresh the pending list while keeping the current selection."""
        self._pending_requests = [r for r in requests if r.status == RequestStatus.PENDING]
        current_id = self.request_combo.currentData()
        self.request_combo.blockSignals(True)
        self.request_combo.clear()
        for r in self._pending_requests:
            self.request_combo.addItem(f"{r.full_name} ({r.employee_id})", r.id)
        idx = self.request_combo.findData(current_id)
        if idx >= 0:
            self.request_combo.setCurrentIndex(idx)
        self.request_combo.blockSignals(False)
        self._on_request_selected()

    def set_jobs(self, jobs: list[ProvisioningJob]) -> None:
        self.jobs_table.set_rows(jobs)

    def show_containers_unavailable(self) -> None:
        for i in range(self.gpu_combo.count()):
            self.gpu_combo.setItemText(i, f"GPU {self.gpu_combo.itemData(i)}")

    def set_containers(self, containers: list[ContainerInfo]) -> None:
        """Show how many containers already share each GPU; sharing is always allowed."""
        for i in range(self.gpu_combo.count()):
            index = self.gpu_combo.itemData(i)
            count = sum(1 for c in containers if container_uses_gpu(c, index))
            self.gpu_combo.setItemText(i, f"GPU {index} ({pluralize(count, 'container')} assigned)")

    @staticmethod
    def _render_job(job: ProvisioningJob) -> list[Cell]:
        started = job.started_at or job.created_at
        duration = job.completed_at - started if job.completed_at and started else None
        # For a job, "running" means still in progress rather than healthy.
        tone = "info" if job.status == JobStatus.RUNNING else job.status.value
        return [
            Cell(job.container_name, tooltip=job.id),
            Cell(humanize(job.job_type.value)),
            Cell(humanize(job.status.value), tone=tone),
            Cell(humanize(job.outcome_state.value)),
            Cell(f"{job.attempt_count} of {job.max_attempts}"),
            Cell(format_datetime(job.created_at)),
            Cell(format_duration(duration)),
            Cell(job.error_message or EMPTY, tooltip=job.error_message or ""),
        ]

    # -- submission -----------------------------------------------------------

    def _employee_id(self) -> str:
        if self.is_direct_mode():
            return self.manual_emp_input.text().strip()
        req = self._current_request()
        return req.employee_id if req is not None else ""

    def _update_preview(self) -> None:
        emp_id = self._employee_id()
        preview, error = EMPTY, ""
        if emp_id:
            try:
                preview = ProvisioningConfig(
                    employee_id=emp_id,
                    cpu_cores=self.cpu_spin.value(),
                    ram=self.ram_input.text(),
                    shm=self.shm_input.text(),
                    gpu_id=self.gpu_combo.currentData(),
                ).to_batch_line()
            except ValueError as exc:
                error = self._describe_error(exc)
        self.preview_label.setText(preview)
        self.validation_label.setText(error)
        self.validation_label.setVisible(bool(error))
        self.approve_btn.setEnabled(bool(emp_id) and not error)

    @staticmethod
    def _describe_error(exc: ValueError) -> str:
        """Reduce a Pydantic error to its messages, without field dumps and documentation links."""
        errors = getattr(exc, "errors", None)
        if errors is None:
            return str(exc)
        return "\n".join(str(e["msg"]).removeprefix("Value error, ") for e in errors())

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
        if req is not None:
            self.approve_submitted.emit(
                req.id, req.employee_id, cpu, ram, shm, gpu_id, self.notes_input.text().strip()
            )
