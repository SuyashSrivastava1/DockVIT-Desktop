"""Read-only configuration and connection diagnostics page (no login required)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from dockvit.core.config import DockVITSettings, env_file_path
from dockvit.desktop.formatting import pluralize
from dockvit.desktop.widgets.buttons import make_button
from dockvit.desktop.widgets.cards import Card, KeyValueGrid
from dockvit.desktop.widgets.page import Page


def _config_card(title: str, items: list[tuple[str, str]]) -> Card:
    card = Card(title)
    grid = KeyValueGrid(label_width=140)
    grid.set_items(items)
    card.body.addWidget(grid)
    card.body.addStretch()
    return card


class SettingsPage(Page):
    """Shows the active configuration by area and tests the two connections."""

    test_agent_requested = Signal()
    test_supabase_requested = Signal()

    def __init__(
        self, settings: DockVITSettings, config_error: str | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(
            "Settings",
            "Read at startup from the config file and environment variables. Restart DockVIT to apply changes.",
            parent,
        )
        test_agent = make_button("Test agent")
        test_agent.clicked.connect(self.test_agent_requested.emit)
        test_supabase = make_button("Test Supabase")
        test_supabase.clicked.connect(self.test_supabase_requested.emit)
        self.actions.addWidget(test_agent)
        self.actions.addWidget(test_supabase)

        supabase_url = settings.supabase_url or ("Unknown" if config_error else "Not configured (local only)")
        secret_state = "Unknown" if config_error else "Not set"
        if settings.controller_secret.strip():
            secret_state = "Set (hidden)"
        self.add_row(
            _config_card(
                "Access and sync",
                [
                    ("Config file", config_error or str(env_file_path())),
                    ("Access", "This machine only, no login"),
                    ("Supabase URL", supabase_url),
                    ("Controller secret", secret_state),
                ],
            ),
            _config_card(
                "Agent",
                [
                    ("Socket", settings.agent_socket_path),
                    ("Data folder", str(settings.data_dir)),
                    ("Agent logs", str(settings.log_dir)),
                    ("Desktop logs", str(settings.desktop_log_dir)),
                ],
            ),
        )
        self.add_row(
            _config_card(
                "Provisioning",
                [
                    ("Docker image", settings.docker_image),
                    ("Shared volume", settings.shared_volume),
                    ("Lock file", str(settings.lock_file_path)),
                    ("Script timeout", pluralize(settings.script_timeout_seconds, "second")),
                ],
            ),
            _config_card(
                "Limits and intervals",
                [
                    ("Max CPU per container", pluralize(settings.max_cpu_cores, "core")),
                    ("Expiry warning", pluralize(settings.expiry_warning_days, "day")),
                    ("Refresh every", pluralize(settings.poll_interval_seconds, "second")),
                    ("Heartbeat every", pluralize(settings.heartbeat_interval_seconds, "second")),
                ],
            ),
        )
        self.body.addStretch(1)
