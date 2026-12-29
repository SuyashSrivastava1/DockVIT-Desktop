"""Main DockVIT Desktop application window (local-only, no login required)."""

from __future__ import annotations

from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from models.container import ContainerInfo
from models.ipc import IpcOperation, IpcResponse
from models.provisioning_job import ActivityLogEntry, ProvisioningJob
from models.request import ContainerRequest
from services.agent_client import AgentClient
from services.demo_service import DemoService
from services.docker_service import DockerService
from services.gpu_service import GpuService
from services.request_service import RequestService
from services.supabase_service import SupabaseService
from services.system_service import SystemService
from ui.allocations_page import AllocationsPage
from ui.containers_page import ContainersPage
from ui.dashboard import DashboardPage
from ui.logs_page import LogsPage
from ui.monitoring_page import GpuMonitoringPage, SystemMonitoringPage
from ui.requests_page import RequestsPage
from ui.settings_page import SettingsPage
from ui.widgets.cards import HealthPill
from ui.widgets.dialogs import ContainerInspectDialog, ContainerLogsDialog
from ui.widgets.loading import LoadingBanner
from ui.widgets.toast import ToastManager
from utils.config import DockVITSettings
from workers.base_worker import FunctionWorker
from workers.monitoring_worker import MonitoringSnapshot, make_monitoring_worker
from workers.provisioning_worker import make_container_action_worker
from workers.request_worker import make_approve_request_worker, make_reject_request_worker


class MainWindow(QMainWindow):
    """Primary DockVIT local administrator window."""

    def __init__(
        self,
        settings: DockVITSettings,
        supabase_service: SupabaseService,
        docker_service: DockerService,
        gpu_service: GpuService,
        system_service: SystemService,
        agent_client: AgentClient,
        demo_mode: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.supabase_service = supabase_service
        self.docker_service = docker_service
        self.gpu_service = gpu_service
        self.system_service = system_service
        self.agent_client = agent_client
        self.demo_mode = demo_mode
        self.demo_service = DemoService()
        self.request_service = RequestService(supabase_service, max_cpu_cores=settings.max_cpu_cores)

        self._requests: list[ContainerRequest] = []
        self._jobs: list[ProvisioningJob] = []
        self._logs: list[ActivityLogEntry] = []

        self.setWindowTitle(
            "DockVIT — Local Docker & H100 Controller" + (" [DEMO MODE]" if demo_mode else "")
        )
        self.resize(1360, 860)

        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Sidebar
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 16, 14, 16)
        sb_layout.setSpacing(6)

        sb_title = QLabel("DockVIT")
        sb_title.setObjectName("SidebarTitle")
        sb_sub = QLabel("2× NVIDIA H100 Controller")
        sb_sub.setObjectName("SidebarSubtitle")
        sb_layout.addWidget(sb_title)
        sb_layout.addWidget(sb_sub)
        sb_layout.addSpacing(14)

        self.nav_buttons: list[QPushButton] = []
        nav_items = [
            "Dashboard",
            "Requests",
            "Resource Allocations",
            "Containers",
            "GPU Monitoring",
            "System Monitoring",
            "Activity Logs",
            "Settings",
        ]
        for idx, label in enumerate(nav_items):
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.clicked.connect(lambda _=False, i=idx: self.switch_page(i))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_layout.addStretch()
        outer.addWidget(sidebar)

        # Right area: Demo banner + TopBar + Loading + Stack
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        if self.demo_mode:
            demo_banner = QLabel(
                "DEMO MODE ACTIVE — Simulated 2× H100 & Mock Data. No real Docker or Supabase operations are performed."
            )
            demo_banner.setObjectName("DemoBanner")
            right_col.addWidget(demo_banner)

        top_bar = QWidget()
        top_bar.setObjectName("TopBar")
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(16, 8, 16, 8)
        tb_layout.setSpacing(10)

        self.pill_agent = HealthPill("Agent: —", "warn")
        self.pill_docker = HealthPill("Docker: —", "warn")
        self.pill_supabase = HealthPill("Supabase: —", "warn")
        tb_layout.addWidget(self.pill_agent)
        tb_layout.addWidget(self.pill_docker)
        tb_layout.addWidget(self.pill_supabase)
        tb_layout.addStretch()

        mode_lbl = QLabel("DEMO MODE" if demo_mode else "Local Controller (Direct Access)")
        mode_lbl.setStyleSheet("color: #9CA3AF; font-size: 12px;")
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_all)
        tb_layout.addWidget(mode_lbl)
        tb_layout.addWidget(refresh_btn)
        right_col.addWidget(top_bar)

        self.loading_banner = LoadingBanner("Synchronizing...")
        right_col.addWidget(self.loading_banner)

        self.stack = QStackedWidget()
        self.dashboard_page = DashboardPage()
        self.requests_page = RequestsPage()
        self.allocations_page = AllocationsPage(max_cpu_cores=settings.max_cpu_cores)
        self.containers_page = ContainersPage()
        self.gpu_page = GpuMonitoringPage()
        self.system_page = SystemMonitoringPage()
        self.logs_page = LogsPage()
        self.settings_page = SettingsPage(settings)

        for page in (
            self.dashboard_page,
            self.requests_page,
            self.allocations_page,
            self.containers_page,
            self.gpu_page,
            self.system_page,
            self.logs_page,
            self.settings_page,
        ):
            self.stack.addWidget(page)

        right_col.addWidget(self.stack, 1)
        outer.addLayout(right_col, 1)

        self.toast = ToastManager(self)
        self._wire_signals()
        self.switch_page(0)

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self.refresh_all)
        self._poll_timer.start(settings.poll_interval_seconds * 1000)
        QTimer.singleShot(100, self.refresh_all)

    def _wire_signals(self) -> None:
        self.requests_page.allocate_requested.connect(self._on_allocate_from_request)
        self.requests_page.reject_requested.connect(self._on_reject_request)
        self.allocations_page.approve_submitted.connect(self._on_approve_request)
        self.allocations_page.direct_provision_submitted.connect(self._on_direct_provision)
        self.containers_page.container_action.connect(self._on_container_action)
        self.settings_page.test_agent_requested.connect(self._on_test_agent)
        self.settings_page.test_supabase_requested.connect(self._on_test_supabase)

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if i == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def refresh_all(self) -> None:
        self.loading_banner.start("Refreshing monitoring & data...")
        mon_worker = make_monitoring_worker(
            demo_mode=self.demo_mode,
            demo_service=self.demo_service,
            agent_client=self.agent_client,
            docker_service=self.docker_service,
            gpu_service=self.gpu_service,
            system_service=self.system_service,
        )
        mon_worker.signals.result.connect(self._on_monitoring_result)
        mon_worker.signals.error.connect(lambda err: self.toast.show(err, "error"))
        mon_worker.signals.finished.connect(self.loading_banner.stop)
        QThreadPool.globalInstance().start(mon_worker)

        if self.demo_mode:
            self._requests = list(self.demo_service.requests)
            self._jobs = list(self.demo_service.jobs)
            self._logs = list(self.demo_service.logs)
            self.requests_page.set_requests(self._requests)
            self.logs_page.set_logs(self._logs)
        elif self.supabase_service.is_connected:
            sb_worker = FunctionWorker(self._fetch_supabase_bundle)
            sb_worker.signals.result.connect(self._on_supabase_bundle)
            sb_worker.signals.error.connect(self._on_supabase_error)
            QThreadPool.globalInstance().start(sb_worker)
        else:
            self.pill_supabase.set_status("Supabase: Local Only", "warn")

    def _fetch_supabase_bundle(
        self,
    ) -> tuple[list[ContainerRequest], list[ProvisioningJob], list[ActivityLogEntry]]:
        reqs = self.supabase_service.fetch_requests()
        jobs = self.supabase_service.fetch_provisioning_jobs()
        logs = self.supabase_service.fetch_activity_logs()
        return reqs, jobs, logs

    def _on_supabase_bundle(
        self, bundle: tuple[list[ContainerRequest], list[ProvisioningJob], list[ActivityLogEntry]]
    ) -> None:
        self._requests, self._jobs, self._logs = bundle
        self.requests_page.set_requests(self._requests)
        self.logs_page.set_logs(self._logs)
        self.pill_supabase.set_connected("Supabase", True)

    def _on_supabase_error(self, err: str) -> None:
        self.pill_supabase.set_connected("Supabase", False)
        self.toast.show(f"Supabase: {err}", "warning")

    def _on_monitoring_result(self, snapshot: MonitoringSnapshot) -> None:
        self.pill_agent.set_connected("Agent", snapshot.agent.reachable)
        self.pill_docker.set_connected("Docker", snapshot.system.docker_connected)
        if self.demo_mode:
            self.pill_supabase.set_connected("Supabase", True)

        self.dashboard_page.update_data(snapshot, self._requests, self._jobs, self._logs)
        self.allocations_page.set_data(self._requests, self._jobs, snapshot.containers)
        self.containers_page.set_containers(snapshot.containers)
        self.gpu_page.update_snapshot(snapshot)
        self.system_page.update_snapshot(snapshot)

    def _on_allocate_from_request(self, req: ContainerRequest) -> None:
        self.allocations_page.select_request(req)
        self.switch_page(2)

    def _on_direct_provision(self, emp_id: str, cpu: int, ram: str, shm: str, gpu_id: str) -> None:
        if self.demo_mode:
            self.demo_service.direct_provision(emp_id, cpu, ram, shm, gpu_id)
            self.toast.show(f"DEMO: Provisioned container {emp_id} on GPU {gpu_id}.", "success")
            self.refresh_all()
            return

        worker = FunctionWorker(
            self.agent_client.call,
            IpcOperation.CREATE_CONTAINER,
            {
                "employee_id": emp_id,
                "cpu_cores": cpu,
                "ram": ram,
                "shm": shm,
                "gpu_id": gpu_id,
            },
        )
        worker.signals.result.connect(
            lambda resp: self._handle_ipc_action_result(IpcOperation.CREATE_CONTAINER, emp_id, resp)
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Direct provisioning failed: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_approve_request(
        self, req_id: str, emp_id: str, cpu: int, ram: str, shm: str, gpu_id: str, notes: str
    ) -> None:
        if self.demo_mode:
            self.demo_service.approve_request(req_id, cpu, ram, shm, gpu_id, notes)
            self.toast.show(f"DEMO: Approved {emp_id} on GPU {gpu_id}.", "success")
            self.refresh_all()
            return

        worker = make_approve_request_worker(
            self.request_service, req_id, emp_id, cpu, ram, shm, gpu_id, notes
        )
        worker.signals.result.connect(
            lambda _res: (
                self.toast.show(f"Approved {emp_id} & queued provisioning.", "success"),
                self.refresh_all(),
            )
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Approval failed: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_reject_request(self, req_id: str, notes: str) -> None:
        if self.demo_mode:
            self.demo_service.reject_request(req_id, notes)
            self.toast.show("DEMO: Request rejected.", "warning")
            self.refresh_all()
            return

        worker = make_reject_request_worker(self.request_service, req_id, notes)
        worker.signals.result.connect(
            lambda _res: (self.toast.show("Request rejected.", "warning"), self.refresh_all())
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Rejection failed: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_container_action(self, op: IpcOperation, name: str) -> None:
        if self.demo_mode:
            if op == IpcOperation.GET_CONTAINER_LOGS:
                ContainerLogsDialog(name, "[DEMO] sshd listening on port 22\n", self).exec()
                return
            if op == IpcOperation.INSPECT_CONTAINER:
                c = next((x for x in self.demo_service.containers if x.name == name), None)
                if c:
                    ContainerInspectDialog(c, self).exec()
                return
            action_name = op.value.replace("_CONTAINER", "")
            self.demo_service.container_action(name, action_name)
            self.toast.show(f"DEMO: {action_name} executed for {name}.", "success")
            self.refresh_all()
            return

        worker = make_container_action_worker(self.agent_client, op, name)
        worker.signals.result.connect(lambda resp: self._handle_ipc_action_result(op, name, resp))
        worker.signals.error.connect(lambda err: self.toast.show(f"Agent IPC error: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _handle_ipc_action_result(self, op: IpcOperation, name: str, resp: IpcResponse) -> None:
        if not resp.ok:
            self.toast.show(resp.error or "Container operation failed.", "error")
            return
        if op == IpcOperation.GET_CONTAINER_LOGS and isinstance(resp.data, dict):
            ContainerLogsDialog(name, str(resp.data.get("logs", "")), self).exec()
            return
        if op == IpcOperation.INSPECT_CONTAINER and isinstance(resp.data, dict):
            ContainerInspectDialog(ContainerInfo.model_validate(resp.data), self).exec()
            return
        self.toast.show(f"{op.value} succeeded for {name}.", "success")
        self.refresh_all()

    def _on_test_agent(self) -> None:
        if self.demo_mode:
            self.toast.show("DEMO MODE: Agent simulated as healthy.", "info")
            return
        worker = FunctionWorker(self.agent_client.call, IpcOperation.GET_AGENT_HEALTH)
        worker.signals.result.connect(
            lambda r: self.toast.show(
                "Agent IPC reachable!" if r.ok else (r.error or "Agent error"),
                "success" if r.ok else "error",
            )
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Agent unreachable: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_test_supabase(self) -> None:
        if self.demo_mode:
            self.toast.show("DEMO MODE: Supabase simulated as connected.", "info")
            return
        if not self.supabase_service.is_connected:
            self.toast.show("Supabase is not configured in .env (running in local-only mode).", "warning")
            return
        worker = FunctionWorker(self.supabase_service.ping)
        worker.signals.result.connect(
            lambda ok: self.toast.show(
                "Supabase connected!" if ok else "Supabase unreachable.",
                "success" if ok else "error",
            )
        )
        QThreadPool.globalInstance().start(worker)

    def closeEvent(self, event: object) -> None:  # noqa: N802
        self._poll_timer.stop()
        super().closeEvent(event)  # type: ignore[arg-type]
