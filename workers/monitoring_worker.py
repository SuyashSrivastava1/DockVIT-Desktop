"""Background worker for polling system, GPU, container, and agent health."""

from __future__ import annotations

from dataclasses import dataclass

from models.container import ContainerInfo
from models.monitoring import AgentHealth, GpuMonitoringSnapshot, SystemStats
from services.agent_client import AgentClient, AgentUnavailableError
from services.demo_service import DemoService
from services.docker_service import DockerService
from services.gpu_service import GpuService
from services.system_service import SystemService
from models.ipc import IpcOperation
from workers.base_worker import FunctionWorker


@dataclass
class MonitoringSnapshot:
    system: SystemStats
    gpu: GpuMonitoringSnapshot
    agent: AgentHealth
    containers: list[ContainerInfo]


def collect_live_monitoring(
    agent_client: AgentClient,
    docker_service: DockerService,
    gpu_service: GpuService,
    system_service: SystemService,
) -> MonitoringSnapshot:
    """Collect monitoring data via Agent IPC first, falling back to local read-only checks."""
    agent_health = AgentHealth(reachable=False)
    containers: list[ContainerInfo] = []
    try:
        resp = agent_client.call(IpcOperation.GET_AGENT_HEALTH)
        if resp.ok and isinstance(resp.data, dict):
            agent_health = AgentHealth.model_validate(resp.data)
        c_resp = agent_client.call(IpcOperation.LIST_CONTAINERS, {"include_stats": True})
        if c_resp.ok and isinstance(c_resp.data, list):
            containers = [ContainerInfo.model_validate(item) for item in c_resp.data]
    except AgentUnavailableError as exc:
        agent_health = AgentHealth(reachable=False, error=str(exc))
        if docker_service.is_available():
            containers = docker_service.list_containers(all_containers=True, include_stats=False)

    sys_stats = system_service.get_system_stats()
    gpu_snap = gpu_service.get_gpu_snapshot(containers=containers)
    return MonitoringSnapshot(
        system=sys_stats,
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
