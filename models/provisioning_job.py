"""Models for provisioning jobs, outcomes, and activity logs."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class JobType(str, Enum):
    CREATE = "CREATE"
    START = "START"
    STOP = "STOP"
    RESTART = "RESTART"
    DELETE = "DELETE"


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    CLAIMED = "CLAIMED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class OutcomeState(str, Enum):
    CONFIRMED = "CONFIRMED"
    UNKNOWN = "UNKNOWN"
    SYNC_FAILED = "SYNC_FAILED"


class ProvisioningJob(BaseModel):
    """Supabase `provisioning_jobs` queue item."""

    id: str
    request_id: str | None = None
    allocation_id: str | None = None
    container_name: str
    job_type: JobType
    status: JobStatus = JobStatus.QUEUED
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str
    claimed_by: str | None = None
    lease_expires_at: datetime | None = None
    attempt_count: int = 0
    max_attempts: int = 3
    result: dict[str, Any] = Field(default_factory=dict)
    outcome_state: OutcomeState = OutcomeState.CONFIRMED
    error_message: str | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ActivityLogEntry(BaseModel):
    """Audit log entry from `activity_logs`."""

    id: str | None = None
    actor_user_id: str | None = None
    actor_email: str | None = None
    actor_role: str | None = None
    action: str
    entity_type: str
    entity_id: str | None = None
    severity: str = "info"
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None
