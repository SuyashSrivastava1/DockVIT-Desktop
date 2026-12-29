"""Structured logging with automatic secret redaction."""

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from dockvit.core.credentials import redact_secrets


class SecretRedactingFilter(logging.Filter):
    """Redacts JWTs, Bearer tokens, and sensitive fields from all log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = redact_secrets(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(redact_secrets(a) for a in record.args)
        return True


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, datefmt="%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(
    log_dir: Path,
    component: str = "dockvit",
    level: int = logging.INFO,
) -> logging.Logger:
    """Configure rotating JSON file logging and console output."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{component}.log"

    root = logging.getLogger()
    root.setLevel(level)

    # Avoid duplicate handlers if reconfigured
    for existing in list(root.handlers):
        root.removeHandler(existing)

    redactor = SecretRedactingFilter()

    file_handler = RotatingFileHandler(
        log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(JsonLogFormatter())
    file_handler.addFilter(redactor)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    console_handler.addFilter(redactor)

    root.addHandler(file_handler)
    root.addHandler(console_handler)
    return logging.getLogger(component)
