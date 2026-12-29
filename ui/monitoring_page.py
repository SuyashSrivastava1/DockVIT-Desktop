"""GPU Monitoring and System Monitoring pages."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ui.widgets.cards import GpuCard, MetricCard, StatusBadge
from ui.widgets.charts import SparklineChart
from workers.monitoring_worker import MonitoringSnapshot


class GpuMonitoringPage(QWidget):
    """Displays GPU 0 and GPU 1 telemetry separately from container assignments."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        header = QLabel("GPU Monitoring (NVIDIA H100)")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        self.status_banner = QLabel(
            "Distinguishes configured container GPU assignments from live nvidia-smi utilisation and VRAM."
        )
        self.status_banner.setStyleSheet("color: #9CA3AF;")
        self.status_banner.setWordWrap(True)
        root.addWidget(self.status_banner)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)
        self.gpu0_card = GpuCard("0")
        self.gpu1_card = GpuCard("1")
        cards_row.addWidget(self.gpu0_card)
        cards_row.addWidget(self.gpu1_card)
        root.addLayout(cards_row)
        root.addStretch()

    def update_snapshot(self, snapshot: MonitoringSnapshot) -> None:
        gpu = snapshot.gpu
        if not gpu.available:
            self.status_banner.setText(
                f"NVIDIA Monitoring Unavailable: {gpu.error or 'nvidia-smi not accessible'}"
            )
            self.status_banner.setStyleSheet("color: #FCA5A5; font-weight: 600;")
            return

        self.status_banner.setText(
            "Live telemetry from nvidia-smi. Multiple containers may share a physical GPU."
        )
        self.status_banner.setStyleSheet("color: #9CA3AF;")
        for dev in gpu.gpus:
            if dev.index == "0":
                self.gpu0_card.update_stats(dev)
            elif dev.index == "1":
                self.gpu1_card.update_stats(dev)


class SystemMonitoringPage(QWidget):
    """Displays host CPU, RAM, disk, network, Docker daemon, and Agent health."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        header = QLabel("System & Daemon Monitoring")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.card_cpu = MetricCard("CPU", "—", "")
        self.card_ram = MetricCard("RAM", "—", "")
        self.card_disk = MetricCard("Storage", "—", "")
        self.card_net = MetricCard("Network I/O", "—", "")
        grid.addWidget(self.card_cpu, 0, 0)
        grid.addWidget(self.card_ram, 0, 1)
        grid.addWidget(self.card_disk, 0, 2)
        grid.addWidget(self.card_net, 0, 3)

        self.cpu_spark = SparklineChart("#3B82F6")
        self.ram_spark = SparklineChart("#10B981")
        grid.addWidget(self.cpu_spark, 1, 0)
        grid.addWidget(self.ram_spark, 1, 1)
        root.addLayout(grid)

        daemon_card = QFrame()
        daemon_card.setObjectName("Card")
        d_layout = QVBoxLayout(daemon_card)
        d_layout.setContentsMargins(16, 14, 16, 14)
        d_layout.setSpacing(8)
        d_title = QLabel("Local Infrastructure Health")
        d_title.setObjectName("SectionHeader")
        d_layout.addWidget(d_title)

        self.docker_badge = StatusBadge("Docker: Unknown", "warn")
        self.image_badge = StatusBadge("Image custom-ubuntu-ssh: Unknown", "warn")
        self.agent_badge = StatusBadge("Agent: Unknown", "warn")
        d_layout.addWidget(self.docker_badge)
        d_layout.addWidget(self.image_badge)
        d_layout.addWidget(self.agent_badge)
        root.addWidget(daemon_card)
        root.addStretch()

    def update_snapshot(self, snapshot: MonitoringSnapshot) -> None:
        s = snapshot.system
        self.card_cpu.set_value(
            f"{s.cpu_percent:.1f}%",
            f"{s.cpu_count_logical} logical / {s.cpu_count_physical or '?'} physical",
        )
        self.card_ram.set_value(
            f"{s.ram_used_gb:.1f} / {s.ram_total_gb:.1f} GB",
            f"{s.ram_available_gb:.1f} GB available ({s.ram_percent:.1f}%)",
        )
        self.card_disk.set_value(
            f"{s.disk_used_gb:.1f} / {s.disk_total_gb:.1f} GB",
            f"{s.disk_free_gb:.1f} GB free ({s.disk_percent:.1f}%)",
        )
        self.card_net.set_value(
            f"↓ {s.net_bytes_recv / (1024**3):.2f} GB",
            f"↑ {s.net_bytes_sent / (1024**3):.2f} GB sent",
        )
        self.cpu_spark.add_point(s.cpu_percent)
        self.ram_spark.add_point(s.ram_percent)

        self.docker_badge.set_status(
            f"Docker Daemon: Connected (v{s.docker_version or '?'})" if s.docker_connected else "Docker Daemon: Disconnected",
            "ok" if s.docker_connected else "error",
        )
        self.image_badge.set_status(
            "Base Image custom-ubuntu-ssh: Present" if s.docker_image_present else "Base Image custom-ubuntu-ssh: Missing",
            "ok" if s.docker_image_present else "warn",
        )
        a = snapshot.agent
        self.agent_badge.set_status(
            f"DockVIT Agent: Reachable ({a.hostname}, pending sync={a.pending_sync_count})"
            if a.reachable
            else f"DockVIT Agent: Offline ({a.error or 'not running'})",
            "ok" if a.reachable else "warn",
        )
