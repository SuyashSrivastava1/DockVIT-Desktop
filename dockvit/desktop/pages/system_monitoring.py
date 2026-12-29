"""Host and service monitoring page."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QWidget

from dockvit.desktop.formatting import (
    EMPTY,
    format_datetime,
    format_duration,
    format_gb,
    format_rate,
    pluralize,
)
from dockvit.desktop.widgets.cards import Card, KeyValueGrid, StatTile, StatusBadge, make_label
from dockvit.desktop.widgets.charts import TrendCard
from dockvit.desktop.widgets.page import Page
from dockvit.desktop.workers.monitoring import MonitoringSnapshot
from dockvit.models.monitoring import AgentHealth, SystemStats


class _ServiceCard(Card):
    """One service: a state badge and its facts."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.badge = StatusBadge("Checking")
        self.header.addWidget(self.badge)
        self.facts = KeyValueGrid(label_width=120)
        self.body.addWidget(self.facts)
        self.body.addStretch(1)


class SystemMonitoringPage(Page):
    """Displays host CPU, memory, storage, network, Docker, and agent health."""

    def __init__(self, docker_image: str = "custom-ubuntu-ssh", parent: QWidget | None = None) -> None:
        super().__init__("System", "Host resources and the services DockVIT depends on.", parent)
        self._docker_image = docker_image
        self._last_network: tuple[datetime, int, int] | None = None

        self.cpu_tile = StatTile("CPU", with_meter=True)
        self.ram_tile = StatTile("Memory", with_meter=True)
        self.disk_tile = StatTile("Storage", with_meter=True)
        self.net_tile = StatTile("Network traffic")
        self.add_row(self.cpu_tile, self.ram_tile, self.disk_tile, self.net_tile)

        self.cpu_trend = TrendCard("CPU utilisation", height=150)
        self.ram_trend = TrendCard("Memory utilisation", height=150)
        self.add_row(self.cpu_trend, self.ram_trend)

        self.body.addWidget(make_label("Services", "SectionTitle"))
        self.docker_card = _ServiceCard("Docker engine")
        self.agent_card = _ServiceCard("DockVIT agent")
        self.add_row(self.docker_card, self.agent_card)
        self.body.addStretch(1)

    def update_snapshot(self, snapshot: MonitoringSnapshot) -> None:
        s = snapshot.system
        cores = pluralize(s.cpu_count_logical, "logical core")
        if s.cpu_count_physical:
            cores += f", {s.cpu_count_physical} physical"
        self.cpu_tile.set_value(f"{s.cpu_percent:.0f}%", cores, percent=s.cpu_percent)
        self.ram_tile.set_value(
            f"{s.ram_percent:.0f}%",
            f"{format_gb(s.ram_used_gb)} of {format_gb(s.ram_total_gb)}",
            percent=s.ram_percent,
        )
        self.disk_tile.set_value(
            f"{s.disk_percent:.0f}%",
            f"{format_gb(s.disk_used_gb)} of {format_gb(s.disk_total_gb)}",
            percent=s.disk_percent,
        )
        self._update_network(s)
        self.cpu_trend.add_point(s.cpu_percent, s.collected_at)
        self.ram_trend.add_point(s.ram_percent, s.collected_at)
        self._update_docker(s)
        self._update_agent(snapshot.agent)

    def _update_network(self, s: SystemStats) -> None:
        """Show throughput since the previous reading; the counters themselves are totals since boot."""
        received, sent = s.net_bytes_recv, s.net_bytes_sent
        totals = f"Since boot: {format_gb(received / 1024**3)} in, {format_gb(sent / 1024**3)} out"
        rate = EMPTY
        if s.collected_at is not None:
            if self._last_network is not None:
                last_at, last_received, last_sent = self._last_network
                seconds = (s.collected_at - last_at).total_seconds()
                if seconds > 0:
                    rate = format_rate(((received - last_received) + (sent - last_sent)) / seconds)
            self._last_network = (s.collected_at, received, sent)
        self.net_tile.set_value(rate, totals)

    def _update_docker(self, s: SystemStats) -> None:
        self.docker_card.badge.set_status(
            "Connected" if s.docker_connected else "Offline", "ok" if s.docker_connected else "error"
        )
        image_state = "Unknown while Docker is offline"
        if s.docker_connected:
            image_state = "Available" if s.docker_image_present else "Missing: containers cannot be created"
        self.docker_card.facts.set_items(
            [("Version", s.docker_version or ""), ("Base image", self._docker_image), ("Image status", image_state)]
        )

    def _update_agent(self, a: AgentHealth) -> None:
        self.agent_card.badge.set_status("Running" if a.reachable else "Offline", "ok" if a.reachable else "error")
        if not a.reachable:
            self.agent_card.facts.set_items([("Reason", a.error or "The agent did not respond")])
            return
        self.agent_card.facts.set_items(
            [
                ("Host", a.hostname),
                ("Version", a.agent_version),
                ("Uptime", format_duration(a.uptime_seconds)),
                ("Last heartbeat", format_datetime(a.last_heartbeat)),
                ("Waiting to sync", pluralize(a.pending_sync_count, "record")),
            ]
        )
