"""Dashboard page showing KPIs, resource trends, connectivity, and recent activity."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.container import ExpiryState
from models.provisioning_job import ActivityLogEntry, JobStatus, ProvisioningJob
from models.request import ContainerRequest, RequestStatus
from ui.widgets.cards import MetricCard, StatusBadge
from ui.widgets.charts import SparklineChart
from workers.monitoring_worker import MonitoringSnapshot


class DashboardPage(QWidget):
    """Overview dashboard for DockVIT."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        header = QLabel("Dashboard")
        header.setObjectName("PageHeader")
        root.addWidget(header)

        # Row 1: Container & Request KPIs
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(12)
        self.card_running = MetricCard("Running Containers", "0", "Active Docker workloads")
        self.card_stopped = MetricCard("Stopped Containers", "0", "Exited / paused")
        self.card_pending = MetricCard("Pending Requests", "0", "Awaiting professor review")
        self.card_failed = MetricCard("Failed Jobs", "0", "Requires attention")
        kpi_grid.addWidget(self.card_running, 0, 0)
        kpi_grid.addWidget(self.card_stopped, 0, 1)
        kpi_grid.addWidget(self.card_pending, 0, 2)
        kpi_grid.addWidget(self.card_failed, 0, 3)
        root.addLayout(kpi_grid)

        # Row 2: Host & GPU Utilisation + Sparklines
        res_grid = QGridLayout()
        res_grid.setSpacing(12)
        self.card_cpu = MetricCard("CPU Utilisation", "—", "Host cores")
        self.card_ram = MetricCard("RAM Utilisation", "—", "Host memory")
        self.card_disk = MetricCard("Disk Utilisation", "—", "Root storage")
        self.card_gpu0 = MetricCard("GPU 0 Utilisation", "—", "NVIDIA H100")
        self.card_gpu1 = MetricCard("GPU 1 Utilisation", "—", "NVIDIA H100")
        res_grid.addWidget(self.card_cpu, 0, 0)
        res_grid.addWidget(self.card_ram, 0, 1)
        res_grid.addWidget(self.card_disk, 0, 2)
        res_grid.addWidget(self.card_gpu0, 0, 3)
        res_grid.addWidget(self.card_gpu1, 0, 4)

        self.cpu_spark = SparklineChart("#3B82F6")
        self.ram_spark = SparklineChart("#10B981")
        self.gpu0_spark = SparklineChart("#F59E0B")
        self.gpu1_spark = SparklineChart("#8B5CF6")
        res_grid.addWidget(self.cpu_spark, 1, 0)
        res_grid.addWidget(self.ram_spark, 1, 1)
        res_grid.addWidget(QLabel(""), 1, 2)
        res_grid.addWidget(self.gpu0_spark, 1, 3)
        res_grid.addWidget(self.gpu1_spark, 1, 4)
        root.addLayout(res_grid)

        # Row 3: Upcoming Expiries + Recent Activity
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)

        exp_frame = QFrame()
        exp_frame.setObjectName("Card")
        exp_layout = QVBoxLayout(exp_frame)
        exp_layout.setContentsMargins(14, 12, 14, 12)
        exp_title = QLabel("Upcoming Container Expiries")
        exp_title.setObjectName("SectionHeader")
        self.exp_label = QLabel("No containers expiring soon.")
        self.exp_label.setWordWrap(True)
        self.exp_label.setStyleSheet("color: #9CA3AF;")
        exp_layout.addWidget(exp_title)
        exp_layout.addWidget(self.exp_label)
        exp_layout.addStretch()
        bottom_row.addWidget(exp_frame, 1)

        act_frame = QFrame()
        act_frame.setObjectName("Card")
        act_layout = QVBoxLayout(act_frame)
        act_layout.setContentsMargins(14, 12, 14, 12)
        act_title = QLabel("Recent Administrative Activity")
        act_title.setObjectName("SectionHeader")
        act_layout.addWidget(act_title)

        self.activity_table = QTableWidget(0, 4)
        self.activity_table.setHorizontalHeaderLabels(["Time", "Actor", "Action", "Entity"])
        self.activity_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.activity_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.activity_table.verticalHeader().setVisible(False)
        act_layout.addWidget(self.activity_table)
        bottom_row.addWidget(act_frame, 2)

        root.addLayout(bottom_row, 1)

    def update_data(
        self,
        snapshot: MonitoringSnapshot,
        requests: list[ContainerRequest],
        jobs: list[ProvisioningJob],
        logs: list[ActivityLogEntry],
    ) -> None:
        running = sum(1 for c in snapshot.containers if c.status == "running")
        stopped = sum(1 for c in snapshot.containers if c.status != "running")
        pending = sum(1 for r in requests if r.status == RequestStatus.PENDING)
        failed = sum(1 for j in jobs if j.status == JobStatus.FAILED)

        self.card_running.set_value(str(running))
        self.card_stopped.set_value(str(stopped))
        self.card_pending.set_value(str(pending))
        self.card_failed.set_value(str(failed))

        s = snapshot.system
        self.card_cpu.set_value(f"{s.cpu_percent:.1f}%", f"{s.cpu_count_logical} logical cores")
        self.card_ram.set_value(f"{s.ram_percent:.1f}%", f"{s.ram_used_gb:.1f} / {s.ram_total_gb:.1f} GB")
        self.card_disk.set_value(f"{s.disk_percent:.1f}%", f"{s.disk_free_gb:.1f} GB free")
        self.cpu_spark.add_point(s.cpu_percent)
        self.ram_spark.add_point(s.ram_percent)

        if snapshot.gpu.available and snapshot.gpu.gpus:
            g0 = next((g for g in snapshot.gpu.gpus if g.index == "0"), None)
            g1 = next((g for g in snapshot.gpu.gpus if g.index == "1"), None)
            if g0:
                self.card_gpu0.set_value(f"{g0.utilization_percent:.0f}%", f"{g0.temperature_c:.0f}°C | {len(g0.assigned_containers)} assigned")
                self.gpu0_spark.add_point(g0.utilization_percent)
            if g1:
                self.card_gpu1.set_value(f"{g1.utilization_percent:.0f}%", f"{g1.temperature_c:.0f}°C | {len(g1.assigned_containers)} assigned")
                self.gpu1_spark.add_point(g1.utilization_percent)
        else:
            self.card_gpu0.set_value("N/A", "nvidia-smi unavailable")
            self.card_gpu1.set_value("N/A", "nvidia-smi unavailable")

        expiring = [
            c for c in snapshot.containers if c.expiry_state in {ExpiryState.EXPIRING_SOON, ExpiryState.EXPIRED}
        ]
        if expiring:
            lines = [
                f"• {c.name}: {c.end_date} ({c.expiry_state.value.replace('_', ' ')})"
                for c in expiring[:8]
            ]
            self.exp_label.setText("\n".join(lines))
        else:
            self.exp_label.setText("No containers expiring within warning window.")

        self.activity_table.setRowCount(min(10, len(logs)))
        for row_idx, entry in enumerate(logs[:10]):
            ts = entry.created_at.strftime("%Y-%m-%d %H:%M") if entry.created_at else "—"
            self.activity_table.setItem(row_idx, 0, QTableWidgetItem(ts))
            self.activity_table.setItem(row_idx, 1, QTableWidgetItem(entry.actor_email or entry.actor_role or "system"))
            self.activity_table.setItem(row_idx, 2, QTableWidgetItem(entry.action))
            self.activity_table.setItem(row_idx, 3, QTableWidgetItem(f"{entry.entity_type}:{entry.entity_id or ''}"))
