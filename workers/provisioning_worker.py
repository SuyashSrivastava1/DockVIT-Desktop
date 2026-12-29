"""Background workers for container lifecycle and provisioning via Agent IPC."""

from __future__ import annotations

from models.ipc import IpcOperation
from services.agent_client import AgentClient
from workers.base_worker import FunctionWorker


def make_container_action_worker(
    agent_client: AgentClient, operation: IpcOperation, name: str, tail: int = 200
) -> FunctionWorker:
    params = {"name": name}
    if operation == IpcOperation.GET_CONTAINER_LOGS:
        params["tail"] = tail  # type: ignore[assignment]
    return FunctionWorker(agent_client.call, operation, params)
