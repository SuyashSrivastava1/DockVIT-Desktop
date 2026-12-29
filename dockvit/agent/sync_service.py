"""Docker-to-Supabase state reconciliation service."""

from __future__ import annotations

import logging

from dockvit.services.docker_service import DockerService, DockerUnavailableError
from dockvit.services.supabase_service import SupabaseService, SupabaseUnavailableError

logger = logging.getLogger(__name__)


class SyncService:
    """Reconciles actual Docker container state (source of truth) with Supabase."""

    def __init__(self, docker_service: DockerService, supabase_service: SupabaseService) -> None:
        self.docker = docker_service
        self.supabase = supabase_service

    def reconcile_containers(self) -> int:
        """Inspect all local Docker containers and sync their state to Supabase."""
        try:
            containers = self.docker.list_containers(all_containers=True, include_stats=False)
        except DockerUnavailableError as exc:
            logger.warning("Skipping container reconciliation (Docker unavailable): %s", exc)
            return 0

        synced = 0
        for c in containers:
            try:
                self.supabase.sync_container_state(c)
                synced += 1
            except SupabaseUnavailableError as exc:
                logger.warning("Failed to sync container '%s' to Supabase: %s", c.name, exc)
                break
        return synced
