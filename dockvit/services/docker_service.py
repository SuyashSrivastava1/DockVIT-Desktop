"""Docker SDK integration for DockVIT."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import docker
from docker.errors import APIError, DockerException, NotFound

from dockvit.models.container import ContainerInfo

logger = logging.getLogger(__name__)


class DockerUnavailableError(RuntimeError):
    """Raised when the local Docker daemon cannot be reached."""


class ContainerNotFoundError(LookupError):
    """Raised when a requested Docker container does not exist."""


class ContainerAlreadyExistsError(FileExistsError):
    """Raised when a container with the same name already exists."""


class ImageNotFoundError(LookupError):
    """Raised when the required Docker image is missing locally."""


class PortConflictError(RuntimeError):
    """Raised when the requested host SSH port is already bound."""


class DockerOperationError(RuntimeError):
    """Raised when a Docker lifecycle operation fails."""


class DockerService:
    """Manages local Docker containers via the Docker SDK for Python."""

    def __init__(self, client: Any | None = None) -> None:
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                self._client = docker.from_env()
            except DockerException as exc:
                raise DockerUnavailableError(f"Docker daemon is unavailable: {exc}") from exc
        return self._client

    def ping(self) -> bool:
        """Return True if Docker daemon responds to ping."""
        try:
            return bool(self._get_client().ping())
        except DockerException as exc:
            raise DockerUnavailableError(f"Docker daemon ping failed: {exc}") from exc

    def is_available(self) -> bool:
        """Non-throwing Docker availability check."""
        try:
            return self.ping()
        except DockerUnavailableError:
            return False

    def version(self) -> str | None:
        """Return Docker Engine version string or None if unavailable."""
        try:
            info = self._get_client().version()
            return str(info.get("Version", "")) or None
        except DockerException:
            return None

    def image_exists(self, image_name: str) -> bool:
        """Check whether the given Docker image exists locally."""
        try:
            self._get_client().images.get(image_name)
            return True
        except NotFound:
            return False
        except DockerException as exc:
            raise DockerUnavailableError(f"Failed to check image '{image_name}': {exc}") from exc

    def container_exists(self, name: str) -> bool:
        """Exact container existence check (never uses regex matching)."""
        try:
            self._get_client().containers.get(name)
            return True
        except NotFound:
            return False
        except DockerException as exc:
            raise DockerUnavailableError(f"Failed to inspect container '{name}': {exc}") from exc

    def inspect_container(self, name: str, include_stats: bool = False) -> ContainerInfo:
        """Inspect a single container by exact name or ID."""
        try:
            container = self._get_client().containers.get(name)
        except NotFound as exc:
            raise ContainerNotFoundError(f"Container '{name}' not found.") from exc
        except DockerException as exc:
            raise DockerUnavailableError(f"Failed to inspect container '{name}': {exc}") from exc

        return self._to_container_info(container, include_stats=include_stats)

    def list_containers(
        self, all_containers: bool = True, include_stats: bool = False
    ) -> list[ContainerInfo]:
        """List Docker containers."""
        try:
            containers = self._get_client().containers.list(all=all_containers)
        except DockerException as exc:
            raise DockerUnavailableError(f"Failed to list containers: {exc}") from exc

        return [self._to_container_info(c, include_stats=include_stats) for c in containers]

    def get_used_host_ports(self) -> set[int]:
        """Return all host TCP ports currently bound by any Docker container."""
        ports: set[int] = set()
        for c in self.list_containers(all_containers=True, include_stats=False):
            if c.ssh_port is not None:
                ports.add(c.ssh_port)
        return ports

    def start_container(self, name: str) -> ContainerInfo:
        """Start a stopped container and return its updated state."""
        try:
            container = self._get_client().containers.get(name)
            container.start()
            container.reload()
            return self._to_container_info(container)
        except NotFound as exc:
            raise ContainerNotFoundError(f"Container '{name}' not found.") from exc
        except (APIError, DockerException) as exc:
            raise DockerOperationError(f"Failed to start container '{name}': {exc}") from exc

    def stop_container(self, name: str, timeout: int = 10) -> ContainerInfo:
        """Stop a running container and return its updated state."""
        try:
            container = self._get_client().containers.get(name)
            container.stop(timeout=timeout)
            container.reload()
            return self._to_container_info(container)
        except NotFound as exc:
            raise ContainerNotFoundError(f"Container '{name}' not found.") from exc
        except (APIError, DockerException) as exc:
            raise DockerOperationError(f"Failed to stop container '{name}': {exc}") from exc

    def restart_container(self, name: str, timeout: int = 10) -> ContainerInfo:
        """Restart a container and return its updated state."""
        try:
            container = self._get_client().containers.get(name)
            container.restart(timeout=timeout)
            container.reload()
            return self._to_container_info(container)
        except NotFound as exc:
            raise ContainerNotFoundError(f"Container '{name}' not found.") from exc
        except (APIError, DockerException) as exc:
            raise DockerOperationError(f"Failed to restart container '{name}': {exc}") from exc

    def delete_container(self, name: str, force: bool = True) -> None:
        """Delete a container WITHOUT removing persistent volumes (`v=False`)."""
        try:
            container = self._get_client().containers.get(name)
            container.remove(force=force, v=False)
        except NotFound as exc:
            raise ContainerNotFoundError(f"Container '{name}' not found.") from exc
        except (APIError, DockerException) as exc:
            raise DockerOperationError(f"Failed to delete container '{name}': {exc}") from exc

    def get_container_logs(self, name: str, tail: int = 200) -> str:
        """Fetch recent stdout/stderr logs from a container."""
        try:
            container = self._get_client().containers.get(name)
            raw = container.logs(tail=tail, timestamps=True)
            if isinstance(raw, bytes):
                return raw.decode("utf-8", errors="replace")
            return str(raw)
        except NotFound as exc:
            raise ContainerNotFoundError(f"Container '{name}' not found.") from exc
        except (APIError, DockerException) as exc:
            raise DockerOperationError(f"Failed to read logs for '{name}': {exc}") from exc

    def _to_container_info(self, container: Any, include_stats: bool = False) -> ContainerInfo:
        attrs: dict[str, Any] = getattr(container, "attrs", {}) or {}
        config: dict[str, Any] = attrs.get("Config", {}) or {}
        host_config: dict[str, Any] = attrs.get("HostConfig", {}) or {}
        network_settings: dict[str, Any] = attrs.get("NetworkSettings", {}) or {}
        labels: dict[str, str] = config.get("Labels") or {}

        # CPU cores from NanoCpus
        nano_cpus = host_config.get("NanoCpus") or 0
        cpu_cores = round(nano_cpus / 1_000_000_000, 2) if nano_cpus else None

        # Memory limit
        mem_bytes = host_config.get("Memory") or 0
        memory_limit = f"{mem_bytes // (1024**3)}g" if mem_bytes >= 1024**3 else (
            f"{mem_bytes // (1024**2)}m" if mem_bytes else None
        )
        shm_bytes = host_config.get("ShmSize") or 0
        shm_size = f"{shm_bytes // (1024**3)}g" if shm_bytes >= 1024**3 else (
            f"{shm_bytes // (1024**2)}m" if shm_bytes else None
        )

        # GPU assignment from DeviceRequests or label
        gpu_assignment = labels.get("dockvit.gpu")
        if not gpu_assignment:
            for req in host_config.get("DeviceRequests") or []:
                if req.get("Driver") == "nvidia" or "gpu" in (req.get("Capabilities") or [[]])[0]:
                    device_ids = req.get("DeviceIDs") or []
                    if device_ids:
                        gpu_assignment = ",".join(str(d) for d in device_ids)
                    elif req.get("Count") == -1:
                        gpu_assignment = "all"

        # SSH host port
        ssh_port: int | None = None
        ports = network_settings.get("Ports") or host_config.get("PortBindings") or {}
        bindings = ports.get("22/tcp") or []
        if bindings and isinstance(bindings, list) and bindings[0].get("HostPort"):
            try:
                ssh_port = int(bindings[0]["HostPort"])
            except (TypeError, ValueError):
                ssh_port = None
        if ssh_port is None and str(getattr(container, "name", "")).isdigit():
            ssh_port = int(container.name)

        # Volumes
        volumes: list[str] = []
        for mount in attrs.get("Mounts") or []:
            src = mount.get("Name") or mount.get("Source") or ""
            dst = mount.get("Destination") or ""
            if src and dst:
                volumes.append(f"{src}:{dst}")

        # Created timestamp
        created_at: datetime | None = None
        created_raw = attrs.get("Created")
        if isinstance(created_raw, str) and created_raw:
            try:
                created_at = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
            except ValueError:
                created_at = None

        cpu_pct: float | None = None
        mem_used_mb: float | None = None
        mem_lim_mb: float | None = round(mem_bytes / (1024**2), 1) if mem_bytes else None
        if include_stats and getattr(container, "status", "") == "running":
            try:
                stats = container.stats(stream=False)
                cpu_pct, mem_used_mb, mem_lim_mb = self._parse_stats(stats, mem_lim_mb)
            except Exception:
                pass

        return ContainerInfo(
            docker_id=str(getattr(container, "id", ""))[:12],
            name=str(getattr(container, "name", "")),
            image=str(config.get("Image") or "custom-ubuntu-ssh"),
            status=str(getattr(container, "status", "unknown")),
            cpu_cores=cpu_cores,
            memory_limit=memory_limit,
            shm_size=shm_size,
            cpu_usage_percent=cpu_pct,
            memory_usage_mb=mem_used_mb,
            memory_limit_mb=mem_lim_mb,
            gpu_assignment=gpu_assignment,
            ssh_port=ssh_port,
            volumes=volumes,
            labels=labels,
            created_at=created_at,
            request_id=labels.get("dockvit.request_id"),
        )

    @staticmethod
    def _parse_stats(
        stats: dict[str, Any], default_limit_mb: float | None
    ) -> tuple[float | None, float | None, float | None]:
        cpu_stats = stats.get("cpu_stats", {})
        precpu_stats = stats.get("precpu_stats", {})
        cpu_delta = (cpu_stats.get("cpu_usage", {}).get("total_usage", 0)) - (
            precpu_stats.get("cpu_usage", {}).get("total_usage", 0)
        )
        sys_delta = (cpu_stats.get("system_cpu_usage", 0)) - (
            precpu_stats.get("system_cpu_usage", 0)
        )
        online_cpus = cpu_stats.get("online_cpus") or len(
            cpu_stats.get("cpu_usage", {}).get("percpu_usage") or [1]
        )
        cpu_pct: float | None = None
        if sys_delta > 0 and cpu_delta >= 0:
            cpu_pct = round((cpu_delta / sys_delta) * online_cpus * 100.0, 2)

        mem_stats = stats.get("memory_stats", {})
        mem_usage = mem_stats.get("usage")
        mem_limit = mem_stats.get("limit")
        mem_used_mb = round(mem_usage / (1024**2), 1) if isinstance(mem_usage, (int, float)) else None
        mem_lim_mb = (
            round(mem_limit / (1024**2), 1)
            if isinstance(mem_limit, (int, float)) and mem_limit > 0
            else default_limit_mb
        )
        return cpu_pct, mem_used_mb, mem_lim_mb
