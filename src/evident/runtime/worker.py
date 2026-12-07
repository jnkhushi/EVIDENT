"""Tool worker process: ``python -I -m evident.runtime.worker [options]``.

The worker serves a **fixed allowlist** of operations defined in code. Requests and
responses are length-prefixed JSON frames on stdin/stdout (4-byte big-endian length).
Nothing in a request can choose code, modules or files to load.

Startup order: apply OS limits to itself (POSIX) -> import heavy modules -> warm up (first
DuckDB connection, SQL-policy parser) -> send a ``ready`` frame reporting the limits that
were applied -> serve requests until stdin closes. The parent supervises the process and
kills it on timeout or cancellation.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import decimal
import json
import os
import struct
import sys
import uuid
from collections.abc import Callable
from typing import IO, Any

# Standard library only; already loaded by the ``evident`` package itself.
from evident.utils.common import utc_isoformat

_HEADER = struct.Struct(">I")

Operation = Callable[[dict[str, Any], argparse.Namespace], Any]


class FrameError(Exception):
    """Malformed or oversized frame."""


def read_frame(stream: IO[bytes], max_bytes: int) -> bytes | None:
    header = _read_exact(stream, _HEADER.size)
    if header is None:
        return None
    (length,) = _HEADER.unpack(header)
    if length > max_bytes:
        raise FrameError(f"frame of {length} bytes exceeds {max_bytes}")
    body = _read_exact(stream, length)
    if body is None:
        raise FrameError("truncated frame")
    return body


def _read_exact(stream: IO[bytes], size: int) -> bytes | None:
    chunks = bytearray()
    while len(chunks) < size:
        chunk = stream.read(size - len(chunks))
        if not chunk:
            if not chunks:
                return None
            raise FrameError("truncated frame")
        chunks.extend(chunk)
    return bytes(chunks)


def _json_default(value: Any) -> Any:
    if isinstance(value, _dt.datetime):
        # Same text as thread mode (ScenarioSQLTool rows), whatever the host's time zone.
        return utc_isoformat(value)
    if isinstance(value, _dt.date | _dt.time):
        return value.isoformat()
    if isinstance(value, decimal.Decimal | uuid.UUID):
        return str(value)
    if isinstance(value, bytes | bytearray):
        return value.hex()
    if isinstance(value, _dt.timedelta):
        return value.total_seconds()
    return str(value)


def encode(message: dict[str, Any]) -> bytes:
    body = json.dumps(message, default=_json_default, ensure_ascii=False).encode("utf-8")
    return _HEADER.pack(len(body)) + body


def write_frame(stream: IO[bytes], message: dict[str, Any]) -> None:
    stream.write(encode(message))
    stream.flush()


# --- operations ------------------------------------------------------------------------


def _connect(options: argparse.Namespace) -> Any:
    """In-memory DuckDB with the worker's hardened, locked configuration."""
    import duckdb

    return duckdb.connect(
        ":memory:",
        config={
            "memory_limit": f"{options.duckdb_memory_mb}MB",
            "threads": str(options.duckdb_threads),
            "enable_external_access": "false",
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
            "lock_configuration": "true",
        },
    )


_INSERT_EVIDENCE = """
    INSERT INTO evidence (
        evidence_id, scenario_id, dataset_id, source, timestamp,
        entity, content, metadata
    ) VALUES (?, ?, ?, ?, ?, ?, CAST(? AS JSON), CAST(? AS JSON))
"""

# Same shape as a real record after the JSON round trip (timestamp as an ISO string with an
# offset, content/metadata as JSON text).
_WARMUP_RECORD = [
    "warmup",
    "warmup",
    "warmup",
    "warmup",
    "2026-01-01T00:00:00+00:00",
    None,
    '{"text": "warmup"}',
    "{}",
]


def warm_up(options: argparse.Namespace) -> None:
    """Pay first-use costs before reporting ``ready``.

    Measured on Windows: the first ``scenario_sql`` call in a fresh worker took ~0.47 s
    against ~0.04 s once warm, all of it in the first insert of evidence rows (casting
    string timestamps and JSON). With no rows the first call already took ~0.03 s. This
    runs the same statements on a throwaway connection, so the cost moves out of the
    first request's deadline.
    """
    from evident.storage.query_policy import validate_select
    from evident.storage.repository import create_schema

    validate_select("SELECT evidence_id FROM evidence WHERE scenario_id = 'warmup' LIMIT 1")
    connection = _connect(options)
    try:
        create_schema(connection)
        connection.executemany(_INSERT_EVIDENCE, [_WARMUP_RECORD])
        connection.execute("SELECT * FROM evidence LIMIT 1").fetchall()
    finally:
        connection.close()


def _scenario_sql(payload: dict[str, Any], options: argparse.Namespace) -> dict[str, Any]:
    """Run one policy-checked SELECT over the scenario rows supplied by the parent.

    The parent reads the evidence rows (bounded) and sends them; the worker has no access
    to the evidence database file. The SQL policy is checked again here (defence in depth).
    """
    import time

    from evident.storage.query_policy import validate_select
    from evident.storage.repository import create_schema

    started = time.perf_counter()
    sql = str(payload["sql"])
    max_rows = int(payload["max_rows"])
    validate_select(sql)
    connection = _connect(options)
    try:
        create_schema(connection)
        records = payload.get("records") or []
        if records:
            connection.executemany(_INSERT_EVIDENCE, records)
        cursor = connection.execute(sql)
        columns = [description[0] for description in cursor.description or []]
        fetched = cursor.fetchmany(max_rows + 1)
        return {
            "columns": columns,
            "rows": [list(values) for values in fetched[:max_rows]],
            "truncated": len(fetched) > max_rows,
            "latency_ms": (time.perf_counter() - started) * 1000,
        }
    finally:
        connection.close()


OPERATIONS: dict[str, Operation] = {"scenario_sql": _scenario_sql}


# --- serving ---------------------------------------------------------------------------


def _classify(exc: BaseException) -> str:
    from evident.exceptions import QueryPolicyError

    if isinstance(exc, QueryPolicyError):
        return "policy_rejected"
    if isinstance(exc, MemoryError):
        return "resource_limit"
    try:
        import duckdb

        if isinstance(exc, duckdb.OutOfMemoryException):
            return "resource_limit"
        if isinstance(exc, duckdb.Error):
            return "policy_rejected"
    except ImportError:  # pragma: no cover - duckdb is a core dependency
        pass
    return "internal"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evident.runtime.worker")
    parser.add_argument("--memory-mb", type=int, default=1024)
    parser.add_argument("--duckdb-memory-mb", type=int, default=256)
    parser.add_argument("--duckdb-threads", type=int, default=1)
    parser.add_argument("--max-request-bytes", type=int, default=64 * 1024 * 1024)
    return parser.parse_args(argv)


def serve(
    operations: dict[str, Operation],
    argv: list[str] | None = None,
    *,
    warmup: Callable[[argparse.Namespace], None] | None = None,
) -> int:
    """Apply limits, warm up, send ``ready``, then serve requests until stdin closes.

    If ``warmup`` raises, no ``ready`` frame is sent and the process exits non-zero, so the
    parent reports a start failure instead of handing out a broken worker.
    """
    options = parse_args(argv)
    applied: dict[str, Any] = {}
    if os.name == "posix":
        from evident.runtime.oslimits import apply_posix_limits, set_parent_death_signal

        applied = apply_posix_limits(
            options.memory_mb * 1024 * 1024, max_file_bytes=64 * 1024 * 1024
        )
        applied["pdeathsig"] = set_parent_death_signal()
    # Keep the protocol stream private: stray prints go to stderr, never into a frame.
    out = sys.stdout.buffer
    sys.stdout = sys.stderr
    stdin = sys.stdin.buffer
    import duckdb  # noqa: F401 - warm import so request latency excludes it

    if warmup is not None:
        try:
            warmup(options)
        except Exception:  # noqa: BLE001 - never report ready after a failed warm-up
            return 3
    write_frame(
        out,
        {"ready": True, "pid": os.getpid(), "limits": applied, "warmed": warmup is not None},
    )
    while True:
        try:
            raw = read_frame(stdin, options.max_request_bytes)
        except FrameError:
            return 2
        if raw is None:
            return 0
        request_id = None
        try:
            request = json.loads(raw)
            if not isinstance(request, dict):
                raise ValueError("request must be an object")
            request_id = request.get("id")
            operation = operations.get(str(request.get("op")))
            if operation is None:
                response = {"id": request_id, "ok": False, "error": "unknown_operation"}
            else:
                result = operation(request.get("payload") or {}, options)
                response = {"id": request_id, "ok": True, "result": result}
        except Exception as exc:  # noqa: BLE001 - report, never crash on a bad request
            response = {"id": request_id, "ok": False, "error": _classify(exc)}
        write_frame(out, response)


def main(argv: list[str] | None = None) -> int:
    return serve(OPERATIONS, argv, warmup=warm_up)


if __name__ == "__main__":
    raise SystemExit(main())
