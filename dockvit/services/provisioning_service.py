"""Container provisioning service integrating permanent lock, batch script, and Docker verification."""

from __future__ import annotations

import logging
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from dockvit.models.container import ContainerInfo
from dockvit.models.provisioning_job import OutcomeState
from dockvit.services.docker_service import (
    ContainerAlreadyExistsError,
    DockerService,
    ImageNotFoundError,
    PortConflictError,
)
from dockvit.core.config import DockVITSettings
from dockvit.core.locking import PermanentFileLock
from dockvit.core.validation import ProvisioningConfig, is_tcp_port_available

logger = logging.getLogger(__name__)


@dataclass
class ProvisioningResult:
    """Outcome of a container provisioning attempt."""

    success: bool
    outcome_state: OutcomeState
    container: ContainerInfo | None = None
    error_message: str | None = None


class ProvisioningService:
    """Executes validated container provisioning using the audited batch script."""

    def __init__(
        self,
        settings: DockVITSettings,
        docker_service: DockerService,
        subprocess_runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
        port_checker: Callable[[int], bool] | None = None,
    ) -> None:
        self.settings = settings
        self.docker = docker_service
        self._runner = subprocess_runner or subprocess.run
        self._port_checker = port_checker or is_tcp_port_available

    def provision_container(
        self,
        config: ProvisioningConfig,
        request_id: str | None = None,
    ) -> ProvisioningResult:
        """Validate, lock, append to batch file, run batch script, and independently verify Docker."""
        # 1. Verify Docker daemon & required base image
        self.docker.ping()
        if not self.docker.image_exists(self.settings.docker_image):
            raise ImageNotFoundError(
                f"Required Docker image '{self.settings.docker_image}' is not present locally."
            )

        # 2. Exact container existence check (idempotent vs conflict)
        if self.docker.container_exists(config.employee_id):
            existing = self.docker.inspect_container(config.employee_id)
            if request_id and existing.request_id == request_id:
                logger.info(
                    "Container '%s' already exists for request '%s'; returning idempotent success.",
                    config.employee_id,
                    request_id,
                )
                return ProvisioningResult(
                    success=True,
                    outcome_state=OutcomeState.CONFIRMED,
                    container=existing,
                )
            raise ContainerAlreadyExistsError(
                f"Container '{config.employee_id}' already exists in Docker."
            )

        # 3. Port conflict check (Docker bindings + host TCP bind)
        used_ports = self.docker.get_used_host_ports()
        if config.ssh_port in used_ports or not self._port_checker(config.ssh_port):
            raise PortConflictError(
                f"Host SSH port {config.ssh_port} is already in use."
            )

        # 4. Acquire permanent provisioning lock (never deleted/renamed)
        with PermanentFileLock(self.settings.lock_file_path, timeout_seconds=30.0):
            batch_file = Path(self.settings.batch_input_file)
            batch_file.parent.mkdir(parents=True, exist_ok=True)
            line = config.to_batch_line()

            existing_lines: list[str] = []
            if batch_file.exists():
                existing_lines = batch_file.read_text(encoding="utf-8").splitlines()
            if line not in existing_lines:
                with open(batch_file, "a", encoding="utf-8", newline="\n") as fp:
                    fp.write(f"{line}\n")

            env = os.environ.copy()
            env["DOCKVIT_LOCK_HELD"] = "1"
            env["DOCKVIT_INPUT_FILE"] = str(batch_file)
            env["DOCKVIT_LOG_FILE"] = str(self.settings.log_dir / "container_creation.log")
            env["DOCKVIT_CREATION_SCRIPT"] = str(self.settings.creation_script_path)
            env["DOCKVIT_LOCK_FILE"] = str(self.settings.lock_file_path)
            env["DOCKVIT_DOCKER_IMAGE"] = self.settings.docker_image
            env["DOCKVIT_SHARED_VOLUME"] = self.settings.shared_volume
            if request_id:
                env["DOCKVIT_REQUEST_ID"] = request_id

            try:
                proc = self._runner(
                    ["bash", str(self.settings.batch_script_path)],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=self.settings.script_timeout_seconds,
                    shell=False,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                # Never assume timeout means nothing happened; inspect Docker first
                if self.docker.container_exists(config.employee_id):
                    info = self.docker.inspect_container(config.employee_id)
                    return ProvisioningResult(
                        success=True,
                        outcome_state=OutcomeState.CONFIRMED,
                        container=info,
                    )
                return ProvisioningResult(
                    success=False,
                    outcome_state=OutcomeState.UNKNOWN,
                    error_message=(
                        f"Provisioning script timed out after {self.settings.script_timeout_seconds}s "
                        f"and container '{config.employee_id}' was not found in Docker."
                    ),
                )

        # 5. Independently inspect Docker regardless of script stdout/exit code
        if self.docker.container_exists(config.employee_id):
            info = self.docker.inspect_container(config.employee_id)
            return ProvisioningResult(
                success=True,
                outcome_state=OutcomeState.CONFIRMED,
                container=info,
            )

        err_detail = (proc.stderr or proc.stdout or "").strip() or f"exit code {proc.returncode}"
        return ProvisioningResult(
            success=False,
            outcome_state=OutcomeState.CONFIRMED,
            error_message=f"Container '{config.employee_id}' was not created: {err_detail}",
        )
