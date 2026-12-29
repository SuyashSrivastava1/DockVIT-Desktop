"""DockVIT Desktop application entrypoint (local machine, no login screen)."""

from __future__ import annotations

import argparse
import logging
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from dockvit.core.config import env_file_error, load_settings
from dockvit.core.log_config import configure_logging
from dockvit.desktop.main_window import MainWindow
from dockvit.desktop.theme import ICONS_DIR, apply_theme
from dockvit.services.agent_client import AgentClient
from dockvit.services.docker_service import DockerService
from dockvit.services.gpu_service import GpuService
from dockvit.services.supabase_service import SupabaseService
from dockvit.services.system_service import SystemService

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DockVIT Desktop Administrator (Local Machine)")
    parser.add_argument("--demo", action="store_true", help="Launch in clearly labelled DEMO MODE")
    args = parser.parse_args(argv)

    settings = load_settings()
    configure_logging(settings.desktop_log_dir, component="dockvit-desktop")
    config_error = env_file_error()
    if config_error:
        logger.warning("%s", config_error)

    app = QApplication(sys.argv)
    app.setApplicationName("DockVIT")
    app.setWindowIcon(QIcon(str(ICONS_DIR / "dockvit.svg")))
    apply_theme(app)

    supabase_service = SupabaseService(settings=settings)
    if not args.demo and settings.is_supabase_configured:
        try:
            supabase_service.connect()
            logger.info("Connected to Supabase using local controller configuration.")
        except Exception as exc:
            logger.warning("Could not initialize Supabase client at startup: %s", exc)

    docker_service = DockerService()
    window = MainWindow(
        settings=settings,
        supabase_service=supabase_service,
        docker_service=docker_service,
        gpu_service=GpuService(),
        system_service=SystemService(docker_service=docker_service, docker_image=settings.docker_image),
        agent_client=AgentClient(settings=settings),
        demo_mode=args.demo,
        config_error=config_error,
    )
    window.show()
    return app.exec()
