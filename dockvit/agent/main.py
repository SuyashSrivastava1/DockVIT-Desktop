"""Entrypoint for the independent DockVIT background agent (`python -m dockvit.agent`)."""

from __future__ import annotations

import logging
import signal
import socket
import threading

from dockvit.agent.docker_controller import DockerController
from dockvit.agent.expiry_manager import ExpiryManager
from dockvit.agent.heartbeat import HeartbeatReporter
from dockvit.agent.job_processor import JobProcessor
from dockvit.agent.local_api import LocalIpcServer
from dockvit.agent.sync_service import SyncService
from dockvit.services.docker_service import DockerService
from dockvit.services.gpu_service import GpuService
from dockvit.core.log_config import configure_logging
from dockvit.services.provisioning_service import ProvisioningService
from dockvit.services.supabase_service import RealtimeSubscriptionManager, SupabaseService
from dockvit.services.system_service import SystemService
from dockvit.core.config import load_settings

logger = logging.getLogger(__name__)


def main() -> int:
    settings = load_settings()
    settings.ensure_directories()
    configure_logging(settings.log_dir, component="dockvit-agent")

    device_id = f"agent-{socket.gethostname()}"
    docker_service = DockerService()
    gpu_service = GpuService()
    system_service = SystemService(docker_service=docker_service, docker_image=settings.docker_image)
    provisioning_service = ProvisioningService(settings=settings, docker_service=docker_service)

    supabase_service = SupabaseService(settings=settings)
    if settings.is_supabase_configured:
        try:
            supabase_service.connect()
            logger.info("Agent connected to Supabase (local controller mode).")
        except Exception as exc:
            logger.warning("Agent could not initialize Supabase client: %s", exc)
    else:
        logger.info("Supabase not configured; running DockVIT Agent in local Docker-only mode.")

    heartbeat = HeartbeatReporter(
        device_identifier=device_id,
        docker_service=docker_service,
        system_service=system_service,
        gpu_service=gpu_service,
        supabase_service=supabase_service,
    )
    job_processor_holder: list[JobProcessor] = []
    controller = DockerController(
        docker_service=docker_service,
        provisioning_service=provisioning_service,
        gpu_service=gpu_service,
        system_service=system_service,
        health_provider=lambda: heartbeat.current_health(
            pending_sync_count=job_processor_holder[0].pending_sync_count() if job_processor_holder else 0
        ),
    )
    job_processor = JobProcessor(
        settings=settings,
        device_identifier=device_id,
        supabase_service=supabase_service,
        docker_service=docker_service,
        provisioning_service=provisioning_service,
        controller=controller,
    )
    job_processor_holder.append(job_processor)

    sync_service = SyncService(docker_service=docker_service, supabase_service=supabase_service)
    expiry_manager = ExpiryManager(warning_days=settings.expiry_warning_days)
    ipc_server = LocalIpcServer(settings=settings, controller=controller)

    wake_event = threading.Event()
    stop_event = threading.Event()

    def _on_realtime(table: str, _payload: dict) -> None:
        if table in {"provisioning_jobs", "container_requests"}:
            wake_event.set()

    realtime = RealtimeSubscriptionManager(settings=settings, on_change=_on_realtime)

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Received signal %s; shutting down DockVIT Agent...", signum)
        stop_event.set()
        wake_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    ipc_server.start()
    if supabase_service.is_connected:
        realtime.start()
    logger.info("DockVIT Agent started (device=%s)", device_id)

    try:
        while not stop_event.is_set():
            try:
                if supabase_service.is_connected:
                    while not stop_event.is_set() and job_processor.process_next_job():
                        pass
                    sync_service.reconcile_containers()
                    if docker_service.is_available():
                        containers = docker_service.list_containers(all_containers=True)
                        expiry_manager.process_expired_containers(containers, supabase_service)
                    heartbeat.send_once(pending_sync_count=job_processor.pending_sync_count())
            except Exception as exc:
                logger.warning("Agent cycle error: %s", exc)

            wake_event.wait(timeout=settings.poll_interval_seconds)
            wake_event.clear()
    finally:
        realtime.stop()
        ipc_server.stop()
        logger.info("DockVIT Agent stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
