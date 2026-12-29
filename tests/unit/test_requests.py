"""Tests for request retrieval, approval, rejection, and Supabase unavailability."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from dockvit.models.request import RequestStatus
from dockvit.services.request_service import RequestService
from dockvit.services.supabase_service import SupabaseService, SupabaseUnavailableError
from dockvit.core.config import DockVITSettings


def _sample_row(req_id: str = "req-1", status: str = "pending") -> dict:
    return {
        "id": req_id,
        "employee_id": "53661",
        "full_name": "Dr. Aarav",
        "mobile_number": "9999999999",
        "institutional_email": "aarav@vit.ac.in",
        "purpose_of_usage": "LLM fine-tuning",
        "expected_outcome": "Paper",
        "storage_required": "200GB",
        "ram_required": "128GB",
        "gpu_performance_required": "High",
        "python_packages": "torch",
        "start_date": date.today().isoformat(),
        "end_date": date.today().isoformat(),
        "status": status,
    }


def test_request_retrieval_and_filtering() -> None:
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.order.return_value.execute.return_value = SimpleNamespace(
        data=[_sample_row("r1", "pending"), _sample_row("r2", "approved")]
    )
    sb = SupabaseService(DockVITSettings(), client=mock_client)
    svc = RequestService(sb)
    rows, total = svc.list_requests(search="53661")
    assert total == 2
    assert rows[0].status == RequestStatus.PENDING


def test_approval_workflow_calls_atomic_rpc() -> None:
    mock_client = MagicMock()
    mock_client.rpc.return_value.execute.return_value = SimpleNamespace(
        data={"request_id": "req-1", "allocation_id": "alloc-1", "job_id": "job-1"}
    )
    sb = SupabaseService(DockVITSettings(), client=mock_client)
    svc = RequestService(sb)
    res = svc.approve_request("req-1", "53661", 32, "128g", "2g", "0", "Approved")
    assert res["job_id"] == "job-1"
    mock_client.rpc.assert_called_once()


def test_rejection_workflow() -> None:
    mock_client = MagicMock()
    mock_client.rpc.return_value.execute.return_value = SimpleNamespace(data={"status": "rejected"})
    sb = SupabaseService(DockVITSettings(), client=mock_client)
    svc = RequestService(sb)
    res = svc.reject_request("req-1", "Insufficient details")
    assert res["status"] == "rejected"


def test_supabase_unavailable_raises() -> None:
    sb = SupabaseService(DockVITSettings(), client=None)
    with pytest.raises(SupabaseUnavailableError):
        sb.fetch_requests()
