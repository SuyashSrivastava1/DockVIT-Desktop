"""Container expiry evaluation and its display-only lookup from requests."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from dockvit.core.expiry import annotate_expiry, with_request_expiry
from dockvit.models.container import ContainerInfo, ExpiryState
from dockvit.models.request import ContainerRequest

TODAY = date(2026, 6, 15)


def _container(**fields) -> ContainerInfo:
    return ContainerInfo(docker_id="abc", name="54102", image="img", status="running", **fields)


def _request(end_date: date) -> ContainerRequest:
    return ContainerRequest(
        id="req-1",
        employee_id="54102",
        full_name="Test User",
        institutional_email="test@example.com",
        purpose_of_usage="testing",
        start_date=end_date - timedelta(days=30),
        end_date=end_date,
    )


@pytest.mark.parametrize(
    ("offset", "state"),
    [
        (-1, ExpiryState.EXPIRED),
        (0, ExpiryState.EXPIRING_SOON),
        (7, ExpiryState.EXPIRING_SOON),
        (8, ExpiryState.OK),
    ],
)
def test_annotate_expiry_boundaries(offset: int, state: ExpiryState) -> None:
    [container] = annotate_expiry([_container(end_date=TODAY + timedelta(days=offset))], 7, TODAY)
    assert container.expiry_state == state
    assert container.days_until_expiry == offset


def test_missing_end_date_comes_from_the_matching_request() -> None:
    original = _container(request_id="req-1")
    [resolved] = with_request_expiry([original], [_request(TODAY + timedelta(days=3))], 7, TODAY)
    assert resolved.end_date == TODAY + timedelta(days=3)
    assert resolved.expiry_state == ExpiryState.EXPIRING_SOON
    assert original.end_date is None


def test_container_without_a_matching_request_stays_unknown() -> None:
    containers = [_container(), _container(request_id="other")]
    resolved = with_request_expiry(containers, [_request(TODAY)], 7, TODAY)
    assert {c.expiry_state for c in resolved} == {ExpiryState.UNKNOWN}
