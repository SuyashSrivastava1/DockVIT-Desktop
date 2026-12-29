"""Dashboard: workload counts, live capacity, expiries, recent activity, and trends."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from dockvit.desktop.formatting import (
    CONTAINERS_UNAVAILABLE,
    EMPTY,
    format_date,
    format_datetime,
    format_gb,
    format_relative_days,
    humanize,
    pluralize,
)
from dockvit.desktop.shell.sidebar import PageId
from dockvit.desktop.statistics import (
    EXPIRY_ALERTS,
    count_failed_jobs,
    count_requests,
    summarize_containers,
)
from dockvit.desktop.widgets.cards import Card, MeterRow, StatTile, make_label
from dockvit.desktop.widgets.charts import TrendCard
from dockvit.desktop.widgets.data_table import Cell, Column, DataTable
from dockvit.desktop.widgets.gpu_card import GpuCard
from dockvit.desktop.widgets.page import Page
from dockvit.desktop.workers.monitoring import MonitoringSnapshot
from dockvit.models.container import ContainerInfo
from dockvit.models.provisioning_job import ActivityLogEntry, ProvisioningJob
from dockvit.models.request import ContainerRequest

_GPU_INDEXES = ("0", "1")
_RECENT_ACTIVITY = 8
_NO_EXPIRIES = "No containers are close to their end date."


class DashboardPage(Page):
    """Overview of everything that may need the administrator's attention."""

    page_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Dashboard", "Workloads, capacity, and recent activity on this server.", parent)

        self.running_tile = StatTile("Running containers", clickable=True)
        self.pending_tile = StatTile("Pending requests", clickable=True)
        self.expiring_tile = StatTile("Expiring or expired", clickable=True)
        self.failed_tile = StatTile("Failed jobs", clickable=True)
        for tile, page in (
            (self.running_tile, PageId.CONTAINERS),
            (self.pending_tile, PageId.REQUESTS),
            (self.expiring_tile, PageId.CONTAINERS),
            (self.failed_tile, PageId.ALLOCATIONS),
        ):
            tile.clicked.connect(lambda p=page: self.page_requested.emit(int(p)))
        self.add_row(self.running_tile, self.pending_tile, self.expiring_tile, self.failed_tile)

        self.body.addWidget(make_label("Capacity", "SectionTitle"))
        self.host_card = Card("Host")
        self.cpu_row = MeterRow("CPU")
        self.ram_row = MeterRow("Memory")
        self.disk_row = MeterRow("Storage")
        for row in (self.cpu_row, self.ram_row, self.disk_row):
            self.host_card.body.addWidget(row)
        self.host_card.body.addStretch()
        self.gpu_cards = {index: GpuCard(index) for index in _GPU_INDEXES}
        self.add_row(self.host_card, *self.gpu_cards.values())

        expiry_card = Card("Expiring containers")
        self.expiry_table = DataTable(
            [Column("Container", min_width=90), Column("Expires", min_width=110), Column("Status", 130)],
            self._render_expiry,
            empty_text=_NO_EXPIRIES,
            row_height=46,
            fit_rows=3,
        )
        self.expiry_table.row_activated.connect(lambda _c: self.page_requested.emit(int(PageId.CONTAINERS)))
        expiry_card.body.addWidget(self.expiry_table)
        expiry_card.body.addStretch()

        activity_card = Card("Recent activity")
        self.activity_table = DataTable(
            [Column("Action"), Column("Actor"), Column("Time", 150)],
            self._render_activity,
            empty_text="No administrative activity recorded yet.",
            row_height=46,
            fit_rows=3,
        )
        self.activity_table.row_activated.connect(lambda _e: self.page_requested.emit(int(PageId.LOGS)))
        activity_card.body.addWidget(self.activity_table)
        activity_card.body.addStretch()
        self.add_row(expiry_card, activity_card, stretch=(2, 3))

        self.body.addWidget(make_label("Utilisation trends", "SectionTitle"))
        self.cpu_trend = TrendCard("CPU", height=92)
        self.ram_trend = TrendCard("Memory", height=92)
        self.gpu_trends = {index: TrendCard(f"GPU {index}", height=92) for index in _GPU_INDEXES}
        self.add_row(self.cpu_trend, self.ram_trend, *self.gpu_trends.values())
        self.body.addStretch(1)

    @staticmethod
    def _render_expiry(c: ContainerInfo) -> list[Cell]:
        return [
            Cell(c.name),
            Cell(format_date(c.end_date), secondary=format_relative_days(c.days_until_expiry)),
            Cell(humanize(c.expiry_state.value), tone=c.expiry_state.value),
        ]

    @staticmethod
    def _render_activity(entry: ActivityLogEntry) -> list[Cell]:
        return [
            Cell(humanize(entry.action), secondary=entry.entity_id or humanize(entry.entity_type)),
            Cell(entry.actor_email or entry.actor_role or "system"),
            Cell(format_datetime(entry.created_at)),
        ]

    def update_snapshot(self, snapshot: MonitoringSnapshot) -> None:
        """Apply a new monitoring reading, adding one point to each trend."""
        s = snapshot.system
        self.host_card.caption_label.setText(pluralize(s.cpu_count_logical, "logical core"))
        self.cpu_row.set_value(s.cpu_percent)
        self.ram_row.set_value(s.ram_percent, f"{format_gb(s.ram_used_gb)} of {format_gb(s.ram_total_gb)}")
        self.disk_row.set_value(s.disk_percent, f"{format_gb(s.disk_free_gb)} free")
        self.cpu_trend.add_point(s.cpu_percent, s.collected_at)
        self.ram_trend.add_point(s.ram_percent, s.collected_at)

        devices = {g.index: g for g in snapshot.gpu.gpus} if snapshot.gpu.available else {}
        for index, card in self.gpu_cards.items():
            device = devices.get(index)
            if device is None:
                card.clear()
                continue
            card.update_stats(device, containers_known=snapshot.containers is not None)
            self.gpu_trends[index].add_point(device.utilization_percent, snapshot.gpu.collected_at)

    def update_containers(self, containers: list[ContainerInfo]) -> None:
        stats = summarize_containers(containers)
        self.running_tile.set_value(str(stats.running), f"{stats.stopped} stopped, {stats.total} in total")
        self.expiring_tile.set_value(
            str(stats.expiring),
            "Within the warning window or past it",
            tone="warning" if stats.expiring else "",
        )
        self.expiry_table.set_empty_text(_NO_EXPIRIES)
        alerts = [c for c in containers if c.expiry_state in EXPIRY_ALERTS]
        self.expiry_table.set_rows(sorted(alerts, key=lambda c: c.days_until_expiry or 0)[:_RECENT_ACTIVITY])

    def show_containers_unavailable(self) -> None:
        self.running_tile.set_value(EMPTY, CONTAINERS_UNAVAILABLE)
        self.expiring_tile.set_value(EMPTY, CONTAINERS_UNAVAILABLE)
        self.expiry_table.set_empty_text(f"{CONTAINERS_UNAVAILABLE}.")
        self.expiry_table.set_rows([])

    def update_records(
        self,
        requests: list[ContainerRequest],
        jobs: list[ProvisioningJob],
        logs: list[ActivityLogEntry],
    ) -> None:
        pending = count_requests(requests)["pending"]
        failed = count_failed_jobs(jobs)
        self.pending_tile.set_value(str(pending), "Waiting for your review", tone="warning" if pending else "")
        self.failed_tile.set_value(
            str(failed), f"Of {pluralize(len(jobs), 'recent job')}", tone="danger" if failed else ""
        )
        self.activity_table.set_rows(logs[:_RECENT_ACTIVITY])

    def show_records_unavailable(self, reason: str) -> None:
        """Show unknown counts as unknown rather than as zero."""
        for tile in (self.pending_tile, self.failed_tile):
            tile.set_value(EMPTY, reason)
        self.activity_table.set_empty_text(f"{reason}. Requests, jobs, and activity are synced from Supabase.")
