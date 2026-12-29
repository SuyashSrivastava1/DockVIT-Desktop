"""Models for Docker containers and runtime statistics."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field


class ExpiryState(str, Enum):
    OK = "ok"
    EXPIRING_SOON = "expiring_soon"
    EXPIRED = "expired"
    UNKNOWN = "unknown"


class ContainerInfo(BaseModel):
    """Unified container representation combining Docker state and Supabase metadata."""

    docker_id: str = ""
    name: str
    image: str = "custom-ubuntu-ssh"
    status: str = "unknown"
    cpu_cores: float | None = None
    memory_limit: str | None = None
    shm_size: str | None = None
    cpu_usage_percent: float | None = None
    memory_usage_mb: float | None = None
    memory_limit_mb: float | None = None
    gpu_assignment: str | None = None
    ssh_port: int | None = None
    volumes: list[str] = Field(default_factory=list)
    labels: dict[str, str] = Field(default_factory=dict)
    created_at: datetime | None = None
    end_date: date | None = None
    request_id: str | None = None
    owner_user_id: str | None = None
    expiry_state: ExpiryState = ExpiryState.UNKNOWN
    days_until_expiry: int | None = None
