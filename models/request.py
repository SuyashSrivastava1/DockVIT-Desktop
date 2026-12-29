"""Models for employee container requests and resource allocations."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class RequestStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ContainerRequest(BaseModel):
    """Employee container request record from Supabase `container_requests`."""

    id: str
    requester_user_id: str | None = None
    employee_id: str
    full_name: str
    mobile_number: str = ""
    institutional_email: str
    purpose_of_usage: str
    expected_outcome: str = ""
    storage_required: str = ""
    ram_required: str = ""
    gpu_performance_required: str = ""
    python_packages: str = ""
    start_date: date = Field(..., alias="start_date")
    end_date: date = Field(..., alias="end_date")
    status: RequestStatus = RequestStatus.PENDING
    admin_notes: str = ""
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class ResourceAllocation(BaseModel):
    """Administrator-approved resource allocation record."""

    id: str | None = None
    request_id: str
    employee_id: str
    cpu_cores: int = Field(..., ge=1)
    ram_limit: str
    shm_size: str
    gpu_id: Literal["0", "1"]
    allocated_by: str | None = None
    allocated_at: datetime | None = None
