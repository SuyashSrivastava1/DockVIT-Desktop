"""Strict allowlisted IPC protocol between DockVIT Desktop and DockVIT Agent."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class IpcOperation(str, Enum):
    """Strict allowlist of operations the GUI may request from the Agent."""

    LIST_CONTAINERS = "LIST_CONTAINERS"
    INSPECT_CONTAINER = "INSPECT_CONTAINER"
    CREATE_CONTAINER = "CREATE_CONTAINER"
    START_CONTAINER = "START_CONTAINER"
    STOP_CONTAINER = "STOP_CONTAINER"
    RESTART_CONTAINER = "RESTART_CONTAINER"
    DELETE_CONTAINER = "DELETE_CONTAINER"
    GET_CONTAINER_LOGS = "GET_CONTAINER_LOGS"
    GET_SYSTEM_STATS = "GET_SYSTEM_STATS"
    GET_GPU_STATS = "GET_GPU_STATS"
    GET_AGENT_HEALTH = "GET_AGENT_HEALTH"


class IpcRequest(BaseModel):
    """Structured JSON IPC request."""

    operation: IpcOperation
    token: str = Field(..., min_length=16)
    params: dict[str, Any] = Field(default_factory=dict)


class IpcResponse(BaseModel):
    """Structured JSON IPC response."""

    ok: bool
    data: Any = None
    error: str | None = None
    error_code: str | None = None
