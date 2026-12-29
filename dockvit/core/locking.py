"""Permanent file-based locking for container provisioning."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import IO, Any

if os.name == "posix":
    import fcntl
else:
    import msvcrt


class LockAcquisitionError(RuntimeError):
    """Raised when the permanent provisioning lock cannot be acquired in time."""


class PermanentFileLock:
    """Cross-thread and cross-process lock backed by a permanent lock file.

    The lock file itself is never deleted or renamed, avoiding race conditions
    when the batch provisioning script atomically replaces its input file via `mv`.
    """

    _thread_locks_guard = threading.Lock()
    _thread_locks: dict[Path, threading.Lock] = {}

    def __init__(self, lock_path: str | Path, timeout_seconds: float = 30.0) -> None:
        self.lock_path = Path(lock_path).resolve()
        self.timeout_seconds = timeout_seconds
        self._fp: IO[Any] | None = None
        self._thread_lock = self._get_thread_lock(self.lock_path)
        self._acquired = False

    @classmethod
    def _get_thread_lock(cls, path: Path) -> threading.Lock:
        with cls._thread_locks_guard:
            if path not in cls._thread_locks:
                cls._thread_locks[path] = threading.Lock()
            return cls._thread_locks[path]

    def acquire(self) -> None:
        """Acquire both the in-process thread lock and the OS file lock."""
        deadline = time.monotonic() + self.timeout_seconds
        if not self._thread_lock.acquire(timeout=max(0.0, self.timeout_seconds)):
            raise LockAcquisitionError(
                f"Timed out waiting for in-process provisioning lock: {self.lock_path}"
            )

        try:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            self._fp = open(self.lock_path, "a+b")
            if os.name != "posix" and self.lock_path.stat().st_size == 0:
                self._fp.write(b"\0")
                self._fp.flush()

            while True:
                try:
                    if os.name == "posix":
                        fcntl.flock(self._fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    else:
                        self._fp.seek(0)
                        msvcrt.locking(self._fp.fileno(), msvcrt.LK_NBLCK, 1)
                    self._acquired = True
                    return
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise LockAcquisitionError(
                            f"Timed out acquiring provisioning lock '{self.lock_path}': {exc}"
                        ) from exc
                    time.sleep(0.05)
        except Exception:
            if self._fp is not None:
                self._fp.close()
                self._fp = None
            self._thread_lock.release()
            raise

    def release(self) -> None:
        """Release the OS file lock and in-process thread lock."""
        if not self._acquired:
            return
        try:
            if self._fp is not None:
                try:
                    if os.name == "posix":
                        fcntl.flock(self._fp.fileno(), fcntl.LOCK_UN)
                    else:
                        self._fp.seek(0)
                        msvcrt.locking(self._fp.fileno(), msvcrt.LK_UNLCK, 1)
                finally:
                    self._fp.close()
                    self._fp = None
        finally:
            self._acquired = False
            self._thread_lock.release()

    def __enter__(self) -> PermanentFileLock:
        self.acquire()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.release()
