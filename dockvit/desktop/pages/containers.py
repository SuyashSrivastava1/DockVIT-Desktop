"""Docker containers management page."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QWidget

from dockvit.desktop.formatting import (
    CONTAINERS_UNAVAILABLE,
    EMPTY,
    format_cores,
    format_date,
    format_gb,
    format_gpu,
    format_mb,
    format_memory_spec,
    format_relative_days,
    humanize,
    pluralize,
)
from dockvit.desktop.statistics import EXPIRY_ALERTS, percent_of, summarize_containers
from dockvit.desktop.widgets.buttons import SegmentedControl, make_button, make_cell_actions
from dockvit.desktop.widgets.cards import StatTile
from dockvit.desktop.widgets.data_table import Cell, Column, DataTable, TableFooter
from dockvit.desktop.widgets.dialogs import ConfirmActionDialog
from dockvit.desktop.widgets.page import Page, make_search_field
from dockvit.models.container import ContainerInfo
from dockvit.models.ipc import IpcOperation
from dockvit.models.monitoring import SystemStats

_NO_MATCHES = "No containers match these filters."


class ContainersPage(Page):
    """Displays Docker containers, what they hold, and their lifecycle actions."""

    container_action = Signal(object, str)  # IpcOperation, container_name

    def __init__(self, shared_volume: str = "user1_volume:/data", parent: QWidget | None = None) -> None:
        super().__init__("Containers", "Docker containers on this server and the resources they hold.", parent)
        self._containers: list[ContainerInfo] = []
        self._shared_volume = shared_volume

        self.running_tile = StatTile("Running")
        self.expiring_tile = StatTile("Expiring or expired", "Within the warning window or past it")
        self.cpu_tile = StatTile("CPU allocated", with_meter=True)
        self.ram_tile = StatTile("Memory allocated", with_meter=True)
        self.add_row(self.running_tile, self.expiring_tile, self.cpu_tile, self.ram_tile)

        self.search_input = make_search_field("Search by name, Docker ID, or GPU")
        self.search_input.textChanged.connect(lambda _text: self._apply_filters())
        self.state_filter = SegmentedControl(
            [("all", "All"), ("running", "Running"), ("stopped", "Stopped"), ("expiring", "Expiring")]
        )
        self.state_filter.changed.connect(lambda _key: self._apply_filters())
        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)
        toolbar.addWidget(self.state_filter)
        toolbar.addWidget(self.search_input, 1)
        self.body.addLayout(toolbar)

        self.table = DataTable(
            [
                Column("Container", sort_key=lambda c: c.name),
                Column("Status", 112, sort_key=lambda c: c.status),
                Column("GPU", 72, sort_key=lambda c: c.gpu_assignment),
                Column("CPU", 96, sort_key=lambda c: c.cpu_usage_percent),
                Column("Memory", 108, sort_key=lambda c: c.memory_usage_mb),
                Column("SSH port", 84, sort_key=lambda c: c.ssh_port),
                Column("Expires", 116, sort_key=lambda c: c.end_date),
                Column("Actions", 202),
            ],
            self._render_row,
            empty_text=_NO_MATCHES,
            row_height=54,
        )
        self.table.row_activated.connect(
            lambda c: self.container_action.emit(IpcOperation.INSPECT_CONTAINER, c.name)
        )
        self.table.setMinimumHeight(260)
        self.body.addWidget(self.table, 1)
        self.body.addWidget(TableFooter(self.table))
        self._apply_filters()

    def set_containers(self, containers: list[ContainerInfo], system: SystemStats) -> None:
        self._containers = list(containers)
        self.table.set_empty_text(_NO_MATCHES)
        stats = summarize_containers(containers)
        self.running_tile.set_value(str(stats.running), f"{stats.stopped} stopped, {stats.total} in total")
        self.expiring_tile.set_value(
            str(stats.expiring),
            "Within the warning window or past it",
            tone="warning" if stats.expiring else "",
        )
        self._set_allocation(
            self.cpu_tile,
            f"{stats.cpu_allocated:g} {'core' if stats.cpu_allocated == 1 else 'cores'}",
            f"of {pluralize(system.cpu_count_logical, 'core')}",
            percent_of(stats.cpu_allocated, system.cpu_count_logical),
            stats.without_cpu_limit,
        )
        self._set_allocation(
            self.ram_tile,
            format_gb(stats.ram_allocated_gb),
            f"of {format_gb(system.ram_total_gb)}",
            percent_of(stats.ram_allocated_gb, system.ram_total_gb),
            stats.without_ram_limit,
        )
        self._apply_filters()

    def show_containers_unavailable(self) -> None:
        self._containers = []
        self._apply_filters()
        self.state_filter.clear_counts()
        self.table.set_empty_text(f"{CONTAINERS_UNAVAILABLE}. Check the agent and Docker on the System page.")
        self.running_tile.set_value(EMPTY, CONTAINERS_UNAVAILABLE)
        for tile in (self.expiring_tile, self.cpu_tile, self.ram_tile):
            tile.set_value(EMPTY, CONTAINERS_UNAVAILABLE)

    @staticmethod
    def _set_allocation(tile: StatTile, value: str, capacity: str, percent: float, unlimited: int) -> None:
        caption = f"{percent:.0f}% {capacity}, running only"
        if unlimited:
            caption = f"{percent:.0f}% {capacity}, {unlimited} without a limit"
        tile.set_value(value, caption, tone="danger" if percent > 100 else "", percent=percent)

    def _apply_filters(self) -> None:
        query = self.search_input.text().strip().lower()
        matching = [
            c
            for c in self._containers
            if not query
            or any(query in value.lower() for value in (c.name, c.docker_id, format_gpu(c.gpu_assignment)))
        ]
        groups = {
            "all": matching,
            "running": [c for c in matching if c.status == "running"],
            "stopped": [c for c in matching if c.status != "running"],
            "expiring": [c for c in matching if c.expiry_state in EXPIRY_ALERTS],
        }
        self.state_filter.set_counts({key: len(rows) for key, rows in groups.items()})
        self.table.set_rows(groups[self.state_filter.current()])

    def _render_row(self, c: ContainerInfo) -> list[Cell | QWidget]:
        cpu_live = f"{c.cpu_usage_percent:.0f}% used" if c.cpu_usage_percent is not None else ""
        ram_live = f"{format_mb(c.memory_usage_mb)} used" if c.memory_usage_mb is not None else ""
        expires = Cell(EMPTY)
        if c.end_date:
            expires = Cell(format_date(c.end_date), secondary=format_relative_days(c.days_until_expiry))
        return [
            Cell(c.name, secondary=c.docker_id[:12], tooltip=c.image),
            Cell(humanize(c.status), tone=c.status),
            Cell(format_gpu(c.gpu_assignment)),
            Cell(format_cores(c.cpu_cores), secondary=cpu_live),
            Cell(format_memory_spec(c.memory_limit), secondary=ram_live),
            Cell(str(c.ssh_port or EMPTY)),
            expires,
            self._make_actions(c),
        ]

    def _make_actions(self, c: ContainerInfo) -> QWidget:
        name = c.name
        if c.status == "running":
            power = make_button("Stop", compact=True)
            power.clicked.connect(lambda: self._confirm_stop(name))
        else:
            power = make_button("Start", "primary", compact=True)
            power.clicked.connect(lambda: self.container_action.emit(IpcOperation.START_CONTAINER, name))
        logs = make_button("Logs", compact=True)
        logs.clicked.connect(lambda: self.container_action.emit(IpcOperation.GET_CONTAINER_LOGS, name))
        more = make_button("More", compact=True)
        more.setAccessibleName(f"More actions for {name}")
        more.clicked.connect(lambda: self._open_menu(more, name))
        return make_cell_actions(power, logs, more)

    def _open_menu(self, anchor: QPushButton, name: str) -> None:
        # Owned by the page, not the button: a refresh may rebuild the row while the menu is open.
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.addAction("Inspect").triggered.connect(
            lambda: self.container_action.emit(IpcOperation.INSPECT_CONTAINER, name)
        )
        menu.addAction("Restart…").triggered.connect(lambda: self._confirm_restart(name))
        menu.addSeparator()
        menu.addAction("Delete…").triggered.connect(lambda: self._confirm_delete(name))
        menu.popup(anchor.mapToGlobal(QPoint(0, anchor.height() + 2)))

    def _confirm_stop(self, name: str) -> None:
        self._confirm(
            IpcOperation.STOP_CONTAINER,
            name,
            "Stop container",
            f"Stop container {name}? Anything running inside it will end.",
        )

    def _confirm_restart(self, name: str) -> None:
        self._confirm(
            IpcOperation.RESTART_CONTAINER,
            name,
            "Restart container",
            f"Restart container {name}? Anything running inside it will be interrupted.",
        )

    def _confirm_delete(self, name: str) -> None:
        self._confirm(
            IpcOperation.DELETE_CONTAINER,
            name,
            "Delete container",
            f"Delete container {name}? Files stored outside the shared volume are lost.\n\n"
            f"The persistent volume ({self._shared_volume}) is not deleted.",
        )

    def _confirm(self, op: IpcOperation, name: str, title: str, message: str) -> None:
        if ConfirmActionDialog(title, message, confirm_label=title, parent=self).exec():
            self.container_action.emit(op, name)
