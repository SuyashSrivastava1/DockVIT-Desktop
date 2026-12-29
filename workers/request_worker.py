"""Background workers for request retrieval, approval, and rejection."""

from __future__ import annotations

from typing import Any

from services.request_service import RequestService
from workers.base_worker import FunctionWorker


def make_fetch_requests_worker(
    request_service: RequestService,
    status: str | None = None,
    search: str = "",
    page: int = 1,
    page_size: int = 25,
) -> FunctionWorker:
    return FunctionWorker(
        request_service.list_requests,
        status=status,
        search=search,
        page=page,
        page_size=page_size,
    )


def make_approve_request_worker(
    request_service: RequestService,
    request_id: str,
    employee_id: str,
    cpu_cores: int,
    ram: str,
    shm: str,
    gpu_id: str,
    admin_notes: str = "",
) -> FunctionWorker:
    return FunctionWorker(
        request_service.approve_request,
        request_id=request_id,
        employee_id=employee_id,
        cpu_cores=cpu_cores,
        ram=ram,
        shm=shm,
        gpu_id=gpu_id,
        admin_notes=admin_notes,
    )


def make_reject_request_worker(
    request_service: RequestService, request_id: str, admin_notes: str = ""
) -> FunctionWorker:
    return FunctionWorker(
        request_service.reject_request,
        request_id=request_id,
        admin_notes=admin_notes,
    )
