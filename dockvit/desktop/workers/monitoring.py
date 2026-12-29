"""Background worker for polling system, GPU, container, and agent health."""

from __future__ import annotations

from dataclasses import dataclass

from dockvit.models.container import ContainerInfo
from dockvit.models.monitoring import AgentHealth, GpuMonitoringSnapshot, SystemStats
from dockvit.services.agent_client import AgentClient, AgentUnavailableError
from dockvit.services.demo_service import DemoService
from dockvit.services.docker_service import DockerService
from dockvit.services.gpu_service import GpuService
from dockvit.services.system_service import SystemService
from dockvit.models.ipc import IpcOperation
from dockvit.desktop.workers.base import FunctionWorker


@dataclass
class MonitoringSnapshot:
    system: SystemStats
    gpu: GpuMonitoringSnapshot
    agent: AgentHealth
    containers: list[ContainerInfo] | None  # None when neither the agent nor Docker could list them


def collect_live_monitoring(
    agent_client: AgentClient,
    docker_service: DockerService,
    gpu_service: GpuService,
    system_service: SystemService,
) -> MonitoringSnapshot:
    """Collect monitoring data via Agent IPC first, falling back to local read-only checks."""
    agent_health = AgentHealth(reachable=False)
    containers: list[ContainerInfo] | None = None
    sys_stats: SystemStats | None = None
    try:
        resp = agent_client.call(IpcOperation.GET_AGENT_HEALTH)
        if not resp.ok:
            raise AgentUnavailableError(resp.error or "The agent returned an error.")
        agent_health = AgentHealth.model_validate(resp.data)
        # The agent can always see Docker; the desktop user usually may not.
        s_resp = agent_client.call(IpcOperation.GET_SYSTEM_STATS)
        if s_resp.ok:
            sys_stats = SystemStats.model_validate(s_resp.data)
        c_resp = agent_client.call(IpcOperation.LIST_CONTAINERS, {"include_stats": True})
        if c_resp.ok and isinstance(c_resp.data, list):
            containers = [ContainerInfo.model_validate(item) for item in c_resp.data]
    except AgentUnavailableError as exc:
        agent_health = AgentHealth(reachable=False, error=str(exc))
        if docker_service.is_available():
            containers = docker_service.list_containers(all_containers=True, include_stats=False)

    gpu_snap = gpu_service.get_gpu_snapshot(containers=containers or [])
    return MonitoringSnapshot(
        system=sys_stats or system_service.get_system_stats(),
        gpu=gpu_snap,
        agent=agent_health,
        containers=containers,
    )


def collect_demo_monitoring(demo: DemoService) -> MonitoringSnapshot:
    return MonitoringSnapshot(
        system=demo.get_system_stats(),
        gpu=demo.get_gpu_snapshot(),
        agent=demo.get_agent_health(),
        containers=list(demo.containers),
    )


def make_monitoring_worker(
    demo_mode: bool,
    demo_service: DemoService,
    agent_client: AgentClient,
    docker_service: DockerService,
    gpu_service: GpuService,
    system_service: SystemService,
) -> FunctionWorker:
    if demo_mode:
        return FunctionWorker(collect_demo_monitoring, demo_service)
    return FunctionWorker(
        collect_live_monitoring,
        agent_client,
        docker_service,
        gpu_service,
        system_service,
    )
