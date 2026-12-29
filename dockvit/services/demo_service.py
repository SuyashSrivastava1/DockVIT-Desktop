"""In-memory Demo Mode provider for development without H100 hardware or Supabase."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from dockvit.models.container import ContainerInfo, ExpiryState
from dockvit.models.monitoring import AgentHealth, GpuDeviceStats, GpuMonitoringSnapshot, SystemStats
from dockvit.models.provisioning_job import ActivityLogEntry, JobStatus, JobType, OutcomeState, ProvisioningJob
from dockvit.models.request import ContainerRequest, RequestStatus, ResourceAllocation


class DemoService:
    """Provides realistic, self-contained mock data for DEMO MODE.

    Never executes Docker commands, Bash scripts, or Supabase network calls.
    """

    def __init__(self) -> None:
        now = datetime.now(timezone.utc)
        today = date.today()
        self.requests: list[ContainerRequest] = [
            ContainerRequest(
                id="req-53661",
                employee_id="53661",
                full_name="Dr. Aarav Sharma",
                mobile_number="+91-9876543210",
                institutional_email="aarav.sharma@vit.ac.in",
                purpose_of_usage="Fine-tuning Llama-3 8B on domain-specific biomedical corpus.",
                expected_outcome="Published benchmark weights and evaluation paper.",
                storage_required="200GB",
                ram_required="128GB",
                gpu_performance_required="High (H100)",
                python_packages="torch, transformers, accelerate, bitsandbytes",
                start_date=today,
                end_date=today + timedelta(days=30),
                status=RequestStatus.PENDING,
                created_at=now - timedelta(hours=2),
            ),
            ContainerRequest(
                id="req-54102",
                employee_id="54102",
                full_name="Prof. Meera Nair",
                mobile_number="+91-9876501122",
                institutional_email="meera.nair@vit.ac.in",
                purpose_of_usage="Molecular dynamics & protein folding inference.",
                expected_outcome="3D structure dataset for lab coursework.",
                storage_required="100GB",
                ram_required="64GB",
                gpu_performance_required="Medium-High (H100)",
                python_packages="jax, biopython, numpy, scipy",
                start_date=today - timedelta(days=10),
                end_date=today + timedelta(days=4),
                status=RequestStatus.APPROVED,
                admin_notes="Approved on GPU 0",
                created_at=now - timedelta(days=10),
            ),
            ContainerRequest(
                id="req-52019",
                employee_id="52019",
                full_name="Rohan Kulkarni",
                mobile_number="+91-9123456789",
                institutional_email="rohan.kulkarni@vit.ac.in",
                purpose_of_usage="Reinforcement learning simulation.",
                expected_outcome="Course project report.",
                storage_required="50GB",
                ram_required="32GB",
                gpu_performance_required="Standard",
                python_packages="gymnasium, stable-baselines3",
                start_date=today - timedelta(days=20),
                end_date=today - timedelta(days=1),
                status=RequestStatus.REJECTED,
                admin_notes="Insufficient justification for dedicated H100.",
                created_at=now - timedelta(days=20),
            ),
        ]

        self.allocations: list[ResourceAllocation] = [
            ResourceAllocation(
                id="alloc-54102",
                request_id="req-54102",
                employee_id="54102",
                cpu_cores=16,
                ram_limit="64g",
                shm_size="4g",
                gpu_id="0",
                allocated_at=now - timedelta(days=10),
            )
        ]

        self.containers: list[ContainerInfo] = [
            ContainerInfo(
                docker_id="a1b2c3d4e5f6",
                name="54102",
                image="custom-ubuntu-ssh",
                status="running",
                cpu_cores=16.0,
                memory_limit="64g",
                shm_size="4g",
                cpu_usage_percent=42.5,
                memory_usage_mb=28400.0,
                memory_limit_mb=65536.0,
                gpu_assignment="0",
                ssh_port=54102,
                volumes=["user1_volume:/data"],
                labels={"created_month_year": "Dec-2026", "dockvit.gpu": "0"},
                created_at=now - timedelta(days=10),
                end_date=today + timedelta(days=4),
                expiry_state=ExpiryState.EXPIRING_SOON,
                days_until_expiry=4,
            ),
            ContainerInfo(
                docker_id="f6e5d4c3b2a1",
                name="51088",
                image="custom-ubuntu-ssh",
                status="exited",
                cpu_cores=8.0,
                memory_limit="32g",
                shm_size="2g",
                cpu_usage_percent=0.0,
                memory_usage_mb=0.0,
                memory_limit_mb=32768.0,
                gpu_assignment="1",
                ssh_port=51088,
                volumes=["user1_volume:/data"],
                labels={"created_month_year": "Nov-2026", "dockvit.gpu": "1"},
                created_at=now - timedelta(days=25),
                end_date=today + timedelta(days=18),
                expiry_state=ExpiryState.OK,
                days_until_expiry=18,
            ),
        ]

        self.jobs: list[ProvisioningJob] = [
            ProvisioningJob(
                id="job-54102",
                request_id="req-54102",
                allocation_id="alloc-54102",
                container_name="54102",
                job_type=JobType.CREATE,
                status=JobStatus.SUCCEEDED,
                idempotency_key="approve:req-54102",
                outcome_state=OutcomeState.CONFIRMED,
                attempt_count=1,
                created_at=now - timedelta(days=10),
                completed_at=now - timedelta(days=10, minutes=-1),
            )
        ]

        self.logs: list[ActivityLogEntry] = [
            ActivityLogEntry(
                id="log-1",
                actor_email="professor@vit.ac.in",
                actor_role="admin",
                action="request_approved",
                entity_type="container_request",
                entity_id="req-54102",
                severity="info",
                details={"employee_id": "54102", "gpu_id": "0"},
                created_at=now - timedelta(days=10),
            ),
            ActivityLogEntry(
                id="log-2",
                actor_email="dockvit-agent",
                actor_role="agent",
                action="job_succeeded",
                entity_type="provisioning_job",
                entity_id="job-54102",
                severity="info",
                details={"container_name": "54102", "ssh_port": 54102},
                created_at=now - timedelta(days=10, minutes=-1),
            ),
        ]

    def approve_request(
        self,
        request_id: str,
        cpu_cores: int,
        ram: str,
        shm: str,
        gpu_id: str,
        admin_notes: str = "",
    ) -> dict[str, str]:
        now = datetime.now(timezone.utc)
        for req in self.requests:
            if req.id == request_id:
                req.status = RequestStatus.APPROVED
                req.admin_notes = admin_notes
                req.reviewed_at = now
                alloc_id = f"alloc-{uuid.uuid4().hex[:8]}"
                self.allocations.insert(
                    0,
                    ResourceAllocation(
                        id=alloc_id,
                        request_id=request_id,
                        employee_id=req.employee_id,
                        cpu_cores=cpu_cores,
                        ram_limit=ram,
                        shm_size=shm,
                        gpu_id=gpu_id,  # type: ignore[arg-type]
                        allocated_at=now,
                    ),
                )
                job_id = f"job-{uuid.uuid4().hex[:8]}"
                self.jobs.insert(
                    0,
                    ProvisioningJob(
                        id=job_id,
                        request_id=request_id,
                        allocation_id=alloc_id,
                        container_name=req.employee_id,
                        job_type=JobType.CREATE,
                        status=JobStatus.SUCCEEDED,
                        idempotency_key=f"approve:{request_id}",
                        outcome_state=OutcomeState.CONFIRMED,
                        attempt_count=1,
                        created_at=now,
                        completed_at=now,
                    ),
                )
                self.containers.insert(
                    0,
                    ContainerInfo(
                        docker_id=uuid.uuid4().hex[:12],
                        name=req.employee_id,
                        image="custom-ubuntu-ssh",
                        status="running",
                        cpu_cores=float(cpu_cores),
                        memory_limit=ram,
                        shm_size=shm,
                        cpu_usage_percent=12.0,
                        memory_usage_mb=2048.0,
                        gpu_assignment=gpu_id,
                        ssh_port=int(req.employee_id),
                        volumes=["user1_volume:/data"],
                        created_at=now,
                        end_date=req.end_date,
                        expiry_state=ExpiryState.OK,
                        days_until_expiry=(req.end_date - date.today()).days,
                    ),
                )
                self.logs.insert(
                    0,
                    ActivityLogEntry(
                        id=f"log-{uuid.uuid4().hex[:8]}",
                        actor_email="demo-admin@vit.ac.in",
                        actor_role="admin",
                        action="request_approved",
                        entity_type="container_request",
                        entity_id=request_id,
                        severity="info",
                        details={"employee_id": req.employee_id, "gpu_id": gpu_id},
                        created_at=now,
                    ),
                )
                return {"request_id": request_id, "allocation_id": alloc_id, "job_id": job_id}
        raise ValueError(f"Request {request_id} not found")

    def direct_provision(
        self, employee_id: str, cpu_cores: int, ram: str, shm: str, gpu_id: str
    ) -> ContainerInfo:
        now = datetime.now(timezone.utc)
        container = ContainerInfo(
            docker_id=uuid.uuid4().hex[:12],
            name=employee_id,
            image="custom-ubuntu-ssh",
            status="running",
            cpu_cores=float(cpu_cores),
            memory_limit=ram,
            shm_size=shm,
            cpu_usage_percent=8.0,
            memory_usage_mb=1024.0,
            gpu_assignment=gpu_id,
            ssh_port=int(employee_id),
            volumes=["user1_volume:/data"],
            created_at=now,
            expiry_state=ExpiryState.UNKNOWN,
        )
        self.containers.insert(0, container)
        self.logs.insert(
            0,
            ActivityLogEntry(
                id=f"log-{uuid.uuid4().hex[:8]}",
                actor_email="local-controller",
                actor_role="admin",
                action="container_created_direct",
                entity_type="container",
                entity_id=employee_id,
                severity="info",
                details={"cpu_cores": cpu_cores, "ram": ram, "shm": shm, "gpu_id": gpu_id},
                created_at=now,
            ),
        )
        return container

    def reject_request(self, request_id: str, admin_notes: str = "") -> None:
        now = datetime.now(timezone.utc)
        for req in self.requests:
            if req.id == request_id:
                req.status = RequestStatus.REJECTED
                req.admin_notes = admin_notes
                req.reviewed_at = now
                self.logs.insert(
                    0,
                    ActivityLogEntry(
                        id=f"log-{uuid.uuid4().hex[:8]}",
                        actor_email="demo-admin@vit.ac.in",
                        actor_role="admin",
                        action="request_rejected",
                        entity_type="container_request",
                        entity_id=request_id,
                        severity="warning",
                        details={"employee_id": req.employee_id, "admin_notes": admin_notes},
                        created_at=now,
                    ),
                )
                return

    def container_action(self, name: str, action: str) -> None:
        now = datetime.now(timezone.utc)
        if action == "DELETE":
            self.containers = [c for c in self.containers if c.name != name]
        else:
            for c in self.containers:
                if c.name == name:
                    if action in {"START", "RESTART"}:
                        c.status = "running"
                    elif action == "STOP":
                        c.status = "exited"
                        c.cpu_usage_percent = 0.0
        self.logs.insert(
            0,
            ActivityLogEntry(
                id=f"log-{uuid.uuid4().hex[:8]}",
                actor_email="demo-admin@vit.ac.in",
                actor_role="admin",
                action=f"container_{action.lower()}",
                entity_type="container",
                entity_id=name,
                severity="info",
                created_at=now,
            ),
        )

    def get_gpu_snapshot(self) -> GpuMonitoringSnapshot:
        gpu0_containers = [c.name for c in self.containers if c.gpu_assignment == "0"]
        gpu1_containers = [c.name for c in self.containers if c.gpu_assignment == "1"]
        return GpuMonitoringSnapshot(
            available=True,
            gpus=[
                GpuDeviceStats(
                    index="0",
                    name="NVIDIA H100 80GB HBM3 (DEMO)",
                    utilization_percent=64.0,
                    memory_used_mb=41200.0,
                    memory_total_mb=81559.0,
                    temperature_c=58.0,
                    power_draw_w=385.0,
                    power_limit_w=700.0,
                    assigned_containers=gpu0_containers,
                ),
                GpuDeviceStats(
                    index="1",
                    name="NVIDIA H100 80GB HBM3 (DEMO)",
                    utilization_percent=12.0,
                    memory_used_mb=4200.0,
                    memory_total_mb=81559.0,
                    temperature_c=41.0,
                    power_draw_w=120.0,
                    power_limit_w=700.0,
                    assigned_containers=gpu1_containers,
                ),
            ],
            collected_at=datetime.now(timezone.utc),
        )

    def get_system_stats(self) -> SystemStats:
        return SystemStats(
            cpu_count_logical=128,
            cpu_count_physical=64,
            cpu_percent=28.4,
            ram_total_gb=512.0,
            ram_used_gb=184.2,
            ram_available_gb=327.8,
            ram_percent=36.0,
            disk_total_gb=3840.0,
            disk_used_gb=1120.0,
            disk_free_gb=2720.0,
            disk_percent=29.2,
            net_bytes_sent=12_400_000_000,
            net_bytes_recv=48_900_000_000,
            docker_connected=True,
            docker_version="27.3.1 (DEMO)",
            docker_image_present=True,
            collected_at=datetime.now(timezone.utc),
        )

    def get_agent_health(self) -> AgentHealth:
        return AgentHealth(
            reachable=True,
            device_identifier="demo-ubuntu-h100",
            hostname="vit-dgx-h100-01 (DEMO)",
            agent_version="1.0.0",
            docker_connected=True,
            supabase_connected=True,
            pending_sync_count=0,
            last_heartbeat=datetime.now(timezone.utc),
            uptime_seconds=86400.0,
        )
