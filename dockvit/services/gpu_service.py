"""GPU monitoring via nvidia-smi (never fabricates data when unavailable)."""

from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from typing import Callable

from dockvit.models.container import ContainerInfo
from dockvit.models.monitoring import GpuDeviceStats, GpuMonitoringSnapshot

_NVIDIA_SMI_ARGS = [
    "nvidia-smi",
    "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,power.limit",
    "--format=csv,noheader,nounits",
]


class GpuService:
    """Queries physical NVIDIA GPUs using `nvidia-smi`."""

    def __init__(self, runner: Callable[..., subprocess.CompletedProcess[str]] | None = None) -> None:
        self._runner = runner or subprocess.run

    def get_gpu_snapshot(
        self, containers: list[ContainerInfo] | None = None
    ) -> GpuMonitoringSnapshot:
        """Return live GPU telemetry joined with configured container GPU assignments."""
        now = datetime.now(timezone.utc)
        assigned_map: dict[str, list[str]] = {}
        for c in containers or []:
            if c.gpu_assignment is not None:
                for gpu_idx in str(c.gpu_assignment).split(","):
                    idx = gpu_idx.strip()
                    if idx:
                        assigned_map.setdefault(idx, []).append(c.name)

        try:
            proc = self._runner(
                _NVIDIA_SMI_ARGS,
                capture_output=True,
                text=True,
                timeout=10,
                shell=False,
                check=False,
            )
        except FileNotFoundError:
            return GpuMonitoringSnapshot(
                available=False,
                error="nvidia-smi not found on this system.",
                gpus=[],
                collected_at=now,
            )
        except subprocess.TimeoutExpired:
            return GpuMonitoringSnapshot(
                available=False,
                error="nvidia-smi timed out after 10s.",
                gpus=[],
                collected_at=now,
            )
        except Exception as exc:
            return GpuMonitoringSnapshot(
                available=False,
                error=f"nvidia-smi execution failed: {exc}",
                gpus=[],
                collected_at=now,
            )

        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip() or f"exit code {proc.returncode}"
            return GpuMonitoringSnapshot(
                available=False,
                error=f"nvidia-smi error: {err}",
                gpus=[],
                collected_at=now,
            )

        gpus: list[GpuDeviceStats] = []
        for raw_line in (proc.stdout or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 8:
                continue
            idx = parts[0]
            gpus.append(
                GpuDeviceStats(
                    index=idx,
                    name=parts[1],
                    utilization_percent=self._safe_float(parts[2]),
                    memory_used_mb=self._safe_float(parts[3]),
                    memory_total_mb=self._safe_float(parts[4]),
                    temperature_c=self._safe_float(parts[5]),
                    power_draw_w=self._safe_float(parts[6]),
                    power_limit_w=self._safe_float(parts[7]),
                    assigned_containers=assigned_map.get(idx, []),
                )
            )

        if not gpus:
            return GpuMonitoringSnapshot(
                available=False,
                error="nvidia-smi returned no GPU rows.",
                gpus=[],
                collected_at=now,
            )

        return GpuMonitoringSnapshot(available=True, error=None, gpus=gpus, collected_at=now)

    @staticmethod
    def _safe_float(val: str) -> float:
        try:
            return float(val)
        except ValueError:
            return 0.0
