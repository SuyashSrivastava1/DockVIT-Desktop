"""Design tokens: the single source of colour for the stylesheet and painted widgets."""

from __future__ import annotations

# Surfaces, from the page background up
CANVAS = "#0B0F17"
CHROME = "#0E1420"
SURFACE = "#121926"
RAISED = "#1B2435"
HOVER = "#243047"
SELECTED = "#1A2A47"

BORDER = "#1F2A3C"
BORDER_STRONG = "#33415A"

# Text
TEXT = "#F1F4F9"
TEXT_SECONDARY = "#A3AEC0"
TEXT_MUTED = "#7F8CA1"

# Accent, also used for every single-series chart and healthy meter
ACCENT = "#3B82F6"
ACCENT_STRONG = "#2563EB"
ACCENT_HOVER = "#1D4ED8"
ACCENT_TRACK = "#1C2D4D"
LINK = "#93C5FD"

# Status tones: (tinted background, readable foreground)
TONES: dict[str, tuple[str, str]] = {
    "success": ("#10302A", "#4ADE9C"),
    "warning": ("#36290F", "#FBBF24"),
    "danger": ("#3A1A20", "#FCA5A5"),
    "info": ("#172B4D", "#93C5FD"),
    "neutral": ("#222C3D", "#B6C0D0"),
}

# Meter fill and matching track per severity
METER_COLORS: dict[str, tuple[str, str]] = {
    "normal": (ACCENT, ACCENT_TRACK),
    "warning": ("#F59E0B", "#3B2C10"),
    "danger": ("#EF4444", "#3F1D22"),
}

_STATUS_TONES = {
    "ok": "success",
    "running": "success",
    "approved": "success",
    "succeeded": "success",
    "confirmed": "success",
    "pending": "warning",
    "paused": "warning",
    "restarting": "warning",
    "expiring_soon": "warning",
    "warn": "warning",
    "warning": "warning",
    "queued": "info",
    "claimed": "info",
    "info": "info",
    "rejected": "danger",
    "failed": "danger",
    "expired": "danger",
    "error": "danger",
    "dead": "danger",
    "sync_failed": "danger",
}


def tone_for(status: str) -> str:
    """Map a domain status (`running`, `failed`, ...) or tone name to a tone."""
    key = status.strip().lower()
    return key if key in TONES else _STATUS_TONES.get(key, "neutral")


def severity_for(percent: float, warning: float = 75.0, danger: float = 90.0) -> str:
    """Return the meter severity for a utilisation percentage."""
    if percent >= danger:
        return "danger"
    return "warning" if percent >= warning else "normal"
