"""Sequential provisioning job processor with lease renewal and crash recovery."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

from dockvit.agent.docker_controller import DockerController
from dockvit.models.provisioning_job import JobType, OutcomeState, ProvisioningJob
from dockvit.services.docker_service import DockerService
from dockvit.services.provisioning_service import ProvisioningService
from dockvit.services.supabase_service import SupabaseService
from dockvit.core.config import DockVITSettings
from dockvit.core.validation import ProvisioningConfig

logger = logging.getLogger(__name__)


class JobProcessor:
    """Claims and executes Supabase provisioning jobs sequentially with lease renewal."""

    def __init__(
        self,
        settings: DockVITSettings,
        device_identifier: str,
        supabase_service: SupabaseService,
        docker_service: DockerService,
        provisioning_service: ProvisioningService,
        controller: DockerController,
    ) -> None:
        self.settings = settings
        self.device_identifier = device_identifier
        self.supabase = supabase_service
        self.docker = docker_service
        self.provisioning = provisioning_service
        self.controller = controller
        self._pending_sync_path = Path(settings.data_dir) / "pending_sync.json"

    def flush_pending_sync(self) -> int:
        """Retry completing any jobs whose Docker execution succeeded but Supabase sync failed."""
        records = self._load_pending_sync()
        if not records:
            return 0
        remaining: list[dict[str, Any]] = []
        flushed = 0
        for rec in records:
            try:
                self.supabase.complete_job_rpc(
                    job_id=rec["job_id"],
                    device_identifier=self.device_identifier,
                    status=rec["status"],
                    result=rec.get("result"),
                    error_message=rec.get("error_message"),
                    outcome_state=OutcomeState.CONFIRMED,
                )
                flushed += 1
            except Exception as exc:
                logger.warning("Still unable to flush pending sync for job %s: %s", rec["job_id"], exc)
                remaining.append(rec)
        self._save_pending_sync(remaining)
        return flushed

    def pending_sync_count(self) -> int:
        return len(self._load_pending_sync())

    def process_next_job(self) -> bool:
        """Claim and execute at most one provisioning job. Returns True if a job was processed."""
        self.flush_pending_sync()
        job = self.supabase.claim_next_job_rpc(
            device_identifier=self.device_identifier,
            lease_seconds=self.settings.job_lease_seconds,
        )
        if job is None:
            return False

        logger.info("Claimed job %s (%s for %s)", job.id, job.job_type.value, job.container_name)
        stop_renew = threading.Event()
        renew_thread = threading.Thread(
            target=self._renew_loop, args=(job.id, stop_renew), daemon=True
        )
        renew_thread.start()

        try:
            self.supabase.mark_job_running_rpc(job.id, self.device_identifier)
            status, result, error_msg, outcome_state = self._execute_job(job)
        finally:
            stop_renew.set()
            renew_thread.join(timeout=2.0)

        try:
            self.supabase.complete_job_rpc(
                job_id=job.id,
                device_identifier=self.device_identifier,
                status=status,
                result=result,
                error_message=error_msg,
                outcome_state=outcome_state,
            )
        except Exception as exc:
            logger.error("Job %s executed (%s) but Supabase sync failed: %s", job.id, status, exc)
            self._append_pending_sync(
                {
                    "job_id": job.id,
                    "status": status,
                    "result": result,
                    "error_message": error_msg,
                    "outcome_state": OutcomeState.SYNC_FAILED.value,
                }
            )
        return True

    def _execute_job(
        self, job: ProvisioningJob
    ) -> tuple[str, dict[str, Any], str | None, OutcomeState]:
        try:
            if job.job_type == JobType.CREATE:
                cfg = ProvisioningConfig(
                    employee_id=str(job.payload.get("employee_id", job.container_name)),
                    cpu_cores=int(job.payload["cpu_cores"]),
                    ram=str(job.payload["ram"]),
                    shm=str(job.payload["shm"]),
                    gpu_id=str(job.payload["gpu_id"]),  # type: ignore[arg-type]
                )
                res = self.provisioning.provision_container(cfg, request_id=job.request_id)
                if res.success and res.container is not None:
                    return (
                        "SUCCEEDED",
                        {
                            "docker_id": res.container.docker_id,
                            "container_name": res.container.name,
                            "ssh_port": res.container.ssh_port,
                            "gpu": res.container.gpu_assignment,
                        },
                        None,
                        res.outcome_state,
                    )
                return ("FAILED", {}, res.error_message or "Provisioning failed", res.outcome_state)

            if job.job_type == JobType.START:
                info = self.docker.start_container(job.container_name)
                return ("SUCCEEDED", {"status": info.status}, None, OutcomeState.CONFIRMED)

            if job.job_type == JobType.STOP:
                info = self.docker.stop_container(job.container_name)
                return ("SUCCEEDED", {"status": info.status}, None, OutcomeState.CONFIRMED)

            if job.job_type == JobType.RESTART:
                info = self.docker.restart_container(job.container_name)
                return ("SUCCEEDED", {"status": info.status}, None, OutcomeState.CONFIRMED)

            if job.job_type == JobType.DELETE:
                self.docker.delete_container(job.container_name, force=True)
                return ("SUCCEEDED", {"deleted": True, "volumes_preserved": True}, None, OutcomeState.CONFIRMED)

            return ("FAILED", {}, f"Unsupported job_type: {job.job_type}", OutcomeState.CONFIRMED)
        except Exception as exc:
            logger.exception("Error executing job %s", job.id)
            return ("FAILED", {}, str(exc), OutcomeState.CONFIRMED)

    def _renew_loop(self, job_id: str, stop_event: threading.Event) -> None:
        interval = max(10, self.settings.job_lease_seconds // 3)
        while not stop_event.wait(interval):
            self.supabase.renew_job_lease_rpc(
                job_id=job_id,
                device_identifier=self.device_identifier,
                lease_seconds=self.settings.job_lease_seconds,
            )

    def _load_pending_sync(self) -> list[dict[str, Any]]:
        if not self._pending_sync_path.exists():
            return []
        try:
            data = json.loads(self._pending_sync_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_pending_sync(self, records: list[dict[str, Any]]) -> None:
        self._pending_sync_path.parent.mkdir(parents=True, exist_ok=True)
        self._pending_sync_path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    def _append_pending_sync(self, record: dict[str, Any]) -> None:
        records = self._load_pending_sync()
        records = [r for r in records if r.get("job_id") != record.get("job_id")]
        records.append(record)
        self._save_pending_sync(records)
