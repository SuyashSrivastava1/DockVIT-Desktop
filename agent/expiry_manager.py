"""Container expiry evaluation and scheduled deletion job enqueueing."""

from __future__ import annotations

import logging
from datetime import date

from models.container import ContainerInfo, ExpiryState
from services.supabase_service import SupabaseService

logger = logging.getLogger(__name__)


class ExpiryManager:
    """Evaluates container `end_date` and schedules idempotent DELETE jobs without removing volumes."""

    def __init__(self, warning_days: int = 7) -> None:
        self.warning_days = warning_days

    def annotate_containers(
        self, containers: list[ContainerInfo], today: date | None = None
    ) -> list[ContainerInfo]:
        """Compute `expiry_state` and `days_until_expiry` on each container."""
        ref = today or date.today()
        for c in containers:
            if c.end_date is None:
                c.expiry_state = ExpiryState.UNKNOWN
                c.days_until_expiry = None
                continue
            delta = (c.end_date - ref).days
            c.days_until_expiry = delta
            if delta < 0:
                c.expiry_state = ExpiryState.EXPIRED
            elif delta <= self.warning_days:
                c.expiry_state = ExpiryState.EXPIRING_SOON
            else:
                c.expiry_state = ExpiryState.OK
        return containers

    def get_upcoming_expiries(
        self, containers: list[ContainerInfo], today: date | None = None
    ) -> list[ContainerInfo]:
        """Return containers that are expired or expiring within `warning_days`."""
        self.annotate_containers(containers, today=today)
        return [
            c
            for c in containers
            if c.expiry_state in {ExpiryState.EXPIRING_SOON, ExpiryState.EXPIRED}
        ]

    def process_expired_containers(
        self,
        containers: list[ContainerInfo],
        supabase_service: SupabaseService,
        today: date | None = None,
    ) -> list[str]:
        """Schedule idempotent DELETE jobs for expired containers (volumes are NEVER deleted)."""
        self.annotate_containers(containers, today=today)
        scheduled: list[str] = []
        for c in containers:
            if c.expiry_state == ExpiryState.EXPIRED and c.end_date is not None:
                idem_key = f"expiry-delete:{c.name}:{c.end_date.isoformat()}"
                try:
                    supabase_service.enqueue_container_action_rpc(
                        container_name=c.name,
                        job_type="DELETE",
                        idempotency_key=idem_key,
                        reason=f"Container expired on {c.end_date.isoformat()} (volumes preserved).",
                    )
                    scheduled.append(c.name)
                except Exception as exc:
                    logger.warning("Failed to schedule expiry deletion for '%s': %s", c.name, exc)
        return scheduled
