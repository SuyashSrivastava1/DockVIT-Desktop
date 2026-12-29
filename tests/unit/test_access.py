"""Installed desktop access: configuration file, agent token, and agent connection."""

from __future__ import annotations

import os
import socket
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from dockvit.agent import local_api
from dockvit.core.config import DockVITSettings, env_file_error, load_settings
from dockvit.desktop.workers.monitoring import collect_live_monitoring
from dockvit.models.ipc import IpcOperation, IpcResponse
from dockvit.models.monitoring import SystemStats
from dockvit.services.agent_client import AgentClient, AgentUnavailableError


def _deny_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "open", denied)
    monkeypatch.setattr(Path, "read_text", denied)


def test_settings_come_from_the_installed_config_file(tmp_path, monkeypatch) -> None:
    env_file = tmp_path / "dockvit.env"
    env_file.write_text("SUPABASE_URL=https://x.supabase.co\nDOCKVIT_EXPIRY_WARNING_DAYS=3\n", encoding="utf-8")
    monkeypatch.setenv("DOCKVIT_ENV_FILE", str(env_file))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    settings = load_settings()
    assert settings.supabase_url == "https://x.supabase.co"
    assert settings.expiry_warning_days == 3
    assert env_file_error() is None


def test_missing_config_file_is_not_an_error(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DOCKVIT_ENV_FILE", str(tmp_path / "absent.env"))
    assert env_file_error() is None
    assert load_settings().is_supabase_configured is False


def test_unreadable_config_file_is_reported_instead_of_crashing(tmp_path, monkeypatch) -> None:
    env_file = tmp_path / "dockvit.env"
    env_file.write_text("SUPABASE_URL=https://x.supabase.co\n", encoding="utf-8")
    monkeypatch.setenv("DOCKVIT_ENV_FILE", str(env_file))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    _deny_reading(monkeypatch)
    assert "'dockvit' group" in (env_file_error() or "")
    assert load_settings().supabase_url == ""


def test_client_explains_a_stopped_agent_and_missing_access(tmp_path, monkeypatch) -> None:
    client = AgentClient(DockVITSettings(DOCKVIT_IPC_TOKEN_PATH=str(tmp_path / "ipc.token")))
    with pytest.raises(AgentUnavailableError, match="not running"):
        client.call(IpcOperation.GET_AGENT_HEALTH)
    _deny_reading(monkeypatch)
    with pytest.raises(AgentUnavailableError, match="'dockvit' group"):
        client.call(IpcOperation.GET_AGENT_HEALTH)


def test_slow_operations_get_longer_timeouts() -> None:
    client = AgentClient(DockVITSettings(DOCKVIT_SCRIPT_TIMEOUT_SECONDS=180))
    assert client._timeout_for(IpcOperation.GET_AGENT_HEALTH) == 10
    assert client._timeout_for(IpcOperation.STOP_CONTAINER) > 10
    assert client._timeout_for(IpcOperation.CREATE_CONTAINER) > 180 + 30


@pytest.mark.skipif(not hasattr(socket, "SO_PEERCRED"), reason="SO_PEERCRED is Linux only")
@pytest.mark.parametrize("member", [True, False])
def test_agent_accepts_only_access_group_members(tmp_path, monkeypatch, member: bool) -> None:
    settings = DockVITSettings(
        DOCKVIT_AGENT_SOCKET=str(tmp_path / "a.sock"), DOCKVIT_IPC_TOKEN_PATH=str(tmp_path / "ipc.token")
    )
    server = local_api.LocalIpcServer(settings, MagicMock())
    server._allowed_uids = {os.getuid() + 1}
    monkeypatch.setattr(local_api, "_in_access_group", lambda _uid: member)
    if os.getuid() == 0:
        pytest.skip("root is always accepted")
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    with left, right:
        assert server._check_peer_cred(left) is member


def _stats(docker_connected: bool) -> SystemStats:
    names = [n for n, f in SystemStats.model_fields.items() if f.is_required()]
    return SystemStats(**dict.fromkeys(names, 1), docker_connected=docker_connected)


def _collect(responses: dict[IpcOperation, IpcResponse]):
    agent, docker, system = MagicMock(), MagicMock(), MagicMock()
    agent.call.side_effect = lambda op, _params=None: responses[op]
    docker.is_available.return_value = False
    system.get_system_stats.return_value = _stats(docker_connected=False)
    gpu = MagicMock()
    return collect_live_monitoring(agent, docker, gpu, system)


def test_docker_status_comes_from_the_agent_when_the_user_cannot_use_docker() -> None:
    snapshot = _collect(
        {
            IpcOperation.GET_AGENT_HEALTH: IpcResponse(ok=True, data={"reachable": True}),
            IpcOperation.GET_SYSTEM_STATS: IpcResponse(ok=True, data=_stats(True).model_dump(mode="json")),
            IpcOperation.LIST_CONTAINERS: IpcResponse(ok=True, data=[]),
        }
    )
    assert snapshot.agent.reachable and snapshot.system.docker_connected


def test_refusal_by_the_agent_is_shown_with_its_reason() -> None:
    refused = IpcResponse(ok=False, error="This account is not in the 'dockvit' group.")
    snapshot = _collect({IpcOperation.GET_AGENT_HEALTH: refused})
    assert snapshot.agent.reachable is False
    assert snapshot.agent.error == refused.error
    assert snapshot.containers is None
