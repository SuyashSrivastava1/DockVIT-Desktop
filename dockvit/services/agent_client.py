"""Protected Unix domain socket IPC client for communicating with DockVIT Agent."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

from dockvit.models.ipc import IpcOperation, IpcRequest, IpcResponse
from dockvit.core.config import ACCESS_HINT, DockVITSettings


# Stopping can take Docker's 10 s grace period, and statistics take about a second per container.
_TIMEOUT_SECONDS = {
    IpcOperation.LIST_CONTAINERS: 30.0,
    IpcOperation.STOP_CONTAINER: 45.0,
    IpcOperation.RESTART_CONTAINER: 45.0,
    IpcOperation.DELETE_CONTAINER: 45.0,
}


class AgentUnavailableError(RuntimeError):
    """Raised when the DockVIT background agent socket is unreachable."""


class AgentClient:
    """Sends strict allowlisted JSON commands to DockVIT Agent over AF_UNIX."""

    def __init__(self, settings: DockVITSettings, timeout_seconds: float = 10.0) -> None:
        self.settings = settings
        self.timeout_seconds = timeout_seconds

    def _read_token(self) -> str:
        token_path = Path(self.settings.ipc_token_path)
        try:
            return token_path.read_text(encoding="utf-8").strip()
        except FileNotFoundError as exc:
            raise AgentUnavailableError(
                f"The DockVIT agent is not running: no token file at '{token_path}'."
            ) from exc
        except PermissionError as exc:
            raise AgentUnavailableError(f"This account may not use the DockVIT agent. {ACCESS_HINT}") from exc
        except OSError as exc:
            raise AgentUnavailableError(f"Cannot read '{token_path}': {exc}") from exc

    def _timeout_for(self, operation: IpcOperation) -> float:
        if operation == IpcOperation.CREATE_CONTAINER:
            # The agent may wait 30 s for the provisioning lock before the script starts.
            return self.settings.script_timeout_seconds + 60.0
        return max(self.timeout_seconds, _TIMEOUT_SECONDS.get(operation, 0.0))

    def call(self, operation: IpcOperation, params: dict[str, Any] | None = None) -> IpcResponse:
        """Send an allowlisted IPC request and parse the structured response."""
        sock_path = self.settings.agent_socket_path
        token = self._read_token()
        req = IpcRequest(operation=operation, token=token, params=params or {})

        if not hasattr(socket, "AF_UNIX"):
            raise AgentUnavailableError("AF_UNIX sockets are not supported on this platform.")

        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(self._timeout_for(operation))
                sock.connect(sock_path)
                payload = req.model_dump_json().encode("utf-8") + b"\n"
                sock.sendall(payload)

                chunks: list[bytes] = []
                while True:
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    if b"\n" in chunk:
                        break
        except OSError as exc:
            raise AgentUnavailableError(
                f"Cannot connect to DockVIT Agent at '{sock_path}': {exc}"
            ) from exc

        raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
        if not raw:
            raise AgentUnavailableError("DockVIT Agent closed connection without a response.")
        try:
            return IpcResponse.model_validate(json.loads(raw.splitlines()[0]))
        except Exception as exc:
            raise AgentUnavailableError(f"Invalid response from DockVIT Agent: {exc}") from exc
