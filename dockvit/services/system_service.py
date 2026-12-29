"""Host system monitoring via psutil."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import psutil

from dockvit.models.monitoring import SystemStats
from dockvit.services.docker_service import DockerService


class SystemService:
    """Collects host CPU, RAM, disk, network, and Docker daemon metrics."""

    def __init__(self, docker_service: DockerService | None = None, docker_image: str = "custom-ubuntu-ssh") -> None:
        self._docker = docker_service
        self._docker_image = docker_image

    def get_system_stats(self) -> SystemStats:
        """Collect current host system metrics."""
        vm = psutil.virtual_memory()
        root_path = "/" if os.name == "posix" else os.path.abspath(os.sep)
        disk = psutil.disk_usage(root_path)
        net = psutil.net_io_counters()

        docker_connected = False
        docker_version: str | None = None
        image_present = False
        if self._docker is not None:
            docker_connected = self._docker.is_available()
            if docker_connected:
                docker_version = self._docker.version()
                try:
                    image_present = self._docker.image_exists(self._docker_image)
                except Exception:
                    image_present = False

        return SystemStats(
            cpu_count_logical=psutil.cpu_count(logical=True) or 1,
            cpu_count_physical=psutil.cpu_count(logical=False),
            cpu_percent=round(psutil.cpu_percent(interval=0.1), 1),
            ram_total_gb=round(vm.total / (1024**3), 2),
            ram_used_gb=round(vm.used / (1024**3), 2),
            ram_available_gb=round(vm.available / (1024**3), 2),
            ram_percent=round(vm.percent, 1),
            disk_total_gb=round(disk.total / (1024**3), 2),
            disk_used_gb=round(disk.used / (1024**3), 2),
            disk_free_gb=round(disk.free / (1024**3), 2),
            disk_percent=round(disk.percent, 1),
            net_bytes_sent=int(net.bytes_sent),
            net_bytes_recv=int(net.bytes_recv),
            docker_connected=docker_connected,
            docker_version=docker_version,
            docker_image_present=image_present,
            collected_at=datetime.now(timezone.utc),
        )
