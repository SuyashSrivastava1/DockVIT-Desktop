"""Supabase database, RPC, and Realtime integration service."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Callable

from supabase import Client, ClientOptions, acreate_client, create_client

from dockvit.models.container import ContainerInfo
from dockvit.models.monitoring import AgentHealth
from dockvit.models.provisioning_job import ActivityLogEntry, OutcomeState, ProvisioningJob
from dockvit.models.request import ContainerRequest, ResourceAllocation
from dockvit.core.config import DockVITSettings

logger = logging.getLogger(__name__)


class SupabaseUnavailableError(RuntimeError):
    """Raised when Supabase cannot be reached or is not configured."""


class SupabaseRpcError(RuntimeError):
    """Raised when a Supabase RPC call fails."""


class SupabaseService:
    """Typed wrapper around Supabase PostgREST queries, RPCs, and Realtime."""

    def __init__(self, settings: DockVITSettings, client: Client | None = None) -> None:
        self.settings = settings
        self._client = client

    @property
    def is_connected(self) -> bool:
        return self._client is not None

    def connect(self, client_factory: Callable[..., Client] | None = None) -> bool:
        """Initialize the Supabase client directly without interactive user login.

        Sends `x-dockvit-controller-secret` header when `DOCKVIT_CONTROLLER_SECRET` is set
        so the professor's local machine passes controller RLS without using a service_role key.
        """
        if not self.settings.is_supabase_configured:
            return False
        factory = client_factory or create_client
        headers: dict[str, str] = {}
        if self.settings.controller_secret.strip():
            headers["x-dockvit-controller-secret"] = self.settings.controller_secret.strip()
        options = ClientOptions(
            headers=headers,
            auto_refresh_token=False,
            persist_session=False,
        )
        self._client = factory(
            self.settings.supabase_url,
            self.settings.supabase_anon_key,
            options=options,
        )
        return True

    def set_client(self, client: Client) -> None:
        self._client = client

    def _require_client(self) -> Client:
        if self._client is None:
            raise SupabaseUnavailableError("Supabase client is not configured or connected.")
        return self._client

    def ping(self) -> bool:
        """Check connectivity to Supabase."""
        try:
            client = self._require_client()
            client.table("controller_devices").select("id").limit(1).execute()
            return True
        except Exception:
            return False

    def fetch_requests(self, status: str | None = None) -> list[ContainerRequest]:
        try:
            query = self._require_client().table("container_requests").select("*").order("created_at", desc=True)
            if status and status.lower() != "all":
                query = query.eq("status", status.lower())
            resp = query.execute()
            return [ContainerRequest.model_validate(row) for row in (resp.data or [])]
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseUnavailableError(f"Failed to fetch requests: {exc}") from exc

    def fetch_allocations(self) -> list[ResourceAllocation]:
        try:
            resp = (
                self._require_client()
                .table("resource_allocations")
                .select("*")
                .order("allocated_at", desc=True)
                .execute()
            )
            return [ResourceAllocation.model_validate(row) for row in (resp.data or [])]
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseUnavailableError(f"Failed to fetch allocations: {exc}") from exc

    def fetch_containers(self) -> list[dict[str, Any]]:
        try:
            resp = (
                self._require_client()
                .table("containers")
                .select("*")
                .order("created_at", desc=True)
                .execute()
            )
            return list(resp.data or [])
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseUnavailableError(f"Failed to fetch containers: {exc}") from exc

    def fetch_provisioning_jobs(self, limit: int = 100) -> list[ProvisioningJob]:
        try:
            resp = (
                self._require_client()
                .table("provisioning_jobs")
                .select("*")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            return [ProvisioningJob.model_validate(row) for row in (resp.data or [])]
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseUnavailableError(f"Failed to fetch provisioning jobs: {exc}") from exc

    def fetch_activity_logs(self, limit: int = 200) -> list[ActivityLogEntry]:
        try:
            resp = (
                self._require_client()
                .table("activity_logs")
                .select("*")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            return [ActivityLogEntry.model_validate(row) for row in (resp.data or [])]
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseUnavailableError(f"Failed to fetch activity logs: {exc}") from exc

    def approve_request_rpc(
        self,
        request_id: str,
        cpu_cores: int,
        ram_limit: str,
        shm_size: str,
        gpu_id: str,
        admin_notes: str = "",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        try:
            resp = (
                self._require_client()
                .rpc(
                    "approve_container_request",
                    {
                        "p_request_id": request_id,
                        "p_cpu_cores": cpu_cores,
                        "p_ram_limit": ram_limit,
                        "p_shm_size": shm_size,
                        "p_gpu_id": gpu_id,
                        "p_admin_notes": admin_notes,
                        "p_idempotency_key": idempotency_key or f"approve:{request_id}",
                    },
                )
                .execute()
            )
            return dict(resp.data or {})
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseRpcError(f"approve_container_request RPC failed: {exc}") from exc

    def reject_request_rpc(self, request_id: str, admin_notes: str = "") -> dict[str, Any]:
        try:
            resp = (
                self._require_client()
                .rpc(
                    "reject_container_request",
                    {"p_request_id": request_id, "p_admin_notes": admin_notes},
                )
                .execute()
            )
            return dict(resp.data or {})
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseRpcError(f"reject_container_request RPC failed: {exc}") from exc

    def enqueue_container_action_rpc(
        self,
        container_name: str,
        job_type: str,
        idempotency_key: str,
        reason: str = "",
    ) -> str:
        try:
            resp = (
                self._require_client()
                .rpc(
                    "enqueue_container_action",
                    {
                        "p_container_name": container_name,
                        "p_job_type": job_type,
                        "p_idempotency_key": idempotency_key,
                        "p_reason": reason,
                    },
                )
                .execute()
            )
            return str(resp.data)
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseRpcError(f"enqueue_container_action RPC failed: {exc}") from exc

    def claim_next_job_rpc(
        self, device_identifier: str, lease_seconds: int = 120
    ) -> ProvisioningJob | None:
        try:
            resp = (
                self._require_client()
                .rpc(
                    "claim_next_provisioning_job",
                    {"p_device_identifier": device_identifier, "p_lease_seconds": lease_seconds},
                )
                .execute()
            )
            rows = resp.data or []
            if not rows:
                return None
            return ProvisioningJob.model_validate(rows[0])
        except SupabaseUnavailableError:
            raise
        except Exception as exc:
            raise SupabaseRpcError(f"claim_next_provisioning_job RPC failed: {exc}") from exc

    def renew_job_lease_rpc(
        self, job_id: str, device_identifier: str, lease_seconds: int = 120
    ) -> bool:
        try:
            resp = (
                self._require_client()
                .rpc(
                    "renew_job_lease",
                    {
                        "p_job_id": job_id,
                        "p_device_identifier": device_identifier,
                        "p_lease_seconds": lease_seconds,
                    },
                )
                .execute()
            )
            return bool(resp.data)
        except Exception as exc:
            logger.warning("Failed to renew lease for job %s: %s", job_id, exc)
            return False

    def mark_job_running_rpc(self, job_id: str, device_identifier: str) -> bool:
        try:
            resp = (
                self._require_client()
                .rpc(
                    "mark_job_running",
                    {"p_job_id": job_id, "p_device_identifier": device_identifier},
                )
                .execute()
            )
            return bool(resp.data)
        except Exception as exc:
            raise SupabaseRpcError(f"mark_job_running RPC failed: {exc}") from exc

    def complete_job_rpc(
        self,
        job_id: str,
        device_identifier: str,
        status: str,
        result: dict[str, Any] | None = None,
        error_message: str | None = None,
        outcome_state: OutcomeState = OutcomeState.CONFIRMED,
    ) -> bool:
        try:
            resp = (
                self._require_client()
                .rpc(
                    "complete_provisioning_job",
                    {
                        "p_job_id": job_id,
                        "p_device_identifier": device_identifier,
                        "p_status": status,
                        "p_result": result or {},
                        "p_error_message": error_message,
                        "p_outcome_state": outcome_state.value,
                    },
                )
                .execute()
            )
            return bool(resp.data)
        except Exception as exc:
            raise SupabaseRpcError(f"complete_provisioning_job RPC failed: {exc}") from exc

    def sync_container_state(self, container: ContainerInfo) -> None:
        """Upsert authoritative Docker container state into Supabase `containers`."""
        payload = {
            "docker_id": container.docker_id or None,
            "container_name": container.name,
            "employee_id": container.name,
            "image": container.image,
            "status": container.status,
            "cpu_cores": int(container.cpu_cores) if container.cpu_cores else None,
            "ram_limit": container.memory_limit,
            "shm_size": container.shm_size,
            "gpu_id": container.gpu_assignment,
            "ssh_port": container.ssh_port or (int(container.name) if container.name.isdigit() else 22),
            "volume_mount": container.volumes[0] if container.volumes else "user1_volume:/data",
            "request_id": container.request_id,
            "owner_user_id": container.owner_user_id,
            "end_date": container.end_date.isoformat() if container.end_date else None,
        }
        try:
            self._require_client().table("containers").upsert(
                payload, on_conflict="container_name"
            ).execute()
        except Exception as exc:
            raise SupabaseUnavailableError(f"Failed to sync container '{container.name}': {exc}") from exc

    def send_heartbeat_rpc(self, health: AgentHealth, system_metrics: dict[str, Any], gpu_metrics: list[dict[str, Any]]) -> None:
        try:
            self._require_client().rpc(
                "upsert_controller_heartbeat",
                {
                    "p_device_identifier": health.device_identifier,
                    "p_hostname": health.hostname,
                    "p_agent_version": health.agent_version,
                    "p_docker_connected": health.docker_connected,
                    "p_system_metrics": system_metrics,
                    "p_gpu_metrics": gpu_metrics,
                },
            ).execute()
        except Exception as exc:
            raise SupabaseUnavailableError(f"Failed to send heartbeat: {exc}") from exc


class RealtimeSubscriptionManager:
    """Subscribes to Supabase Realtime postgres_changes using acreate_client."""

    def __init__(
        self,
        settings: DockVITSettings,
        on_change: Callable[[str, dict[str, Any]], None],
    ) -> None:
        self.settings = settings
        self.on_change = on_change
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.settings.is_supabase_configured:
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="dockvit-realtime", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _run_loop(self) -> None:
        asyncio.run(self._async_subscribe())

    async def _async_subscribe(self) -> None:
        tables = ("container_requests", "provisioning_jobs", "containers", "activity_logs")
        while not self._stop_event.is_set():
            try:
                client = await acreate_client(
                    self.settings.supabase_url,
                    self.settings.supabase_anon_key,
                )
                channel = client.channel("dockvit-realtime")
                for tbl in tables:
                    channel.on_postgres_changes(
                        event="*",
                        schema="public",
                        table=tbl,
                        callback=lambda payload, t=tbl: self.on_change(t, payload),
                    )
                await channel.subscribe()
                while not self._stop_event.is_set():
                    await asyncio.sleep(1.0)
            except Exception as exc:
                logger.warning("Realtime subscription disconnected: %s", exc)
                await asyncio.sleep(5.0)
