"""Tests for local controller security: service_role guard, header auth, and secret redaction."""

from __future__ import annotations

import base64
import json
from unittest.mock import MagicMock

import pytest

from dockvit.services.supabase_service import SupabaseService
from dockvit.core.config import DockVITSettings
from dockvit.core.credentials import redact_secrets


def _make_jwt(role: str) -> str:
    hdr = base64.urlsafe_b64encode(b'{"alg":"HS256"}').decode().rstrip("=")
    pay = base64.urlsafe_b64encode(json.dumps({"role": role}).encode()).decode().rstrip("=")
    return f"{hdr}.{pay}.sig"


def test_rejects_service_role_key() -> None:
    with pytest.raises(ValueError, match="service_role"):
        DockVITSettings(SUPABASE_URL="https://x.supabase.co", SUPABASE_ANON_KEY=_make_jwt("service_role"))


def test_supabase_connect_sends_controller_secret_header_without_login() -> None:
    settings = DockVITSettings(
        SUPABASE_URL="https://x.supabase.co",
        SUPABASE_ANON_KEY=_make_jwt("anon"),
        DOCKVIT_CONTROLLER_SECRET="local-machine-secret-1234567890",
    )
    captured: dict = {}

    def fake_factory(url: str, key: str, options=None):
        captured["url"] = url
        captured["key"] = key
        captured["options"] = options
        return MagicMock()

    svc = SupabaseService(settings=settings)
    assert svc.connect(client_factory=fake_factory) is True
    assert svc.is_connected is True
    assert captured["url"] == "https://x.supabase.co"
    assert captured["options"].headers["x-dockvit-controller-secret"] == "local-machine-secret-1234567890"


def test_supabase_connect_returns_false_when_unconfigured() -> None:
    settings = DockVITSettings(SUPABASE_URL="", SUPABASE_ANON_KEY="")
    svc = SupabaseService(settings=settings)
    assert svc.connect() is False
    assert svc.is_connected is False


def test_secret_redaction_strips_jwt_and_controller_secret() -> None:
    jwt_tok = _make_jwt("anon")
    redacted = redact_secrets(
        {
            "access_token": jwt_tok,
            "controller_secret": "super-secret-value",
            "x-dockvit-controller-secret": "super-secret-value",
            "msg": f"Bearer {jwt_tok}",
        }
    )
    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["controller_secret"] == "[REDACTED]"
    assert redacted["x-dockvit-controller-secret"] == "[REDACTED]"
    assert "[REDACTED_JWT]" in redacted["msg"]
