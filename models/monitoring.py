"""Models for GPU, system, and agent health monitoring."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class GpuDeviceStats(BaseModel):
    """Live telemetry for a single physical GPU from `nvidia-smi`."""

    index: str
    name: str
    utilization_percent: float
    memory_used_mb: float
    memory_total_mb: float
    temperature_c: float
    power_draw_w: float
    power_limit_w: float
    assigned_containers: list[str] = Field(default_factory=list)


class GpuMonitoringSnapshot(BaseModel):
    """GPU monitoring snapshot; never fabricates metrics when `nvidia-smi` is absent."""

    available: bool
    error: str | None = None
    gpus: list[GpuDeviceStats] = Field(default_factory=list)
    collected_at: datetime | None = None


class SystemStats(BaseModel):
    """Host server resource metrics from `psutil`."""

    cpu_count_logical: int
    cpu_count_physical: int | None = None
    cpu_percent: float
    ram_total_gb: float
    ram_used_gb: float
    ram_available_gb: float
    ram_percent: float
    disk_total_gb: float
    disk_used_gb: float
    disk_free_gb: float
    disk_percent: float
    net_bytes_sent: int
    net_bytes_recv: int
    docker_connected: bool = False
    docker_version: str | None = None
    docker_image_present: bool = False
    collected_at: datetime | None = None


class AgentHealth(BaseModel):
    """Background agent health status."""

    reachable: bool
    device_identifier: str = ""
    hostname: str = ""
    agent_version: str = "1.0.0"
    docker_connected: bool = False
    supabase_connected: bool = False
    pending_sync_count: int = 0
    last_heartbeat: datetime | None = None
    uptime_seconds: float = 0.0
    error: str | None = None
