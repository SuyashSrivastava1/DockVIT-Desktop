"""Tests for strict provisioning input validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dockvit.core.validation import ProvisioningConfig


def test_valid_provisioning_config() -> None:
    cfg = ProvisioningConfig(employee_id="53661", cpu_cores=32, ram="128G", shm="2G", gpu_id="0")
    assert cfg.to_batch_line() == "53661 32 128g 2g 0"
    assert cfg.ssh_port == 53661


@pytest.mark.parametrize("gpu", ["all", "none", "2", "-1", "0; rm -rf /"])
def test_invalid_gpu_rejected(gpu: str) -> None:
    with pytest.raises(ValidationError):
        ProvisioningConfig(employee_id="53661", cpu_cores=8, ram="32g", shm="2g", gpu_id=gpu)  # type: ignore[arg-type]


@pytest.mark.parametrize("emp_id", ["abc", "80", "22", "70000", "53661;whoami"])
def test_invalid_ssh_port_or_employee_id_rejected(emp_id: str) -> None:
    with pytest.raises(ValidationError):
        ProvisioningConfig(employee_id=emp_id, cpu_cores=8, ram="32g", shm="2g", gpu_id="0")


def test_shm_exceeding_ram_rejected() -> None:
    with pytest.raises(ValidationError, match="cannot exceed RAM"):
        ProvisioningConfig(employee_id="53661", cpu_cores=8, ram="16g", shm="32g", gpu_id="1")
