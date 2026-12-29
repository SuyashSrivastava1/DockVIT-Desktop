"""Request management service wrapping validation and atomic Supabase RPCs."""

from __future__ import annotations

from typing import Any

from dockvit.models.request import ContainerRequest, RequestStatus
from dockvit.services.supabase_service import SupabaseService
from dockvit.core.validation import ProvisioningConfig


class RequestService:
    """Handles request retrieval, filtering, validation, approval, and rejection."""

    def __init__(self, supabase_service: SupabaseService, max_cpu_cores: int = 128) -> None:
        self._supabase = supabase_service
        self._max_cpu_cores = max_cpu_cores

    def list_requests(
        self,
        status: str | None = None,
        search: str = "",
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[ContainerRequest], int]:
        """Fetch, filter, and paginate container requests."""
        rows = self._supabase.fetch_requests(status=status)
        q = search.strip().lower()
        if q:
            rows = [
                r
                for r in rows
                if q in r.employee_id.lower()
                or q in r.full_name.lower()
                or q in r.institutional_email.lower()
                or q in r.purpose_of_usage.lower()
            ]
        total = len(rows)
        start = max(0, (page - 1) * page_size)
        return rows[start : start + page_size], total

    def approve_request(
        self,
        request_id: str,
        employee_id: str,
        cpu_cores: int,
        ram: str,
        shm: str,
        gpu_id: str,
        admin_notes: str = "",
    ) -> dict[str, Any]:
        """Validate resource allocation and invoke atomic approval RPC."""
        if cpu_cores > self._max_cpu_cores:
            raise ValueError(
                f"Requested CPU cores ({cpu_cores}) exceeds configured host limit ({self._max_cpu_cores})."
            )
        validated = ProvisioningConfig(
            employee_id=employee_id,
            cpu_cores=cpu_cores,
            ram=ram,
            shm=shm,
            gpu_id=gpu_id,  # type: ignore[arg-type]
        )
        return self._supabase.approve_request_rpc(
            request_id=request_id,
            cpu_cores=validated.cpu_cores,
            ram_limit=validated.ram,
            shm_size=validated.shm,
            gpu_id=validated.gpu_id,
            admin_notes=admin_notes,
            idempotency_key=f"approve:{request_id}",
        )

    def reject_request(self, request_id: str, admin_notes: str = "") -> dict[str, Any]:
        """Reject a pending request with administrative notes."""
        return self._supabase.reject_request_rpc(request_id=request_id, admin_notes=admin_notes)

    @staticmethod
    def pending_count(requests: list[ContainerRequest]) -> int:
        return sum(1 for r in requests if r.status == RequestStatus.PENDING)
