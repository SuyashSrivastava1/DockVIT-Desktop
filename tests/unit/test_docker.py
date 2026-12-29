"""Tests for DockerService and GpuService (nvidia-smi)."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from docker.errors import DockerException

from dockvit.services.docker_service import DockerService, DockerUnavailableError
from dockvit.services.gpu_service import GpuService


def _mock_container(name: str = "53661", status: str = "running") -> MagicMock:
    c = MagicMock()
    c.id = "abc123def4567890"
    c.name = name
    c.status = status
    c.attrs = {
        "Config": {"Image": "custom-ubuntu-ssh", "Labels": {"dockvit.gpu": "0"}},
        "HostConfig": {"NanoCpus": 32_000_000_000, "Memory": 128 * 1024**3, "ShmSize": 2 * 1024**3},
        "NetworkSettings": {"Ports": {"22/tcp": [{"HostPort": name}]}},
        "Mounts": [{"Name": "user1_volume", "Destination": "/data"}],
        "Created": "2026-12-29T10:00:00Z",
    }
    return c


def test_docker_list_inspect_and_lifecycle() -> None:
    mc = _mock_container("53661", "running")
    client = MagicMock()
    client.containers.list.return_value = [mc]
    client.containers.get.return_value = mc

    svc = DockerService(client=client)
    listed = svc.list_containers()
    assert len(listed) == 1
    assert listed[0].ssh_port == 53661

    inspected = svc.inspect_container("53661")
    assert inspected.gpu_assignment == "0"

    svc.start_container("53661")
    mc.start.assert_called_once()
    svc.stop_container("53661")
    mc.stop.assert_called_once()
    svc.restart_container("53661")
    mc.restart.assert_called_once()

    svc.delete_container("53661")
    mc.remove.assert_called_once_with(force=True, v=False)


def test_docker_unavailable() -> None:
    client = MagicMock()
    client.ping.side_effect = DockerException("daemon down")
    svc = DockerService(client=client)
    with pytest.raises(DockerUnavailableError):
        svc.ping()


def test_gpu_monitoring_unavailable_never_fabricates() -> None:
    def missing_runner(*args, **kwargs):
        raise FileNotFoundError("nvidia-smi")

    gpu = GpuService(runner=missing_runner)
    snap = gpu.get_gpu_snapshot()
    assert snap.available is False
    assert snap.gpus == []


def test_gpu_monitoring_parses_two_h100s() -> None:
    stdout = (
        "0, NVIDIA H100 80GB HBM3, 65, 40960, 81559, 55, 350.5, 700.0\n"
        "1, NVIDIA H100 80GB HBM3, 10, 2048, 81559, 40, 110.0, 700.0\n"
    )
    gpu = GpuService(
        runner=lambda *a, **kw: subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")
    )
    snap = gpu.get_gpu_snapshot()
    assert snap.available is True
    assert len(snap.gpus) == 2
    assert snap.gpus[0].utilization_percent == 65.0
    assert snap.gpus[1].index == "1"
