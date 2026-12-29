"""Strict input validation for DockVIT provisioning and requests."""

from __future__ import annotations

import re
import socket
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

_MEMORY_RE = re.compile(r"^[1-9][0-9]*[gmGM]$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CONTAINER_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")


def parse_memory_to_bytes(value: str) -> int:
    """Parse a strict memory string (e.g., '128g', '2048m') into bytes."""
    cleaned = value.strip().lower()
    if not _MEMORY_RE.match(cleaned):
        raise ValueError(
            f"Invalid memory specification '{value}'. Expected positive integer followed by 'g' or 'm' (e.g. '128g')."
        )
    amount = int(cleaned[:-1])
    unit = cleaned[-1]
    multiplier = 1024**3 if unit == "g" else 1024**2
    return amount * multiplier


def validate_institutional_email(email: str, required_domain: str = "vit.ac.in") -> str:
    """Validate email syntax and institutional domain."""
    normalized = email.strip().lower()
    if not _EMAIL_RE.match(normalized):
        raise ValueError(f"Invalid email address: '{email}'")
    domain = normalized.split("@", 1)[1]
    req = required_domain.strip().lower()
    if req and domain != req and not domain.endswith(f".{req}"):
        raise ValueError(
            f"Email '{email}' does not belong to required institutional domain '{required_domain}'."
        )
    return normalized


def validate_container_name(name: str) -> str:
    """Validate a Docker container name."""
    cleaned = name.strip()
    if not _CONTAINER_NAME_RE.match(cleaned):
        raise ValueError(f"Invalid container name: '{name}'")
    return cleaned


def is_tcp_port_available(port: int, host: str = "0.0.0.0") -> bool:
    """Check whether a local TCP port can be bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


class ProvisioningConfig(BaseModel):
    """Validated 5-field provisioning payload matching `EMP_ID CPU RAM SHM GPU`."""

    employee_id: str = Field(..., description="Numeric employee ID and host SSH port (1024..65535)")
    cpu_cores: int = Field(..., ge=1, le=256, description="Positive integer CPU core limit")
    ram: str = Field(..., description="RAM limit (e.g. '128g')")
    shm: str = Field(..., description="Shared memory limit (e.g. '2g')")
    gpu_id: Literal["0", "1"] = Field(..., description="Physical GPU index ('0' or '1')")

    @field_validator("employee_id")
    @classmethod
    def _validate_employee_id(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned.isdigit():
            raise ValueError(f"Employee ID '{v}' must be numeric.")
        port = int(cleaned)
        if port < 1024 or port > 65535:
            raise ValueError(
                f"Employee ID '{v}' must be within valid unprivileged SSH host-port range 1024..65535."
            )
        return cleaned

    @field_validator("ram", "shm")
    @classmethod
    def _validate_memory(cls, v: str) -> str:
        parse_memory_to_bytes(v)
        return v.strip().lower()

    @field_validator("gpu_id", mode="before")
    @classmethod
    def _validate_gpu_id(cls, v: object) -> str:
        cleaned = str(v).strip()
        if cleaned not in {"0", "1"}:
            raise ValueError(f"Invalid GPU ID '{v}'. Must be exactly '0' or '1'.")
        return cleaned

    @model_validator(mode="after")
    def _validate_shm_not_exceeds_ram(self) -> ProvisioningConfig:
        if parse_memory_to_bytes(self.shm) > parse_memory_to_bytes(self.ram):
            raise ValueError(f"SHM '{self.shm}' cannot exceed RAM '{self.ram}'.")
        return self

    @property
    def ssh_port(self) -> int:
        return int(self.employee_id)

    def to_batch_line(self) -> str:
        """Format as `EMP_ID CPU_CORES RAM SHM_SIZE GPU_ID`."""
        return f"{self.employee_id} {self.cpu_cores} {self.ram} {self.shm} {self.gpu_id}"

    @classmethod
    def from_batch_line(cls, line: str) -> ProvisioningConfig:
        """Parse and validate a `containers_tobe_created.txt` line."""
        parts = line.strip().split()
        if len(parts) != 5:
            raise ValueError(
                f"Expected 5 whitespace-separated fields (EMP_ID CPU RAM SHM GPU), got {len(parts)}."
            )
        emp_id, cpus_str, ram, shm, gpu_id = parts
        if not cpus_str.isdigit():
            raise ValueError(f"CPU cores '{cpus_str}' must be a positive integer.")
        return cls(
            employee_id=emp_id,
            cpu_cores=int(cpus_str),
            ram=ram,
            shm=shm,
            gpu_id=gpu_id,  # type: ignore[arg-type]
        )
