"""PySide6 UI smoke & responsiveness tests (offscreen, no login)."""

from __future__ import annotations

import os
import time
from dataclasses import replace
from unittest.mock import MagicMock

from PySide6.QtCore import QThreadPool

from dockvit.services.agent_client import AgentClient
from dockvit.services.docker_service import DockerService
from dockvit.services.gpu_service import GpuService
from dockvit.services.supabase_service import SupabaseService
from dockvit.services.system_service import SystemService
from dockvit.desktop.main_window import MainWindow
from dockvit.core.config import DockVITSettings
from dockvit.desktop.formatting import EMPTY
from dockvit.desktop.workers.base import FunctionWorker
from dockvit.desktop.workers.monitoring import collect_demo_monitoring

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_main_window_opens_directly_without_login_in_local_mode(qtbot) -> None:
    settings = DockVITSettings(SUPABASE_URL="", SUPABASE_ANON_KEY="")
    docker_mock = MagicMock(spec=DockerService)
    docker_mock.is_available.return_value = False
    win = MainWindow(
        settings=settings,
        supabase_service=SupabaseService(settings),
        docker_service=docker_mock,
        gpu_service=GpuService(),
        system_service=SystemService(docker_service=docker_mock),
        agent_client=AgentClient(settings),
        demo_mode=False,
    )
    qtbot.addWidget(win)
    assert "DEMO MODE" not in win.windowTitle()
    assert len(win.nav_buttons) == 8
    win._poll_timer.stop()


def test_main_window_demo_mode_navigation_and_direct_provision(qtbot) -> None:
    settings = DockVITSettings()
    win = MainWindow(
        settings=settings,
        supabase_service=SupabaseService(settings),
        docker_service=DockerService(),
        gpu_service=GpuService(),
        system_service=SystemService(),
        agent_client=AgentClient(settings),
        demo_mode=True,
    )
    qtbot.addWidget(win)
    assert "DEMO MODE" in win.windowTitle()

    for idx in range(len(win.nav_buttons)):
        win.switch_page(idx)
        assert win.stack.currentIndex() == idx

    # Verify Direct Local Container mode validates and emits signal
    alloc = win.allocations_page
    alloc.set_direct_mode(True)
    alloc.manual_emp_input.setText("54888")
    alloc.cpu_spin.setValue(16)
    alloc.ram_input.setText("64g")
    alloc.shm_input.setText("4g")
    assert alloc.approve_btn.isEnabled()
    assert "54888 16 64g 4g 0" in alloc.preview_label.text()

    alloc.approve_btn.click()
    assert any(c.name == "54888" for c in win.demo_service.containers)
    win._poll_timer.stop()


def test_background_worker_does_not_block_ui(qtbot) -> None:
    results: list[str] = []

    def slow_task() -> str:
        time.sleep(0.05)
        return "done"

    worker = FunctionWorker(slow_task)
    worker.signals.result.connect(results.append)
    QThreadPool.globalInstance().start(worker)
    qtbot.waitUntil(lambda: results == ["done"], timeout=3000)


def test_unknown_container_counts_are_not_shown_as_zero(qtbot) -> None:
    settings = DockVITSettings(SUPABASE_URL="", SUPABASE_ANON_KEY="")
    win = MainWindow(
        settings=settings,
        supabase_service=SupabaseService(settings),
        docker_service=MagicMock(spec=DockerService),
        gpu_service=GpuService(),
        system_service=SystemService(),
        agent_client=AgentClient(settings),
        demo_mode=True,
    )
    qtbot.addWidget(win)
    win._poll_timer.stop()
    snapshot = collect_demo_monitoring(win.demo_service)
    tile = win.dashboard_page.running_tile.value_label

    win._on_monitoring_result(replace(snapshot, containers=None))
    assert tile.text() == EMPTY
    assert win.containers_page.cpu_tile.value_label.text() == EMPTY

    win._on_monitoring_result(replace(snapshot, containers=[]))
    assert tile.text() == "0"
    win._on_monitoring_result(snapshot)
    assert tile.text() == "1"
