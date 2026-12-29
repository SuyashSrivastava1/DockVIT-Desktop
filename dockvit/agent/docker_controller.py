"""Allowlisted Docker & monitoring controller for the DockVIT Agent."""

from __future__ import annotations

import logging
from typing import Any

from dockvit.models.ipc import IpcOperation, IpcResponse
from dockvit.models.monitoring import AgentHealth
from dockvit.services.docker_service import DockerService
from dockvit.services.gpu_service import GpuService
from dockvit.services.provisioning_service import ProvisioningService
from dockvit.services.system_service import SystemService
from dockvit.core.validation import ProvisioningConfig, validate_container_name

logger = logging.getLogger(__name__)


class DockerController:
    """Executes strictly allowlisted operations on behalf of the Agent."""

    def __init__(
        self,
        docker_service: DockerService,
        provisioning_service: ProvisioningService,
        gpu_service: GpuService,
        system_service: SystemService,
        health_provider: Any = None,
    ) -> None:
        self.docker = docker_service
        self.provisioning = provisioning_service
        self.gpu = gpu_service
        self.system = system_service
        self._health_provider = health_provider

    def dispatch(self, operation: IpcOperation, params: dict[str, Any]) -> IpcResponse:
        """Dispatch an allowlisted IPC operation."""
        try:
            if operation == IpcOperation.LIST_CONTAINERS:
                include_stats = bool(params.get("include_stats", False))
                containers = self.docker.list_containers(all_containers=True, include_stats=include_stats)
                return IpcResponse(ok=True, data=[c.model_dump(mode="json") for c in containers])

            if operation == IpcOperation.INSPECT_CONTAINER:
                name = validate_container_name(str(params.get("name", "")))
                info = self.docker.inspect_container(name, include_stats=bool(params.get("include_stats", True)))
                return IpcResponse(ok=True, data=info.model_dump(mode="json"))

            if operation == IpcOperation.CREATE_CONTAINER:
                cfg = ProvisioningConfig(
                    employee_id=str(params.get("employee_id", "")),
                    cpu_cores=int(params.get("cpu_cores", 0)),
                    ram=str(params.get("ram", "")),
                    shm=str(params.get("shm", "")),
                    gpu_id=str(params.get("gpu_id", "")),  # type: ignore[arg-type]
                )
                res = self.provisioning.provision_container(cfg, request_id=params.get("request_id"))
                return IpcResponse(
                    ok=res.success,
                    data=res.container.model_dump(mode="json") if res.container else None,
                    error=res.error_message,
                    error_code=res.outcome_state.value,
                )

            if operation == IpcOperation.START_CONTAINER:
                name = validate_container_name(str(params.get("name", "")))
                info = self.docker.start_container(name)
                return IpcResponse(ok=True, data=info.model_dump(mode="json"))

            if operation == IpcOperation.STOP_CONTAINER:
                name = validate_container_name(str(params.get("name", "")))
                info = self.docker.stop_container(name)
                return IpcResponse(ok=True, data=info.model_dump(mode="json"))

            if operation == IpcOperation.RESTART_CONTAINER:
                name = validate_container_name(str(params.get("name", "")))
                info = self.docker.restart_container(name)
                return IpcResponse(ok=True, data=info.model_dump(mode="json"))

            if operation == IpcOperation.DELETE_CONTAINER:
                name = validate_container_name(str(params.get("name", "")))
                self.docker.delete_container(name, force=bool(params.get("force", True)))
                return IpcResponse(ok=True, data={"deleted": name, "volumes_preserved": True})

            if operation == IpcOperation.GET_CONTAINER_LOGS:
                name = validate_container_name(str(params.get("name", "")))
                tail = min(max(int(params.get("tail", 200)), 1), 2000)
                logs = self.docker.get_container_logs(name, tail=tail)
                return IpcResponse(ok=True, data={"name": name, "logs": logs})

            if operation == IpcOperation.GET_SYSTEM_STATS:
                stats = self.system.get_system_stats()
                return IpcResponse(ok=True, data=stats.model_dump(mode="json"))

            if operation == IpcOperation.GET_GPU_STATS:
                containers = self.docker.list_containers(all_containers=True) if self.docker.is_available() else []
                snap = self.gpu.get_gpu_snapshot(containers=containers)
                return IpcResponse(ok=True, data=snap.model_dump(mode="json"))

            if operation == IpcOperation.GET_AGENT_HEALTH:
                health = (
                    self._health_provider()
                    if self._health_provider is not None
                    else AgentHealth(reachable=True, docker_connected=self.docker.is_available())
                )
                return IpcResponse(ok=True, data=health.model_dump(mode="json"))

            return IpcResponse(ok=False, error=f"Operation '{operation}' is not allowlisted.", error_code="FORBIDDEN")
        except Exception as exc:
            logger.exception("IPC operation %s failed", operation)
            return IpcResponse(ok=False, error=str(exc), error_code=type(exc).__name__)
