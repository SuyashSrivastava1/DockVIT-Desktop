"""Summary statistics derived from raw records; free of Qt so they can be tested directly."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from dockvit.core.validation import parse_memory_to_bytes
from dockvit.models.container import ContainerInfo, ExpiryState
from dockvit.models.monitoring import GpuDeviceStats
from dockvit.models.provisioning_job import ActivityLogEntry, JobStatus, ProvisioningJob
from dockvit.models.request import ContainerRequest

EXPIRY_ALERTS = {ExpiryState.EXPIRING_SOON, ExpiryState.EXPIRED}


@dataclass(frozen=True)
class ContainerStats:
    """Container counts plus the CPU and memory limits held by running containers."""

    total: int
    running: int
    expiring: int
    cpu_allocated: float
    ram_allocated_gb: float
    without_cpu_limit: int
    without_ram_limit: int

    @property
    def stopped(self) -> int:
        return self.total - self.running


def _memory_limit_gb(container: ContainerInfo) -> float | None:
    if container.memory_limit:
        try:
            return parse_memory_to_bytes(container.memory_limit) / 1024**3
        except ValueError:
            return None
    return None


def summarize_containers(containers: list[ContainerInfo]) -> ContainerStats:
    running = [c for c in containers if c.status == "running"]
    memory = [_memory_limit_gb(c) for c in running]
    return ContainerStats(
        total=len(containers),
        running=len(running),
        expiring=sum(1 for c in containers if c.expiry_state in EXPIRY_ALERTS),
        cpu_allocated=sum(c.cpu_cores or 0.0 for c in running),
        ram_allocated_gb=sum(value or 0.0 for value in memory),
        without_cpu_limit=sum(1 for c in running if not c.cpu_cores),
        without_ram_limit=sum(1 for value in memory if value is None),
    )


def count_requests(requests: list[ContainerRequest]) -> Counter[str]:
    return Counter(r.status.value for r in requests)


def count_log_severities(logs: list[ActivityLogEntry]) -> Counter[str]:
    return Counter(e.severity.lower() for e in logs)


def count_failed_jobs(jobs: list[ProvisioningJob]) -> int:
    return sum(1 for j in jobs if j.status == JobStatus.FAILED)


@dataclass(frozen=True)
class GpuStats:
    """Totals across every physical GPU."""

    count: int
    average_utilization: float
    memory_used_mb: float
    memory_total_mb: float
    power_draw_w: float
    power_limit_w: float
    hottest: GpuDeviceStats


def summarize_gpus(gpus: list[GpuDeviceStats]) -> GpuStats | None:
    if not gpus:
        return None
    return GpuStats(
        count=len(gpus),
        average_utilization=sum(g.utilization_percent for g in gpus) / len(gpus),
        memory_used_mb=sum(g.memory_used_mb for g in gpus),
        memory_total_mb=sum(g.memory_total_mb for g in gpus),
        power_draw_w=sum(g.power_draw_w for g in gpus),
        power_limit_w=sum(g.power_limit_w for g in gpus),
        hottest=max(gpus, key=lambda g: g.temperature_c),
    )


def percent_of(part: float, whole: float) -> float:
    return part / whole * 100.0 if whole > 0 else 0.0
