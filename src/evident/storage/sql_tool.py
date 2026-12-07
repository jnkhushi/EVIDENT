from __future__ import annotations

import json
import threading
import time
from contextlib import suppress
from datetime import datetime
from typing import Any

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from evident.exceptions import QueryPolicyError
from evident.storage.query_policy import validate_select
from evident.storage.repository import EvidenceRepository, create_schema, record_values
from evident.utils.common import utc_isoformat


def _result_row(columns: list[str], values: Any) -> dict[str, Any]:
    """One output row, built the same way in thread and process isolation.

    Timestamps become canonical UTC text (the worker writes them with the same
    ``utc_isoformat``), so the result does not depend on the isolation mode or on the
    host's time zone. JSON columns are parsed.
    """
    row = {
        column: utc_isoformat(value) if isinstance(value, datetime) else value
        for column, value in zip(columns, values, strict=True)
    }
    for column in ("content", "metadata"):
        if isinstance(row.get(column), str):
            row[column] = json.loads(row[column])
    return row


class QueryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    latency_ms: float
    evidence_ids: list[str] = Field(default_factory=list)


class ScenarioSQLTool:
    """Read-only SQL tool with a single in-flight query.

    Queries are serialized so that the cooperative interrupt hook can never
    cancel an unrelated execution: at most one connection exists at a time.
    This intentionally trades SQL concurrency for interruption safety.
    """

    def __init__(
        self,
        repository: EvidenceRepository,
        *,
        max_rows: int = 100,
        max_scenario_evidence: int = 5000,
    ) -> None:
        if max_rows < 1 or max_scenario_evidence < 1:
            raise ValueError("query limits must be positive")
        self.repository = repository
        self.max_rows = max_rows
        self.max_scenario_evidence = max_scenario_evidence
        self._connections: set[duckdb.DuckDBPyConnection] = set()
        self._connections_lock = threading.Lock()
        self._query_lock = threading.Lock()

    @property
    def active_connections(self) -> int:
        with self._connections_lock:
            return len(self._connections)

    def interrupt_all(self) -> None:
        """Best-effort cooperative cancellation of the in-flight query.

        DuckDB connections are interrupted, not closed, so the owning thread can
        unwind safely. This is not a hard kill: a query that ignores interruption
        keeps running and the executor reports the attempt as abandoned. Because
        queries are serialized, at most one connection is ever interrupted.
        """
        with self._connections_lock:
            connections = list(self._connections)
        for connection in connections:
            with suppress(Exception):
                connection.interrupt()

    # --- process isolation (Phase 2) -------------------------------------------------
    def prepare(self, sql: str, *, scenario_id: str) -> dict[str, Any]:
        """Parent-side half of an isolated query: policy check and bounded evidence read.

        The worker process never opens the evidence database; it receives only the rows
        of this scenario. The policy is checked again inside the worker.
        """
        validate_select(sql)
        with self._query_lock:
            if self.repository.count_scenario(scenario_id) > self.max_scenario_evidence:
                raise QueryPolicyError(
                    f"scenario exceeds {self.max_scenario_evidence} evidence records"
                )
            records = self.repository.list_scenario(scenario_id, limit=self.max_scenario_evidence)
        return {
            "sql": sql,
            "max_rows": self.max_rows,
            "records": [list(record_values(record)) for record in records],
        }

    @staticmethod
    def finish(raw: dict[str, Any]) -> QueryResult:
        """Build the tool output from a worker result (same shape as ``run``)."""
        columns = [str(column) for column in raw["columns"]]
        rows = [_result_row(columns, values) for values in raw["rows"]]
        evidence_ids = [
            str(row["evidence_id"]) for row in rows if isinstance(row.get("evidence_id"), str)
        ]
        return QueryResult(
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=bool(raw["truncated"]),
            latency_ms=float(raw.get("latency_ms", 0.0)),
            evidence_ids=list(dict.fromkeys(evidence_ids)),
        )

    def run(
        self,
        sql: str,
        *,
        scenario_id: str,
        parameters: list[Any] | None = None,
    ) -> QueryResult:
        started = time.perf_counter()
        validate_select(sql)
        with self._query_lock:
            if self.repository.count_scenario(scenario_id) > self.max_scenario_evidence:
                raise QueryPolicyError(
                    f"scenario exceeds {self.max_scenario_evidence} evidence records"
                )
            records = self.repository.list_scenario(scenario_id, limit=self.max_scenario_evidence)
            connection = duckdb.connect(":memory:")
            with self._connections_lock:
                self._connections.add(connection)
            try:
                create_schema(connection)
                if records:
                    connection.executemany(
                        """
                        INSERT INTO evidence (
                            evidence_id, scenario_id, dataset_id, source, timestamp,
                            entity, content, metadata
                        ) VALUES (?, ?, ?, ?, ?, ?, CAST(? AS JSON), CAST(? AS JSON))
                        """,
                        [record_values(record) for record in records],
                    )
                cursor = connection.execute(sql, parameters or [])
                columns = [description[0] for description in cursor.description or []]
                fetched = cursor.fetchmany(self.max_rows + 1)
                truncated = len(fetched) > self.max_rows
                rows = [_result_row(columns, values) for values in fetched[: self.max_rows]]
                evidence_ids = [
                    str(row["evidence_id"])
                    for row in rows
                    if isinstance(row.get("evidence_id"), str)
                ]
                return QueryResult(
                    columns=columns,
                    rows=rows,
                    row_count=len(rows),
                    truncated=truncated,
                    latency_ms=(time.perf_counter() - started) * 1000,
                    evidence_ids=list(dict.fromkeys(evidence_ids)),
                )
            except duckdb.Error as exc:
                raise QueryPolicyError(f"query execution failed: {exc}") from exc
            finally:
                with self._connections_lock:
                    self._connections.discard(connection)
                connection.close()
