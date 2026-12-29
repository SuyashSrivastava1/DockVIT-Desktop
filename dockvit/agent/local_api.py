"""Protected Unix domain socket IPC server for DockVIT Agent."""

from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import socket
import struct
import threading
from pathlib import Path

from dockvit.agent.docker_controller import DockerController
from dockvit.models.ipc import IpcRequest, IpcResponse
from dockvit.core.config import ACCESS_GROUP, DockVITSettings

logger = logging.getLogger(__name__)

_MAX_MESSAGE_BYTES = 65536


def ensure_ipc_token(token_path: Path) -> str:
    """Load or generate a cryptographically random IPC token with 0640 permissions."""
    token_path.parent.mkdir(parents=True, exist_ok=True)
    if token_path.exists():
        existing = token_path.read_text(encoding="utf-8").strip()
        if len(existing) >= 32:
            return existing
    token = secrets.token_hex(32)
    token_path.write_text(token, encoding="utf-8")
    if os.name == "posix":
        os.chmod(token_path, 0o640)
    return token


def _in_access_group(uid: int) -> bool:
    """Check current membership in the access group, so removing a user takes effect at once."""
    import grp  # POSIX only
    import pwd

    try:
        group = grp.getgrnam(ACCESS_GROUP)
        user = pwd.getpwuid(uid)
    except KeyError:
        return False
    return group.gr_gid in os.getgrouplist(user.pw_name, user.pw_gid)


class LocalIpcServer:
    """Threaded AF_UNIX server enforcing token auth, peer account checks, and strict allowlist."""

    def __init__(self, settings: DockVITSettings, controller: DockerController) -> None:
        self.settings = settings
        self.controller = controller
        self._token = ensure_ipc_token(Path(settings.ipc_token_path))
        self._sock: socket.socket | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._allowed_uids: set[int] = {os.getuid()} if hasattr(os, "getuid") else set()

    def start(self) -> None:
        if not hasattr(socket, "AF_UNIX"):
            logger.warning("AF_UNIX not supported on this platform; LocalIpcServer disabled.")
            return
        sock_path = Path(self.settings.agent_socket_path)
        sock_path.parent.mkdir(parents=True, exist_ok=True)
        if sock_path.exists():
            sock_path.unlink()

        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(sock_path))
        if os.name == "posix":
            os.chmod(sock_path, 0o660)
        self._sock.listen(16)
        self._sock.settimeout(0.5)

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._serve_loop, name="dockvit-ipc", daemon=True)
        self._thread.start()
        logger.info("Local IPC server listening on %s", sock_path)

    def stop(self) -> None:
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        sock_path = Path(self.settings.agent_socket_path)
        if sock_path.exists():
            try:
                sock_path.unlink()
            except OSError:
                pass

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop_event.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(
                target=self._handle_client, args=(conn,), name="dockvit-ipc-conn", daemon=True
            ).start()

    def _handle_client(self, conn: socket.socket) -> None:
        with conn:
            if not self._check_peer_cred(conn):
                self._send_response(
                    conn,
                    IpcResponse(
                        ok=False,
                        error=f"This account is not in the '{ACCESS_GROUP}' group.",
                        error_code="UNAUTHORIZED",
                    ),
                )
                return

            try:
                data = conn.recv(_MAX_MESSAGE_BYTES + 1)
            except OSError:
                return
            if not data or len(data) > _MAX_MESSAGE_BYTES:
                self._send_response(
                    conn, IpcResponse(ok=False, error="Invalid or oversized IPC payload.", error_code="BAD_REQUEST")
                )
                return

            try:
                raw_obj = json.loads(data.decode("utf-8").strip())
                req = IpcRequest.model_validate(raw_obj)
            except Exception as exc:
                self._send_response(
                    conn, IpcResponse(ok=False, error=f"Invalid IPC request: {exc}", error_code="VALIDATION_ERROR")
                )
                return

            if not hmac.compare_digest(req.token, self._token):
                self._send_response(
                    conn, IpcResponse(ok=False, error="Invalid IPC authentication token.", error_code="UNAUTHORIZED")
                )
                return

            resp = self.controller.dispatch(req.operation, req.params)
            self._send_response(conn, resp)

    def _check_peer_cred(self, conn: socket.socket) -> bool:
        if not hasattr(socket, "SO_PEERCRED") or not self._allowed_uids:
            return True
        try:
            creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            _, uid, _ = struct.unpack("3i", creds)
            allowed = uid == 0 or uid in self._allowed_uids or _in_access_group(uid)
        except OSError:
            return False
        if not allowed:
            logger.warning("Rejected IPC connection from UID %s", uid)
        return allowed

    @staticmethod
    def _send_response(conn: socket.socket, resp: IpcResponse) -> None:
        try:
            conn.sendall(resp.model_dump_json().encode("utf-8") + b"\n")
        except OSError:
            pass
