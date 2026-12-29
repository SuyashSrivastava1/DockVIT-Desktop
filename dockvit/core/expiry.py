"""Container expiry evaluation shared by the agent and the desktop."""

from __future__ import annotations

from datetime import date

from dockvit.models.container import ContainerInfo, ExpiryState
from dockvit.models.request import ContainerRequest


def annotate_expiry(
    containers: list[ContainerInfo], warning_days: int, today: date | None = None
) -> list[ContainerInfo]:
    """Compute `expiry_state` and `days_until_expiry` on each container, in place."""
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
        elif delta <= warning_days:
            c.expiry_state = ExpiryState.EXPIRING_SOON
        else:
            c.expiry_state = ExpiryState.OK
    return containers


def with_request_expiry(
    containers: list[ContainerInfo],
    requests: list[ContainerRequest],
    warning_days: int,
    today: date | None = None,
) -> list[ContainerInfo]:
    """Return copies whose missing `end_date` comes from the request each was created for.

    Docker does not record an end date, so without this the desktop could never show expiries.
    Display only: the agent's scheduled deletions do not use it.
    """
    end_dates = {r.id: r.end_date for r in requests}
    resolved = [
        c.model_copy(update={"end_date": c.end_date or end_dates.get(c.request_id or "")}) for c in containers
    ]
    return annotate_expiry(resolved, warning_days, today)
