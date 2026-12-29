"""Reusable card, badge, and GPU telemetry widgets."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from models.monitoring import GpuDeviceStats


class StatusBadge(QLabel):
    """Color-coded status pill."""

    _PALETTE = {
        "ok": ("#064E3B", "#34D399"),
        "running": ("#064E3B", "#34D399"),
        "approved": ("#064E3B", "#34D399"),
        "succeeded": ("#064E3B", "#34D399"),
        "pending": ("#78350F", "#FBBF24"),
        "queued": ("#1E3A8A", "#93C5FD"),
        "claimed": ("#1E3A8A", "#93C5FD"),
        "expiring_soon": ("#78350F", "#FBBF24"),
        "warn": ("#78350F", "#FBBF24"),
        "exited": ("#374151", "#D1D5DB"),
        "stopped": ("#374151", "#D1D5DB"),
        "rejected": ("#7F1D1D", "#FCA5A5"),
        "failed": ("#7F1D1D", "#FCA5A5"),
        "expired": ("#7F1D1D", "#FCA5A5"),
        "error": ("#7F1D1D", "#FCA5A5"),
    }

    def __init__(self, text: str = "", level: str = "ok", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(text, level)

    def set_status(self, text: str, level: str | None = None) -> None:
        self.setText(text)
        key = (level or text).strip().lower()
        bg, fg = self._PALETTE.get(key, ("#1F2937", "#D1D5DB"))
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 10px; "
            "padding: 3px 10px; font-size: 11px; font-weight: 600;"
        )


class HealthPill(StatusBadge):
    """Top-bar connectivity indicator."""

    def set_connected(self, label: str, connected: bool) -> None:
        state = "Connected" if connected else "Offline"
        self.set_status(f"{label}: {state}", "ok" if connected else "error")


class MetricCard(QFrame):
    """Dashboard KPI / resource card."""

    def __init__(self, title: str, value: str = "—", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("CardTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("CardValue")
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setStyleSheet("color: #9CA3AF; font-size: 11px;")

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.subtitle_label)

    def set_value(self, value: str, subtitle: str | None = None) -> None:
        self.value_label.setText(value)
        if subtitle is not None:
            self.subtitle_label.setText(subtitle)


class GpuCard(QFrame):
    """Displays physical GPU telemetry separately from assigned containers."""

    def __init__(self, gpu_index: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.gpu_index = gpu_index
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        self.name_label = QLabel(f"GPU {gpu_index}")
        self.name_label.setObjectName("SectionHeader")
        self.temp_badge = StatusBadge("—", "ok")
        header.addWidget(self.name_label)
        header.addStretch()
        header.addWidget(self.temp_badge)
        layout.addLayout(header)

        self.util_label = QLabel("Live Utilisation: —")
        self.util_bar = QProgressBar()
        self.util_bar.setRange(0, 100)
        layout.addWidget(self.util_label)
        layout.addWidget(self.util_bar)

        self.mem_label = QLabel("Live VRAM: —")
        self.mem_bar = QProgressBar()
        self.mem_bar.setRange(0, 100)
        layout.addWidget(self.mem_label)
        layout.addWidget(self.mem_bar)

        self.power_label = QLabel("Power: —")
        self.power_label.setStyleSheet("color: #9CA3AF; font-size: 12px;")
        layout.addWidget(self.power_label)

        self.assigned_label = QLabel("Assigned Containers (Config): None")
        self.assigned_label.setWordWrap(True)
        self.assigned_label.setStyleSheet("color: #93C5FD; font-size: 12px; padding-top: 4px;")
        layout.addWidget(self.assigned_label)

    def update_stats(self, stats: GpuDeviceStats) -> None:
        self.name_label.setText(f"GPU {stats.index} — {stats.name}")
        temp_level = "ok" if stats.temperature_c < 75 else ("warn" if stats.temperature_c < 85 else "error")
        self.temp_badge.set_status(f"{stats.temperature_c:.0f}°C", temp_level)

        self.util_label.setText(f"Live GPU Utilisation: {stats.utilization_percent:.1f}%")
        self.util_bar.setValue(int(min(100, max(0, stats.utilization_percent))))

        mem_pct = (stats.memory_used_mb / stats.memory_total_mb * 100.0) if stats.memory_total_mb > 0 else 0.0
        self.mem_label.setText(
            f"Live VRAM: {stats.memory_used_mb / 1024:.1f} GB / {stats.memory_total_mb / 1024:.1f} GB ({mem_pct:.1f}%)"
        )
        self.mem_bar.setValue(int(min(100, max(0, mem_pct))))

        self.power_label.setText(f"Power Draw: {stats.power_draw_w:.0f} W / {stats.power_limit_w:.0f} W")
        assigned = ", ".join(stats.assigned_containers) if stats.assigned_containers else "None"
        self.assigned_label.setText(f"Assigned Containers (Config): {assigned}")
