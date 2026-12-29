"""Docker containers management page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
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

from models.container import ContainerInfo, ExpiryState
from models.ipc import IpcOperation
from ui.widgets.cards import StatusBadge
from ui.widgets.dialogs import ConfirmActionDialog


class ContainersPage(QWidget):
    """Displays Docker containers and lifecycle actions."""

    container_action = Signal(object, str)  # IpcOperation, container_name

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._containers: list[ContainerInfo] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        header = QLabel("Docker Containers")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by container name, Docker ID, or GPU...")
        self.search_input.textChanged.connect(self._render)
        self.expiring_only = QCheckBox("Expiring Soon / Expired Only")
        self.expiring_only.stateChanged.connect(self._render)
        toolbar.addWidget(self.search_input, 2)
        toolbar.addWidget(self.expiring_only)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            [
                "Name",
                "Docker ID",
                "Status",
                "CPU Alloc",
                "RAM Alloc",
                "Live CPU%",
                "Live RAM",
                "GPU",
                "SSH Port",
                "Expiry / Actions",
            ]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        root.addWidget(self.table, 1)

    def set_containers(self, containers: list[ContainerInfo]) -> None:
        self._containers = list(containers)
        self._render()

    def _render(self) -> None:
        q = self.search_input.text().strip().lower()
        exp_only = self.expiring_only.isChecked()
        filtered = [
            c
            for c in self._containers
            if (
                not q
                or q in c.name.lower()
                or q in c.docker_id.lower()
                or (c.gpu_assignment and q in c.gpu_assignment.lower())
            )
            and (
                not exp_only
                or c.expiry_state in {ExpiryState.EXPIRING_SOON, ExpiryState.EXPIRED}
            )
        ]

        self.table.setRowCount(len(filtered))
        for row_idx, c in enumerate(filtered):
            self.table.setItem(row_idx, 0, QTableWidgetItem(c.name))
            self.table.setItem(row_idx, 1, QTableWidgetItem(c.docker_id or "—"))
            self.table.setCellWidget(row_idx, 2, StatusBadge(c.status.upper(), c.status))
            self.table.setItem(row_idx, 3, QTableWidgetItem(f"{c.cpu_cores:g}" if c.cpu_cores else "—"))
            self.table.setItem(row_idx, 4, QTableWidgetItem(c.memory_limit or "—"))
            self.table.setItem(
                row_idx, 5, QTableWidgetItem(f"{c.cpu_usage_percent:.1f}%" if c.cpu_usage_percent is not None else "—")
            )
            self.table.setItem(
                row_idx, 6, QTableWidgetItem(f"{c.memory_usage_mb:.0f} MB" if c.memory_usage_mb is not None else "—")
            )
            self.table.setItem(row_idx, 7, QTableWidgetItem(f"GPU {c.gpu_assignment}" if c.gpu_assignment else "—"))
            self.table.setItem(row_idx, 8, QTableWidgetItem(str(c.ssh_port or "—")))

            act_w = QWidget()
            act_l = QHBoxLayout(act_w)
            act_l.setContentsMargins(2, 2, 2, 2)
            act_l.setSpacing(4)

            if c.status == "running":
                stop_btn = QPushButton("Stop")
                stop_btn.clicked.connect(
                    lambda _=False, n=c.name: self._confirm_and_emit(
                        IpcOperation.STOP_CONTAINER, n, f"Stop container '{n}'?"
                    )
                )
                act_l.addWidget(stop_btn)
            else:
                start_btn = QPushButton("Start")
                start_btn.setObjectName("SuccessButton")
                start_btn.clicked.connect(
                    lambda _=False, n=c.name: self.container_action.emit(IpcOperation.START_CONTAINER, n)
                )
                act_l.addWidget(start_btn)

            restart_btn = QPushButton("Restart")
            restart_btn.clicked.connect(
                lambda _=False, n=c.name: self.container_action.emit(IpcOperation.RESTART_CONTAINER, n)
            )
            logs_btn = QPushButton("Logs")
            logs_btn.clicked.connect(
                lambda _=False, n=c.name: self.container_action.emit(IpcOperation.GET_CONTAINER_LOGS, n)
            )
            inspect_btn = QPushButton("Inspect")
            inspect_btn.clicked.connect(
                lambda _=False, n=c.name: self.container_action.emit(IpcOperation.INSPECT_CONTAINER, n)
            )
            del_btn = QPushButton("Delete")
            del_btn.setObjectName("DangerButton")
            del_btn.clicked.connect(
                lambda _=False, n=c.name: self._confirm_and_emit(
                    IpcOperation.DELETE_CONTAINER,
                    n,
                    f"Delete container '{n}'?\n\nPersistent volume (user1_volume:/data) will NOT be deleted.",
                )
            )
            act_l.addWidget(restart_btn)
            act_l.addWidget(logs_btn)
            act_l.addWidget(inspect_btn)
            act_l.addWidget(del_btn)
            self.table.setCellWidget(row_idx, 9, act_w)

    def _confirm_and_emit(self, op: IpcOperation, name: str, msg: str) -> None:
        dlg = ConfirmActionDialog("Confirm Container Action", msg, confirm_label="Proceed", parent=self)
        if dlg.exec():
            self.container_action.emit(op, name)
