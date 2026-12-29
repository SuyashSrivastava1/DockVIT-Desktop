"""Main window: composes the pages and routes data and actions between them and the services."""

from __future__ import annotations

from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from dockvit.core.config import DockVITSettings
from dockvit.core.expiry import with_request_expiry
from dockvit.desktop.formatting import humanize
from dockvit.desktop.pages.activity_logs import LogsPage
from dockvit.desktop.pages.allocations import AllocationsPage
from dockvit.desktop.pages.containers import ContainersPage
from dockvit.desktop.pages.dashboard import DashboardPage
from dockvit.desktop.pages.gpu_monitoring import GpuMonitoringPage
from dockvit.desktop.pages.requests import RequestsPage
from dockvit.desktop.pages.settings import SettingsPage
from dockvit.desktop.pages.system_monitoring import SystemMonitoringPage
from dockvit.desktop.shell.sidebar import PageId, Sidebar
from dockvit.desktop.shell.top_bar import TopBar
from dockvit.desktop.statistics import count_requests
from dockvit.desktop.widgets.cards import make_label
from dockvit.desktop.widgets.dialogs import ContainerInspectDialog, ContainerLogsDialog
from dockvit.desktop.widgets.toast import ToastManager
from dockvit.desktop.workers.base import FunctionWorker
from dockvit.desktop.workers.containers import make_container_action_worker
from dockvit.desktop.workers.monitoring import MonitoringSnapshot, make_monitoring_worker
from dockvit.desktop.workers.requests import make_approve_request_worker, make_reject_request_worker
from dockvit.models.container import ContainerInfo
from dockvit.models.ipc import IpcOperation, IpcResponse
from dockvit.models.provisioning_job import ActivityLogEntry, ProvisioningJob
from dockvit.models.request import ContainerRequest
from dockvit.services.agent_client import AgentClient
from dockvit.services.demo_service import DemoService
from dockvit.services.docker_service import DockerService
from dockvit.services.gpu_service import GpuService
from dockvit.services.request_service import RequestService
from dockvit.services.supabase_service import SupabaseService
from dockvit.services.system_service import SystemService

Records = tuple[list[ContainerRequest], list[ProvisioningJob], list[ActivityLogEntry]]

_COMPLETED_ACTIONS = {
    IpcOperation.CREATE_CONTAINER: "created",
    IpcOperation.START_CONTAINER: "started",
    IpcOperation.STOP_CONTAINER: "stopped",
    IpcOperation.RESTART_CONTAINER: "restarted",
    IpcOperation.DELETE_CONTAINER: "deleted",
}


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
        config_error: str | None = None,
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
        self.config_error = config_error
        self.demo_service = DemoService()
        self.request_service = RequestService(supabase_service, max_cpu_cores=settings.max_cpu_cores)

        self._snapshot: MonitoringSnapshot | None = None
        self._requests: list[ContainerRequest] = []
        self._jobs: list[ProvisioningJob] = []
        self._logs: list[ActivityLogEntry] = []

        self.setWindowTitle("DockVIT" + (" [DEMO MODE]" if demo_mode else ""))
        self.resize(1360, 860)
        self.setMinimumSize(1240, 680)
        self._build_ui()
        self.toast = ToastManager(self)
        self._wire_signals()
        self.switch_page(PageId.DASHBOARD)
        if config_error and not demo_mode:
            self.toast.show(config_error, "error")

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self.refresh_all)
        self._poll_timer.start(settings.poll_interval_seconds * 1000)
        QTimer.singleShot(100, self.refresh_all)

    # -- construction ---------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.sidebar = Sidebar()
        self.nav_buttons = self.sidebar.buttons
        outer.addWidget(self.sidebar)

        column = QVBoxLayout()
        column.setSpacing(0)
        if self.demo_mode:
            column.addWidget(
                make_label("DEMO MODE: simulated data. No real Docker or Supabase operations run.", "DemoBanner")
            )
        self.top_bar = TopBar()
        column.addWidget(self.top_bar)

        self.dashboard_page = DashboardPage()
        self.requests_page = RequestsPage()
        self.allocations_page = AllocationsPage(max_cpu_cores=self.settings.max_cpu_cores)
        self.containers_page = ContainersPage(shared_volume=self.settings.shared_volume)
        self.gpu_page = GpuMonitoringPage()
        self.system_page = SystemMonitoringPage(docker_image=self.settings.docker_image)
        self.logs_page = LogsPage()
        self.settings_page = SettingsPage(self.settings, config_error=self.config_error)
        pages: dict[PageId, QWidget] = {
            PageId.DASHBOARD: self.dashboard_page,
            PageId.REQUESTS: self.requests_page,
            PageId.ALLOCATIONS: self.allocations_page,
            PageId.CONTAINERS: self.containers_page,
            PageId.GPU: self.gpu_page,
            PageId.SYSTEM: self.system_page,
            PageId.LOGS: self.logs_page,
            PageId.SETTINGS: self.settings_page,
        }
        self.stack = QStackedWidget()
        for page_id in PageId:
            self.stack.addWidget(pages[page_id])
        column.addWidget(self.stack, 1)
        outer.addLayout(column, 1)

    def _wire_signals(self) -> None:
        self.sidebar.page_selected.connect(self.switch_page)
        self.top_bar.refresh_requested.connect(self.refresh_all)
        self.dashboard_page.page_requested.connect(self.switch_page)
        self.requests_page.allocate_requested.connect(self._on_allocate_from_request)
        self.requests_page.reject_requested.connect(self._on_reject_request)
        self.allocations_page.approve_submitted.connect(self._on_approve_request)
        self.allocations_page.direct_provision_submitted.connect(self._on_direct_provision)
        self.containers_page.container_action.connect(self._on_container_action)
        self.logs_page.export_finished.connect(lambda message, level: self.toast.show(message, level))
        self.settings_page.test_agent_requested.connect(self._on_test_agent)
        self.settings_page.test_supabase_requested.connect(self._on_test_supabase)

        QShortcut(QKeySequence(QKeySequence.StandardKey.Refresh), self, activated=self.refresh_all)
        for page_id in PageId:
            shortcut = QShortcut(QKeySequence(f"Ctrl+{page_id + 1}"), self)
            shortcut.activated.connect(lambda p=page_id: self.switch_page(p))

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.sidebar.set_active(index)

    # -- data -----------------------------------------------------------------

    def refresh_all(self) -> None:
        self.top_bar.show_refreshing()
        worker = make_monitoring_worker(
            demo_mode=self.demo_mode,
            demo_service=self.demo_service,
            agent_client=self.agent_client,
            docker_service=self.docker_service,
            gpu_service=self.gpu_service,
            system_service=self.system_service,
        )
        worker.signals.result.connect(self._on_monitoring_result)
        worker.signals.error.connect(self._on_monitoring_error)
        QThreadPool.globalInstance().start(worker)

        if self.demo_mode:
            demo = self.demo_service
            self._on_records((list(demo.requests), list(demo.jobs), list(demo.logs)))
        elif self.supabase_service.is_connected:
            records_worker = FunctionWorker(self._fetch_records)
            records_worker.signals.result.connect(self._on_records)
            records_worker.signals.error.connect(self._on_records_error)
            QThreadPool.globalInstance().start(records_worker)
        else:
            state = "config not readable" if self.config_error else "not configured"
            self.top_bar.supabase_badge.set_status(f"Supabase: {state}", "error" if self.config_error else "neutral")
            self._show_records_unavailable(
                "The config file is not readable" if self.config_error else "Supabase is not configured"
            )

    def _fetch_records(self) -> Records:
        return (
            self.supabase_service.fetch_requests(),
            self.supabase_service.fetch_provisioning_jobs(),
            self.supabase_service.fetch_activity_logs(),
        )

    def _on_records(self, records: Records) -> None:
        self._requests, self._jobs, self._logs = records
        self.top_bar.set_connected(self.top_bar.supabase_badge, "Supabase", True)
        self.dashboard_page.update_records(self._requests, self._jobs, self._logs)
        self.requests_page.set_requests(self._requests)
        self.allocations_page.set_requests(self._requests)
        self.allocations_page.set_jobs(self._jobs)
        self.logs_page.set_logs(self._logs)
        self.sidebar.set_count(PageId.REQUESTS, count_requests(self._requests)["pending"])
        self._render_containers()

    def _on_records_error(self, err: str) -> None:
        self.top_bar.set_connected(self.top_bar.supabase_badge, "Supabase", False)
        if not self._requests and not self._logs:
            self._show_records_unavailable("Supabase is offline")
        self.toast.show(f"Supabase: {err}", "warning")

    def _show_records_unavailable(self, reason: str) -> None:
        self.dashboard_page.show_records_unavailable(reason)
        self.requests_page.show_unavailable(reason)
        self.logs_page.show_unavailable(reason)

    def _on_monitoring_result(self, snapshot: MonitoringSnapshot) -> None:
        self._snapshot = snapshot
        self.top_bar.set_connected(self.top_bar.agent_badge, "Agent", snapshot.agent.reachable)
        self.top_bar.set_connected(self.top_bar.docker_badge, "Docker", snapshot.system.docker_connected)
        self.top_bar.show_updated()
        self.dashboard_page.update_snapshot(snapshot)
        self.gpu_page.update_snapshot(snapshot)
        self.system_page.update_snapshot(snapshot)
        self._render_containers()

    def _on_monitoring_error(self, err: str) -> None:
        self.top_bar.show_failed()
        self.toast.show(err, "error")

    def _render_containers(self) -> None:
        """Containers combine both sources: Docker state, and end dates from their requests."""
        if self._snapshot is None:
            return
        if self._snapshot.containers is None:
            for page in (self.dashboard_page, self.containers_page, self.allocations_page, self.gpu_page):
                page.show_containers_unavailable()
            return
        containers = with_request_expiry(
            self._snapshot.containers, self._requests, self.settings.expiry_warning_days
        )
        self.dashboard_page.update_containers(containers)
        self.containers_page.set_containers(containers, self._snapshot.system)
        self.allocations_page.set_containers(containers)
        self.gpu_page.set_containers(containers)

    # -- actions --------------------------------------------------------------

    def _on_allocate_from_request(self, req: ContainerRequest) -> None:
        self.allocations_page.select_request(req)
        self.switch_page(PageId.ALLOCATIONS)

    def _on_direct_provision(self, emp_id: str, cpu: int, ram: str, shm: str, gpu_id: str) -> None:
        if self.demo_mode:
            self.demo_service.direct_provision(emp_id, cpu, ram, shm, gpu_id)
            self.toast.show(f"Demo: container {emp_id} created on GPU {gpu_id}.", "success")
            self.refresh_all()
            return

        worker = FunctionWorker(
            self.agent_client.call,
            IpcOperation.CREATE_CONTAINER,
            {"employee_id": emp_id, "cpu_cores": cpu, "ram": ram, "shm": shm, "gpu_id": gpu_id},
        )
        worker.signals.result.connect(
            lambda resp: self._handle_ipc_action_result(IpcOperation.CREATE_CONTAINER, emp_id, resp)
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Could not create container: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_approve_request(
        self, req_id: str, emp_id: str, cpu: int, ram: str, shm: str, gpu_id: str, notes: str
    ) -> None:
        if self.demo_mode:
            self.demo_service.approve_request(req_id, cpu, ram, shm, gpu_id, notes)
            self.toast.show(f"Demo: request {emp_id} approved on GPU {gpu_id}.", "success")
            self.refresh_all()
            return

        worker = make_approve_request_worker(
            self.request_service, req_id, emp_id, cpu, ram, shm, gpu_id, notes
        )
        worker.signals.result.connect(
            lambda _res: (
                self.toast.show(f"Request {emp_id} approved. Container creation is queued.", "success"),
                self.refresh_all(),
            )
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Approval failed: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_reject_request(self, req_id: str, notes: str) -> None:
        if self.demo_mode:
            self.demo_service.reject_request(req_id, notes)
            self.toast.show("Demo: request rejected.", "success")
            self.refresh_all()
            return

        worker = make_reject_request_worker(self.request_service, req_id, notes)
        worker.signals.result.connect(
            lambda _res: (self.toast.show("Request rejected.", "success"), self.refresh_all())
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Rejection failed: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_container_action(self, op: IpcOperation, name: str) -> None:
        if self.demo_mode:
            self._run_demo_action(op, name)
            return

        worker = make_container_action_worker(self.agent_client, op, name)
        worker.signals.result.connect(lambda resp: self._handle_ipc_action_result(op, name, resp))
        worker.signals.error.connect(lambda err: self.toast.show(f"Agent: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _run_demo_action(self, op: IpcOperation, name: str) -> None:
        if op == IpcOperation.GET_CONTAINER_LOGS:
            ContainerLogsDialog(name, "[DEMO] sshd listening on port 22\n", self).exec()
            return
        if op == IpcOperation.INSPECT_CONTAINER:
            container = next((c for c in self.demo_service.containers if c.name == name), None)
            if container is not None:
                self._show_inspect(container)
            return
        self.demo_service.container_action(name, op.value.replace("_CONTAINER", ""))
        self.toast.show(f"Demo: container {name} {_COMPLETED_ACTIONS[op]}.", "success")
        self.refresh_all()

    def _handle_ipc_action_result(self, op: IpcOperation, name: str, resp: IpcResponse) -> None:
        if not resp.ok:
            self.toast.show(resp.error or f"Container {name}: the operation failed.", "error")
            return
        if op == IpcOperation.GET_CONTAINER_LOGS and isinstance(resp.data, dict):
            ContainerLogsDialog(name, str(resp.data.get("logs", "")), self).exec()
            return
        if op == IpcOperation.INSPECT_CONTAINER and isinstance(resp.data, dict):
            self._show_inspect(ContainerInfo.model_validate(resp.data))
            return
        outcome = _COMPLETED_ACTIONS.get(op, humanize(op.value).lower())
        self.toast.show(f"Container {name} {outcome}.", "success")
        self.refresh_all()

    def _show_inspect(self, container: ContainerInfo) -> None:
        resolved = with_request_expiry([container], self._requests, self.settings.expiry_warning_days)
        ContainerInspectDialog(resolved[0], self).exec()

    def _on_test_agent(self) -> None:
        if self.demo_mode:
            self.toast.show("Demo: the agent is simulated as healthy.", "info")
            return
        worker = FunctionWorker(self.agent_client.call, IpcOperation.GET_AGENT_HEALTH)
        worker.signals.result.connect(
            lambda r: self.toast.show(
                "The agent is responding." if r.ok else (r.error or "The agent returned an error."),
                "success" if r.ok else "error",
            )
        )
        worker.signals.error.connect(lambda err: self.toast.show(f"Agent unreachable: {err}", "error"))
        QThreadPool.globalInstance().start(worker)

    def _on_test_supabase(self) -> None:
        if self.demo_mode:
            self.toast.show("Demo: Supabase is simulated as connected.", "info")
            return
        if not self.supabase_service.is_connected:
            self.toast.show(
                self.config_error or "Supabase is not configured, so DockVIT is running local-only.", "warning"
            )
            return
        worker = FunctionWorker(self.supabase_service.ping)
        worker.signals.result.connect(
            lambda ok: self.toast.show(
                "Supabase is connected." if ok else "Supabase is unreachable.", "success" if ok else "error"
            )
        )
        QThreadPool.globalInstance().start(worker)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._poll_timer.stop()
        super().closeEvent(event)
