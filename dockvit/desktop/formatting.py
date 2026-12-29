"""Display formatting shared by every page, so values read the same everywhere."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta, timezone
from typing import Any

from dockvit.models.container import ContainerInfo

EMPTY = "—"
CONTAINERS_UNAVAILABLE = "Docker could not be read"


def _to_local(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone()


def format_datetime(value: datetime | None) -> str:
    """Format a timestamp in the machine's local time zone."""
    return _to_local(value).strftime("%d %b %Y, %H:%M") if value else EMPTY


def format_time(value: datetime | None) -> str:
    return _to_local(value).strftime("%H:%M:%S") if value else EMPTY


def format_date(value: date | None) -> str:
    return value.strftime("%d %b %Y") if value else EMPTY


def format_relative_days(days: int | None) -> str:
    if days is None:
        return EMPTY
    if days == 0:
        return "today"
    if days < 0:
        return f"{pluralize(-days, 'day')} ago"
    return f"in {pluralize(days, 'day')}"


def format_duration(value: timedelta | float | None) -> str:
    """Format a duration using its two most significant units."""
    if value is None:
        return EMPTY
    seconds = int(value.total_seconds() if isinstance(value, timedelta) else value)
    if seconds < 0:
        return EMPTY
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f"{days} d {hours} h"
    if hours:
        return f"{hours} h {minutes} min"
    return f"{minutes} min {secs} s" if minutes else f"{secs} s"


def format_gb(gigabytes: float) -> str:
    if gigabytes >= 1024:
        return f"{gigabytes / 1024:.2f} TB"
    return f"{gigabytes:.0f} GB" if gigabytes >= 100 or gigabytes == int(gigabytes) else f"{gigabytes:.1f} GB"


def format_mb(megabytes: float | None) -> str:
    if megabytes is None:
        return EMPTY
    return format_gb(megabytes / 1024) if megabytes >= 1024 else f"{megabytes:.0f} MB"


def format_rate(bytes_per_second: float) -> str:
    value = max(0.0, bytes_per_second)
    for unit in ("B/s", "KB/s", "MB/s"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B/s" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB/s"


def format_memory_spec(spec: str | None) -> str:
    """Turn a Docker memory limit such as `64g` into `64 GB`."""
    if not spec:
        return EMPTY
    cleaned = spec.strip()
    unit = {"g": "GB", "m": "MB"}.get(cleaned[-1:].lower())
    return f"{cleaned[:-1]} {unit}" if unit and cleaned[:-1].isdigit() else cleaned


def format_cores(cores: float | None) -> str:
    return f"{cores:g} {'core' if cores == 1 else 'cores'}" if cores else EMPTY


def format_gpu(assignment: str | None) -> str:
    if not assignment or assignment == "none":
        return EMPTY
    return "All GPUs" if assignment == "all" else f"GPU {assignment.replace(',', ', ')}"


def pluralize(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def humanize(identifier: str) -> str:
    """Turn `request_approved` or `SYNC_FAILED` into sentence case, keeping known acronyms."""
    acronyms = {"id": "ID", "gpu": "GPU", "cpu": "CPU", "ram": "RAM", "ssh": "SSH", "shm": "SHM"}
    words = identifier.replace("_", " ").strip().lower().split()
    text = " ".join(acronyms.get(word, word) for word in words)
    return text[:1].upper() + text[1:]


def format_details(details: dict[str, Any]) -> str:
    """Summarise a log entry's structured details on one line."""
    parts = [f"{humanize(str(k))}: {v}" for k, v in details.items() if v not in (None, "")]
    return " · ".join(parts) or EMPTY


def plain_tooltip(text: str) -> str:
    """Wrap untrusted text so a tooltip never interprets it as markup."""
    return f"<qt>{html.escape(text)}</qt>" if text else ""


def container_uses_gpu(container: ContainerInfo, index: str) -> bool:
    assigned = {part.strip() for part in (container.gpu_assignment or "").split(",")}
    return index in assigned or "all" in assigned
