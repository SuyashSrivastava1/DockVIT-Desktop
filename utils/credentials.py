"""Secret redaction and JWT payload inspection utilities."""

from __future__ import annotations

import base64
import json
import re
from typing import Any

_JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE)
_SENSITIVE_KEYS = {
    "access_token",
    "refresh_token",
    "token",
    "secret",
    "password",
    "apikey",
    "api_key",
    "service_role",
    "authorization",
    "code_verifier",
    "ipc_token",
    "controller_secret",
    "x-dockvit-controller-secret",
}


def redact_secrets(value: Any) -> Any:
    """Recursively redact JWTs, Bearer tokens, and sensitive dictionary keys."""
    if isinstance(value, str):
        redacted = _JWT_PATTERN.sub("[REDACTED_JWT]", value)
        redacted = _BEARER_PATTERN.sub(r"\1[REDACTED_TOKEN]", redacted)
        return redacted
    if isinstance(value, dict):
        result: dict[Any, Any] = {}
        for k, v in value.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                result[k] = "[REDACTED]"
            else:
                result[k] = redact_secrets(v)
        return result
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_secrets(item) for item in value)
    return value


def decode_jwt_payload(token: str) -> dict[str, Any] | None:
    """Decode a JWT payload without verifying signature (for role inspection)."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        raw = base64.urlsafe_b64decode(payload_b64.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None
