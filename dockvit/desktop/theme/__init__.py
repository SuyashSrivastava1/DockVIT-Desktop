"""Theme loading: fills the stylesheet template with design tokens and applies it."""

from __future__ import annotations

from pathlib import Path
from string import Template

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from dockvit.desktop.theme import tokens

RESOURCES_DIR = Path(__file__).resolve().parents[1] / "resources"
ICONS_DIR = RESOURCES_DIR / "icons"
_STYLESHEET = Path(__file__).resolve().parent / "dark_theme.qss"


def build_stylesheet() -> str:
    """Render `dark_theme.qss`; an unknown `$TOKEN` raises instead of failing silently."""
    values = {k: v for k, v in vars(tokens).items() if k.isupper() and isinstance(v, str)}
    for tone, (background, foreground) in tokens.TONES.items():
        values[f"{tone.upper()}_BG"] = background
        values[f"{tone.upper()}_FG"] = foreground
    return Template(_STYLESHEET.read_text(encoding="utf-8")).substitute(values, ICONS=ICONS_DIR.as_posix())


def apply_theme(app: QApplication) -> None:
    """Apply the DockVIT look identically on Linux and Windows, whatever the desktop theme."""
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, tokens.CANVAS),
        (QPalette.ColorRole.WindowText, tokens.TEXT),
        (QPalette.ColorRole.Base, tokens.SURFACE),
        (QPalette.ColorRole.AlternateBase, tokens.RAISED),
        (QPalette.ColorRole.Text, tokens.TEXT),
        (QPalette.ColorRole.Button, tokens.RAISED),
        (QPalette.ColorRole.ButtonText, tokens.TEXT),
        (QPalette.ColorRole.ToolTipBase, tokens.RAISED),
        (QPalette.ColorRole.ToolTipText, tokens.TEXT),
        (QPalette.ColorRole.PlaceholderText, tokens.TEXT_MUTED),
        (QPalette.ColorRole.Highlight, tokens.ACCENT_STRONG),
        (QPalette.ColorRole.HighlightedText, "#FFFFFF"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(build_stylesheet())
