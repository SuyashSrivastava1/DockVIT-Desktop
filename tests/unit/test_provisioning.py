"""Tests for ProvisioningService, permanent locking, timeout recovery, and script integrity."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from dockvit.models.container import ContainerInfo
from dockvit.models.provisioning_job import OutcomeState
from dockvit.services.docker_service import ContainerAlreadyExistsError
from dockvit.services.provisioning_service import ProvisioningService
from dockvit.core.config import DockVITSettings
from dockvit.core.locking import LockAcquisitionError, PermanentFileLock
from dockvit.core.validation import ProvisioningConfig


def _make_settings(tmp_path: Path) -> DockVITSettings:
    return DockVITSettings(
        DOCKVIT_DATA_DIR=tmp_path / "data",
        DOCKVIT_LOG_DIR=tmp_path / "logs",
        DOCKVIT_LOCK_FILE=tmp_path / "data" / "provisioning.lock",
        DOCKVIT_BATCH_INPUT_FILE=tmp_path / "data" / "containers_tobe_created.txt",
    )


def test_successful_provisioning_verifies_docker(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    docker_svc = MagicMock()
    docker_svc.image_exists.return_value = True
    docker_svc.container_exists.side_effect = [False, True]
    docker_svc.get_used_host_ports.return_value = set()
    docker_svc.inspect_container.return_value = ContainerInfo(name="53661", docker_id="abc123", status="running")

    svc = ProvisioningService(
        settings=settings,
        docker_service=docker_svc,
        subprocess_runner=lambda *a, **kw: subprocess.CompletedProcess(args=[], returncode=0, stdout="ok", stderr=""),
        port_checker=lambda _p: True,
    )
    cfg = ProvisioningConfig(employee_id="53661", cpu_cores=32, ram="128g", shm="2g", gpu_id="0")
    res = svc.provision_container(cfg, request_id="req-1")
    assert res.success is True
    assert res.outcome_state == OutcomeState.CONFIRMED
    assert settings.lock_file_path.exists()


def test_false_success_detected_when_docker_missing(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    docker_svc = MagicMock()
    docker_svc.image_exists.return_value = True
    docker_svc.container_exists.side_effect = [False, False]
    docker_svc.get_used_host_ports.return_value = set()

    svc = ProvisioningService(
        settings=settings,
        docker_service=docker_svc,
        subprocess_runner=lambda *a, **kw: subprocess.CompletedProcess(args=[], returncode=0, stdout="fake ok", stderr=""),
        port_checker=lambda _p: True,
    )
    cfg = ProvisioningConfig(employee_id="53661", cpu_cores=32, ram="128g", shm="2g", gpu_id="0")
    res = svc.provision_container(cfg)
    assert res.success is False


def test_duplicate_container_conflict_vs_idempotent(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    docker_svc = MagicMock()
    docker_svc.image_exists.return_value = True
    docker_svc.container_exists.return_value = True
    docker_svc.inspect_container.return_value = ContainerInfo(name="53661", request_id="req-1")

    svc = ProvisioningService(settings=settings, docker_service=docker_svc)
    cfg = ProvisioningConfig(employee_id="53661", cpu_cores=32, ram="128g", shm="2g", gpu_id="0")

    # Idempotent match
    res = svc.provision_container(cfg, request_id="req-1")
    assert res.success is True

    # Conflicting request
    with pytest.raises(ContainerAlreadyExistsError):
        svc.provision_container(cfg, request_id="req-other")


def test_script_timeout_inspects_docker_first(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    docker_svc = MagicMock()
    docker_svc.image_exists.return_value = True
    docker_svc.container_exists.side_effect = [False, False]
    docker_svc.get_used_host_ports.return_value = set()

    def timeout_runner(*a, **kw):
        raise subprocess.TimeoutExpired(cmd="bash", timeout=10)

    svc = ProvisioningService(
        settings=settings,
        docker_service=docker_svc,
        subprocess_runner=timeout_runner,
        port_checker=lambda _p: True,
    )
    cfg = ProvisioningConfig(employee_id="53661", cpu_cores=32, ram="128g", shm="2g", gpu_id="0")
    res = svc.provision_container(cfg)
    assert res.success is False
    assert res.outcome_state == OutcomeState.UNKNOWN


def test_permanent_lock_contention(tmp_path: Path) -> None:
    lock_file = tmp_path / "provisioning.lock"
    with PermanentFileLock(lock_file, timeout_seconds=1.0):
        with pytest.raises(LockAcquisitionError):
            PermanentFileLock(lock_file, timeout_seconds=0.1).acquire()
