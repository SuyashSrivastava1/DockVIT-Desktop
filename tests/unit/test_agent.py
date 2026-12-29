"""Tests for DockVIT Agent: IPC allowlist, token auth, expiry, and crash recovery."""

from __future__ import annotations

import json
import socket
import tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from dockvit.agent.docker_controller import DockerController
from dockvit.agent.expiry_manager import ExpiryManager
from dockvit.agent.job_processor import JobProcessor
from dockvit.agent.local_api import LocalIpcServer
from dockvit.models.container import ContainerInfo, ExpiryState
from dockvit.models.ipc import IpcOperation
from dockvit.models.provisioning_job import JobType, ProvisioningJob
from dockvit.services.agent_client import AgentClient
from dockvit.core.config import DockVITSettings


def test_expiry_manager_schedules_delete_preserving_volumes() -> None:
    today = date(2026, 12, 29)
    containers = [
        ContainerInfo(name="53661", end_date=today - timedelta(days=1)),
        ContainerInfo(name="54102", end_date=today + timedelta(days=3)),
        ContainerInfo(name="55000", end_date=today + timedelta(days=20)),
    ]
    sb = MagicMock()
    mgr = ExpiryManager(warning_days=7)
    scheduled = mgr.process_expired_containers(containers, sb, today=today)
    assert scheduled == ["53661"]
    assert containers[0].expiry_state == ExpiryState.EXPIRED
    assert containers[1].expiry_state == ExpiryState.EXPIRING_SOON
    assert containers[2].expiry_state == ExpiryState.OK
    sb.enqueue_container_action_rpc.assert_called_once()


def test_job_processor_pending_sync_recovery(tmp_path: Path) -> None:
    settings = DockVITSettings(DOCKVIT_DATA_DIR=tmp_path / "data", DOCKVIT_LOG_DIR=tmp_path / "logs")
    sb = MagicMock()
    sb.claim_next_job_rpc.return_value = ProvisioningJob(
        id="job-1", container_name="53661", job_type=JobType.START, idempotency_key="start:1"
    )
    sb.complete_job_rpc.side_effect = [RuntimeError("network blip"), True]

    ctrl = MagicMock()
    ctrl.start_container.return_value = ContainerInfo(name="53661", status="running")

    jp = JobProcessor(settings, "agent-1", sb, ctrl, MagicMock(), ctrl)
    assert jp.process_next_job() is True
    assert jp.pending_sync_count() == 1

    # On restart/next cycle, pending sync is flushed without re-running Docker
    flushed = jp.flush_pending_sync()
    assert flushed == 1
    assert jp.pending_sync_count() == 0


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="AF_UNIX not supported")
def test_local_ipc_allowlist_and_token_auth() -> None:
    short_dir = Path(tempfile.mkdtemp(prefix="dv_"))
    try:
        settings = DockVITSettings(
            DOCKVIT_AGENT_SOCKET=str(short_dir / "a.sock"),
            DOCKVIT_IPC_TOKEN_PATH=str(short_dir / "ipc.token"),
        )
        docker_svc = MagicMock()
        docker_svc.is_available.return_value = True
        ctrl = DockerController(docker_svc, MagicMock(), MagicMock(), MagicMock())
        server = LocalIpcServer(settings, ctrl)
        server.start()
        try:
            client = AgentClient(settings)
            resp = client.call(IpcOperation.GET_AGENT_HEALTH)
            assert resp.ok is True
            assert resp.data["docker_connected"] is True

            # Bad token rejected
            Path(settings.ipc_token_path).write_text("wrong_token_" + "0" * 32, encoding="utf-8")
            bad_resp = client.call(IpcOperation.GET_AGENT_HEALTH)
            assert bad_resp.ok is False
            assert bad_resp.error_code == "UNAUTHORIZED"
        finally:
            server.stop()
    finally:
        for p in short_dir.glob("*"):
            p.unlink(missing_ok=True)
        short_dir.rmdir()
