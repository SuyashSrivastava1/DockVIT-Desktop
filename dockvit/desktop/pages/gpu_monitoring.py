"""GPU monitoring page."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from dockvit.desktop.formatting import (
    CONTAINERS_UNAVAILABLE,
    EMPTY,
    container_uses_gpu,
    format_cores,
    format_gpu,
    format_mb,
    format_memory_spec,
    humanize,
)
from dockvit.desktop.statistics import percent_of, summarize_gpus
from dockvit.desktop.widgets.cards import StatTile, make_label
from dockvit.desktop.widgets.charts import TrendCard
from dockvit.desktop.widgets.data_table import Cell, Column, DataTable
from dockvit.desktop.widgets.gpu_card import GpuCard
from dockvit.desktop.widgets.page import Page
from dockvit.desktop.workers.monitoring import MonitoringSnapshot
from dockvit.models.container import ContainerInfo

_GPU_INDEXES = ("0", "1")
_NO_ASSIGNMENTS = "No containers are assigned to a GPU."


class GpuMonitoringPage(Page):
    """Live GPU telemetry, kept separate from the configured container assignments."""

    _SUBTITLE = "Live readings from nvidia-smi. Several containers may share one GPU."

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("GPUs", self._SUBTITLE, parent)

        self.utilization_tile = StatTile("Average utilisation", with_meter=True)
        self.memory_tile = StatTile("GPU memory in use", with_meter=True)
        self.power_tile = StatTile("Power draw", with_meter=True)
        self.temperature_tile = StatTile("Highest temperature")
        self._tiles = (self.utilization_tile, self.memory_tile, self.power_tile, self.temperature_tile)
        self.add_row(*self._tiles)

        self.cards = {index: GpuCard(index) for index in _GPU_INDEXES}
        self.add_row(*self.cards.values())
        self.trends = {index: TrendCard(f"GPU {index} utilisation", height=140) for index in _GPU_INDEXES}
        self.add_row(*self.trends.values())

        self.body.addWidget(make_label("Containers assigned to a GPU", "SectionTitle"))
        self.assignments_table = DataTable(
            [
                Column("GPU", 100, sort_key=lambda c: c.gpu_assignment),
                Column("Container", sort_key=lambda c: c.name),
                Column("Status", 130, sort_key=lambda c: c.status),
                Column("CPU limit", 130, sort_key=lambda c: c.cpu_cores),
                Column("Memory limit", 130),
                Column("CPU in use", 120, sort_key=lambda c: c.cpu_usage_percent),
                Column("Memory in use", 130, sort_key=lambda c: c.memory_usage_mb),
            ],
            self._render_assignment,
            empty_text=_NO_ASSIGNMENTS,
            fit_rows=2,
        )
        self.body.addWidget(self.assignments_table)
        self.body.addStretch(1)

    @staticmethod
    def _render_assignment(c: ContainerInfo) -> list[Cell]:
        return [
            Cell(format_gpu(c.gpu_assignment)),
            Cell(c.name),
            Cell(humanize(c.status), tone=c.status),
            Cell(format_cores(c.cpu_cores)),
            Cell(format_memory_spec(c.memory_limit)),
            Cell(f"{c.cpu_usage_percent:.0f}%" if c.cpu_usage_percent is not None else EMPTY),
            Cell(format_mb(c.memory_usage_mb)),
        ]

    def update_snapshot(self, snapshot: MonitoringSnapshot) -> None:
        gpu = snapshot.gpu
        devices = {g.index: g for g in gpu.gpus} if gpu.available else {}
        for index, card in self.cards.items():
            device = devices.get(index)
            if device is None:
                card.clear()
                continue
            card.update_stats(device, containers_known=snapshot.containers is not None)
            self.trends[index].add_point(device.utilization_percent, gpu.collected_at)

        stats = summarize_gpus(list(devices.values()))
        if stats is None:
            self.subtitle_label.setText(f"GPU readings unavailable: {gpu.error or 'nvidia-smi is not accessible'}")
            for tile in self._tiles:
                tile.set_value(EMPTY, "No reading")
            return
        self.subtitle_label.setText(self._SUBTITLE)
        memory_percent = percent_of(stats.memory_used_mb, stats.memory_total_mb)
        power_percent = percent_of(stats.power_draw_w, stats.power_limit_w)
        self.utilization_tile.set_value(
            f"{stats.average_utilization:.0f}%",
            f"Across {stats.count} GPUs" if stats.count > 1 else "1 GPU",
            percent=stats.average_utilization,
        )
        self.memory_tile.set_value(
            format_mb(stats.memory_used_mb),
            f"{memory_percent:.0f}% of {format_mb(stats.memory_total_mb)}",
            percent=memory_percent,
        )
        self.power_tile.set_value(
            f"{stats.power_draw_w:.0f} W",
            f"{power_percent:.0f}% of {stats.power_limit_w:.0f} W limit",
            percent=power_percent,
        )
        self.temperature_tile.set_value(f"{stats.hottest.temperature_c:.0f} °C", f"GPU {stats.hottest.index}")

    def show_containers_unavailable(self) -> None:
        self.assignments_table.set_empty_text(f"{CONTAINERS_UNAVAILABLE}.")
        self.assignments_table.set_rows([])

    def set_containers(self, containers: list[ContainerInfo]) -> None:
        self.assignments_table.set_empty_text(_NO_ASSIGNMENTS)
        assigned = [c for c in containers if any(container_uses_gpu(c, i) for i in _GPU_INDEXES)]
        self.assignments_table.set_rows(sorted(assigned, key=lambda c: (c.gpu_assignment or "", c.name)))
