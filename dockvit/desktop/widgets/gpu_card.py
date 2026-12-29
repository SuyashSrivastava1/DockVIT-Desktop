"""Card for one physical GPU, used by the dashboard and the GPU page."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from dockvit.desktop.formatting import format_mb, pluralize
from dockvit.desktop.statistics import percent_of
from dockvit.desktop.widgets.cards import Card, MeterRow, StatusBadge
from dockvit.models.monitoring import GpuDeviceStats

_WARM_C = 75
_HOT_C = 85


class GpuCard(Card):
    """Live utilisation, memory, power, and temperature of one GPU."""

    def __init__(self, index: str, parent: QWidget | None = None) -> None:
        super().__init__(f"GPU {index}", parent=parent)
        self.index = index
        self.temperature_badge = StatusBadge()
        self.header.addWidget(self.temperature_badge)
        self.utilization = MeterRow("Utilisation")
        self.memory = MeterRow("Memory")
        self.power = MeterRow("Power")
        for row in (self.utilization, self.memory, self.power):
            self.body.addWidget(row)
        self.body.addStretch()
        self.clear()

    def update_stats(self, stats: GpuDeviceStats, containers_known: bool = True) -> None:
        level = "ok" if stats.temperature_c < _WARM_C else "warning" if stats.temperature_c < _HOT_C else "error"
        self.temperature_badge.set_status(f"{stats.temperature_c:.0f} °C", level)
        self.title_label.setToolTip(stats.name)
        assigned = pluralize(len(stats.assigned_containers), "container")
        self.caption_label.setText(assigned if containers_known else "")
        self.utilization.set_value(stats.utilization_percent)
        self.memory.set_value(
            percent_of(stats.memory_used_mb, stats.memory_total_mb),
            f"{format_mb(stats.memory_used_mb)} of {format_mb(stats.memory_total_mb)}",
        )
        self.power.set_value(
            percent_of(stats.power_draw_w, stats.power_limit_w),
            f"{stats.power_draw_w:.0f} of {stats.power_limit_w:.0f} W",
        )

    def clear(self) -> None:
        """Drop the last reading so stale telemetry is never shown as live."""
        self.temperature_badge.set_status("No data", "neutral")
        self.caption_label.setText("")
        for row in (self.utilization, self.memory, self.power):
            row.clear()
