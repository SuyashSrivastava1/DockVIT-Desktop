"""Application configuration management using Pydantic Settings."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from dockvit.core.credentials import decode_jwt_payload

# Members of this group may read the installed configuration and use the agent.
ACCESS_GROUP = "dockvit"
ACCESS_HINT = f"Add your account to the '{ACCESS_GROUP}' group, then log out and back in."


def _default_runtime_dir() -> Path:
    if os.name == "posix":
        return Path("/run/dockvit")
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "dockvit" / "run"


def _default_data_dir() -> Path:
    if os.name == "posix":
        return Path("/opt/dockvit/data")
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "dockvit" / "data"


def _default_log_dir() -> Path:
    if os.name == "posix":
        return Path("/var/log/dockvit")
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "dockvit" / "logs"


def _project_root() -> Path:
    """Return the checkout / install root that holds `scripts/` next to the `dockvit` package."""
    return Path(__file__).resolve().parents[2]


class DockVITSettings(BaseSettings):
    """Central configuration for local-only DockVIT Desktop and DockVIT Agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Optional Supabase sync (public anon key + local machine controller secret; service_role is forbidden)
    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_anon_key: str = Field(default="", alias="SUPABASE_ANON_KEY")
    controller_secret: str = Field(default="", alias="DOCKVIT_CONTROLLER_SECRET")

    # Agent & IPC
    agent_socket_path: str = Field(
        default_factory=lambda: str(_default_runtime_dir() / "agent.sock"),
        alias="DOCKVIT_AGENT_SOCKET",
    )
    ipc_token_path: str = Field(
        default_factory=lambda: str(_default_runtime_dir() / "ipc.token"),
        alias="DOCKVIT_IPC_TOKEN_PATH",
    )
    data_dir: Path = Field(default_factory=_default_data_dir, alias="DOCKVIT_DATA_DIR")
    log_dir: Path = Field(default_factory=_default_log_dir, alias="DOCKVIT_LOG_DIR")

    # Provisioning
    lock_file_path: Path = Field(
        default_factory=lambda: _default_data_dir() / "provisioning.lock",
        alias="DOCKVIT_LOCK_FILE",
    )
    batch_input_file: Path = Field(
        default_factory=lambda: _default_data_dir() / "containers_tobe_created.txt",
        alias="DOCKVIT_BATCH_INPUT_FILE",
    )
    batch_script_path: Path = Field(
        default_factory=lambda: _project_root() / "scripts" / "container_creation_batch.sh",
        alias="DOCKVIT_BATCH_SCRIPT",
    )
    creation_script_path: Path = Field(
        default_factory=lambda: _project_root() / "scripts" / "container_creation.sh",
        alias="DOCKVIT_CREATION_SCRIPT",
    )
    docker_image: str = Field(default="custom-ubuntu-ssh", alias="DOCKVIT_DOCKER_IMAGE")
    shared_volume: str = Field(default="user1_volume:/data", alias="DOCKVIT_SHARED_VOLUME")

    # Limits & intervals
    max_cpu_cores: int = Field(default=128, ge=1, le=512, alias="DOCKVIT_MAX_CPU_CORES")
    expiry_warning_days: int = Field(default=7, ge=1, le=90, alias="DOCKVIT_EXPIRY_WARNING_DAYS")
    poll_interval_seconds: int = Field(default=15, ge=5, le=300, alias="DOCKVIT_POLL_INTERVAL_SECONDS")
    heartbeat_interval_seconds: int = Field(
        default=30, ge=5, le=300, alias="DOCKVIT_HEARTBEAT_INTERVAL_SECONDS"
    )
    job_lease_seconds: int = Field(default=120, ge=30, le=900, alias="DOCKVIT_JOB_LEASE_SECONDS")
    script_timeout_seconds: int = Field(default=180, ge=15, le=1800, alias="DOCKVIT_SCRIPT_TIMEOUT_SECONDS")

    @field_validator("supabase_anon_key")
    @classmethod
    def _reject_service_role_key(cls, v: str) -> str:
        if not v:
            return v
        payload = decode_jwt_payload(v)
        if payload and payload.get("role") == "service_role":
            raise ValueError(
                "SECURITY VIOLATION: Supabase service_role key must NEVER be configured in DockVIT Desktop/Agent."
            )
        return v

    @property
    def desktop_log_dir(self) -> Path:
        """Per-user on Linux, because `log_dir` belongs to the agent there."""
        if os.name != "posix":
            return self.log_dir
        state_home = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
        return Path(state_home) / "dockvit"

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_anon_key.strip())

    def ensure_directories(self) -> None:
        """Create the agent's runtime, data, and log directories if needed."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        Path(self.agent_socket_path).parent.mkdir(parents=True, exist_ok=True)
        self.lock_file_path.parent.mkdir(parents=True, exist_ok=True)


def env_file_path() -> Path:
    """Return the configuration file: `DOCKVIT_ENV_FILE` when installed, else `.env`."""
    return Path(os.environ.get("DOCKVIT_ENV_FILE") or ".env")


def env_file_error() -> str | None:
    """Explain why the configuration file exists but cannot be read, or return None."""
    path = env_file_path()
    if os.path.isdir(path):
        return None
    try:
        with path.open("rb"):
            return None
    except FileNotFoundError:
        return None
    except PermissionError:
        return f"Cannot read {path}. {ACCESS_HINT}"
    except OSError as exc:
        return f"Cannot read {path}: {exc.strerror}."


def load_settings() -> DockVITSettings:
    """Load settings; an unreadable file is skipped so the app can start and report it."""
    return DockVITSettings(_env_file=None if env_file_error() else env_file_path())
