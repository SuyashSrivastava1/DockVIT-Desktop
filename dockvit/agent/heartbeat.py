"""Periodic agent heartbeat reporter."""

from __future__ import annotations

import logging
import socket
import time
from datetime import datetime, timezone

from dockvit import __version__
from dockvit.models.monitoring import AgentHealth
from dockvit.services.docker_service import DockerService
from dockvit.services.gpu_service import GpuService
from dockvit.services.supabase_service import SupabaseService, SupabaseUnavailableError
from dockvit.services.system_service import SystemService

logger = logging.getLogger(__name__)


class HeartbeatReporter:
    """Builds and sends periodic controller heartbeats to Supabase."""

    def __init__(
        self,
        device_identifier: str,
        docker_service: DockerService,
        system_service: SystemService,
        gpu_service: GpuService,
        supabase_service: SupabaseService,
    ) -> None:
        self.device_identifier = device_identifier
        self.docker = docker_service
        self.system = system_service
        self.gpu = gpu_service
        self.supabase = supabase_service
        self._start_time = time.monotonic()
        self.last_heartbeat: datetime | None = None

    def current_health(self, pending_sync_count: int = 0) -> AgentHealth:
        return AgentHealth(
            reachable=True,
            device_identifier=self.device_identifier,
            hostname=socket.gethostname(),
            agent_version=__version__,
            docker_connected=self.docker.is_available(),
            supabase_connected=self.supabase.ping(),
            pending_sync_count=pending_sync_count,
            last_heartbeat=self.last_heartbeat,
            uptime_seconds=round(time.monotonic() - self._start_time, 1),
        )

    def send_once(self, pending_sync_count: int = 0) -> bool:
        health = self.current_health(pending_sync_count=pending_sync_count)
        sys_stats = self.system.get_system_stats()
        containers = self.docker.list_containers(all_containers=True) if health.docker_connected else []
        gpu_snap = self.gpu.get_gpu_snapshot(containers=containers)
        try:
            self.supabase.send_heartbeat_rpc(
                health=health,
                system_metrics=sys_stats.model_dump(mode="json"),
                gpu_metrics=[g.model_dump(mode="json") for g in gpu_snap.gpus],
            )
            self.last_heartbeat = datetime.now(timezone.utc)
            return True
        except SupabaseUnavailableError as exc:
            logger.debug("Heartbeat skipped (Supabase unavailable): %s", exc)
            return False
