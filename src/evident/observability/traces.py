from __future__ import annotations

import contextlib
import hmac
import json
import logging
import os
import re
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger("evident.traces")

_ID_PATTERN = re.compile(r"[a-f0-9]{32}")
_ID_FILE_PATTERN = re.compile(r"^([a-f0-9]{32})\.json$")
_TEMP_PATTERN = re.compile(r"^\.([a-f0-9]{32})\..+\.tmp$")
_ROOT_MARKER = ".evident-trace-store"
_ROOT_MARKER_VALUE = "evident-trace-store-v1"

_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(root: Path) -> threading.RLock:
    key = os.path.abspath(str(root))
    with _LOCKS_GUARD:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[key] = lock
        return lock


@dataclass(frozen=True)
class TraceWriteResult:
    """Separate file persistence from retention/cleanup success."""

    persisted: bool
    cleanup_ok: bool
    error: str | None = None


def _valid_record_shape(record: Any) -> bool:
    return (
        isinstance(record, dict)
        and isinstance(record.get("execution_id"), str)
        and isinstance(record.get("owner"), str)
        and bool(record.get("owner"))
        and isinstance(record.get("state"), str)
        and isinstance(record.get("lifecycle"), list)
        and isinstance(record.get("events"), list)
    )


class TraceStore:
    """Local-first, bounded, owner-scoped execution trace store.

    One JSON file per execution under ``root``. Writes use a unique temporary
    file plus atomic replacement. Retention is per owner and only considers
    valid trace records; unrelated files are never deleted. A storage failure is
    reported to the caller and never fails an execution.
    """

    def __init__(
        self,
        root: Path | str = "var/traces",
        *,
        max_files: int = 1_000,
        max_age_seconds: int = 604_800,
        max_file_bytes: int = 1_000_000,
    ) -> None:
        if max_files < 1 or max_age_seconds < 1 or max_file_bytes < 1:
            raise ValueError("trace limits must be positive")
        self.root = Path(root)
        self.max_files = max_files
        self.max_age_seconds = max_age_seconds
        self.max_file_bytes = max_file_bytes
        self._lock = _lock_for(self.root)

    def _path(self, execution_id: str) -> Path | None:
        if not isinstance(execution_id, str) or _ID_PATTERN.fullmatch(execution_id) is None:
            return None
        return self.root / f"{execution_id}.json"

    def _ensure_root(self) -> None:
        if self.root.exists() and not self.root.is_dir():
            raise OSError("trace root is not a directory")
        self.root.mkdir(parents=True, exist_ok=True)
        marker = self.root / _ROOT_MARKER
        if marker.exists():
            try:
                value = marker.read_text(encoding="utf-8").strip()
            except OSError:
                return
            if value != _ROOT_MARKER_VALUE:
                raise OSError("trace root marker mismatch")
            return
        marker.write_text(_ROOT_MARKER_VALUE, encoding="utf-8")

    def write_result(self, record: dict[str, Any]) -> TraceWriteResult:
        execution_id = str(record.get("execution_id", ""))
        path = self._path(execution_id)
        if path is None:
            logger.warning("trace write rejected: invalid execution id")
            return TraceWriteResult(False, False, "storage_error")
        with self._lock:
            temp_path: Path | None = None
            try:
                self._ensure_root()
                payload = json.dumps(record, sort_keys=True, ensure_ascii=False)
                if len(payload.encode("utf-8")) > self.max_file_bytes:
                    logger.warning("trace write rejected: record too large")
                    return TraceWriteResult(False, False, "storage_error")
                descriptor, temp_name = tempfile.mkstemp(
                    dir=self.root, prefix=f".{execution_id}.", suffix=".tmp"
                )
                os.close(descriptor)
                temp_path = Path(temp_name)
                temp_path.write_text(payload, encoding="utf-8")
                temp_path.replace(path)
            except Exception:  # noqa: BLE001 - telemetry must never fail execution
                logger.warning("trace write failed for execution %s", execution_id)
                return TraceWriteResult(False, False, "storage_error")
            finally:
                if temp_path is not None:
                    with contextlib.suppress(OSError):
                        temp_path.unlink(missing_ok=True)
            try:
                cleanup_ok = self._cleanup_locked()
            except Exception:  # noqa: BLE001 - retention must not fail execution
                cleanup_ok = False
            return TraceWriteResult(
                True,
                cleanup_ok,
                None if cleanup_ok else "cleanup_error",
            )

    def write(self, record: dict[str, Any]) -> bool:
        return self.write_result(record).persisted

    def read(self, execution_id: str, owner: str) -> dict[str, Any] | None:
        path = self._path(execution_id)
        if path is None or not owner:
            return None
        with self._lock:
            try:
                if not path.is_file() or path.stat().st_size > self.max_file_bytes:
                    return None
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError):
                logger.warning("trace read failed for execution %s", execution_id)
                return None
        if not _valid_record_shape(record):
            return None
        if record.get("execution_id") != execution_id:
            return None
        record_owner = record["owner"]
        if not hmac.compare_digest(record_owner, owner):
            return None
        return record

    def cleanup(self) -> bool:
        with self._lock:
            try:
                return self._cleanup_locked()
            except Exception:  # noqa: BLE001 - retention is best-effort
                return False

    def _cleanup_locked(self) -> bool:
        now = time.time()
        try:
            candidates = list(self.root.glob("*.json"))
        except OSError:
            return False
        by_owner: dict[str, list[tuple[float, Path]]] = {}
        for path in candidates:
            match = _ID_FILE_PATTERN.fullmatch(path.name)
            if match is None:
                continue
            execution_id = match.group(1)
            record = self._read_valid_record(path, execution_id)
            if record is None:
                continue
            owner = record["owner"]
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            by_owner.setdefault(owner, []).append((mtime, path))

        for entries in by_owner.values():
            for mtime, path in list(entries):
                if now - mtime > self.max_age_seconds:
                    try:
                        path.unlink()
                    except OSError:
                        continue
                    entries.remove((mtime, path))
            entries.sort(key=lambda item: item[0])
            for _mtime, path in entries[: max(0, len(entries) - self.max_files)]:
                try:
                    path.unlink()
                except OSError:
                    continue
        self._cleanup_stale_temps_locked(now)
        return True

    def _cleanup_stale_temps_locked(self, now: float) -> None:
        try:
            candidates = list(self.root.glob(".*.tmp"))
        except OSError:
            return
        for path in candidates:
            match = _TEMP_PATTERN.fullmatch(path.name)
            if match is None:
                continue
            try:
                if now - path.stat().st_mtime > self.max_age_seconds:
                    path.unlink()
            except OSError:
                continue

    def _read_valid_record(self, path: Path, execution_id: str) -> dict[str, Any] | None:
        try:
            if path.stat().st_size > self.max_file_bytes:
                return None
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return None
        if not _valid_record_shape(record):
            return None
        if record.get("execution_id") != execution_id:
            return None
        return record
