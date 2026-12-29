"""Entrypoint for local-only DockVIT Desktop application (no login screen)."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from services.agent_client import AgentClient
from services.docker_service import DockerService
from services.gpu_service import GpuService
from services.logging_service import configure_logging
from services.supabase_service import SupabaseService
from services.system_service import SystemService
from ui.main_window import MainWindow
from utils.config import DockVITSettings

logger = logging.getLogger(__name__)


def _load_stylesheet(app: QApplication) -> None:
    qss_path = Path(__file__).resolve().parent / "assets" / "styles" / "dark_theme.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DockVIT Desktop Administrator (Local Machine)")
    parser.add_argument("--demo", action="store_true", help="Launch in clearly labelled DEMO MODE")
    args = parser.parse_args(argv)

    settings = DockVITSettings()
    settings.ensure_directories()
    configure_logging(settings.log_dir, component="dockvit-desktop")

    app = QApplication(sys.argv)
    app.setApplicationName("DockVIT")
    _load_stylesheet(app)

    icon_path = Path(__file__).resolve().parent / "assets" / "icons" / "dockvit.svg"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    supabase_service = SupabaseService(settings=settings)
    if not args.demo and settings.is_supabase_configured:
        try:
            supabase_service.connect()
            logger.info("Connected to Supabase using local controller configuration.")
        except Exception as exc:
            logger.warning("Could not initialize Supabase client at startup: %s", exc)

    docker_service = DockerService()
    gpu_service = GpuService()
    system_service = SystemService(docker_service=docker_service, docker_image=settings.docker_image)
    agent_client = AgentClient(settings=settings)

    win = MainWindow(
        settings=settings,
        supabase_service=supabase_service,
        docker_service=docker_service,
        gpu_service=gpu_service,
        system_service=system_service,
        agent_client=agent_client,
        demo_mode=args.demo,
    )
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
