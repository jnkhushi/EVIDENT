from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import duckdb

from evident.domain import EvidenceRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS evidence (
    evidence_id VARCHAR PRIMARY KEY,
    scenario_id VARCHAR NOT NULL,
    dataset_id VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    entity VARCHAR,
    content JSON NOT NULL,
    metadata JSON NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT current_timestamp
)
"""


def create_schema(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(SCHEMA)
    connection.execute(
        "CREATE INDEX IF NOT EXISTS evidence_scenario_time "
        "ON evidence(scenario_id, timestamp, evidence_id)"
    )


def record_values(record: EvidenceRecord) -> tuple[Any, ...]:
    return (
        record.evidence_id,
        record.scenario_id,
        record.dataset_id,
        record.source,
        record.timestamp,
        record.entity,
        json.dumps(record.content, sort_keys=True, ensure_ascii=False),
        json.dumps(record.metadata, sort_keys=True, ensure_ascii=False),
    )


class EvidenceRepository:
    def __init__(self, path: Path | str = "var/evident.duckdb") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = duckdb.connect(str(self.path))
        create_schema(self.connection)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> EvidenceRepository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def upsert(self, records: Iterable[EvidenceRecord]) -> int:
        values = [record_values(record) for record in records]
        if not values:
            return 0
        self.connection.executemany(
            """
            INSERT INTO evidence (
                evidence_id, scenario_id, dataset_id, source, timestamp,
                entity, content, metadata
            ) VALUES (?, ?, ?, ?, ?, ?, CAST(? AS JSON), CAST(? AS JSON))
            ON CONFLICT (evidence_id) DO UPDATE SET
                scenario_id = excluded.scenario_id,
                dataset_id = excluded.dataset_id,
                source = excluded.source,
                timestamp = excluded.timestamp,
                entity = excluded.entity,
                content = excluded.content,
                metadata = excluded.metadata
            """,
            values,
        )
        return len(values)

    @staticmethod
    def _from_row(row: tuple[Any, ...]) -> EvidenceRecord:
        return EvidenceRecord(
            evidence_id=row[0],
            scenario_id=row[1],
            dataset_id=row[2],
            source=row[3],
            timestamp=row[4],
            entity=row[5],
            content=json.loads(row[6]) if isinstance(row[6], str) else row[6],
            metadata=json.loads(row[7]) if isinstance(row[7], str) else row[7],
        )

    def get(self, evidence_id: str) -> EvidenceRecord | None:
        row = self.connection.execute(
            """
            SELECT evidence_id, scenario_id, dataset_id, source, timestamp,
                   entity, content, metadata
            FROM evidence WHERE evidence_id = ?
            """,
            [evidence_id],
        ).fetchone()
        return self._from_row(row) if row else None

    def list_scenario(
        self, scenario_id: str, *, limit: int = 5000, offset: int = 0
    ) -> list[EvidenceRecord]:
        rows = self.connection.execute(
            """
            SELECT evidence_id, scenario_id, dataset_id, source, timestamp,
                   entity, content, metadata
            FROM evidence
            WHERE scenario_id = ?
            ORDER BY timestamp, evidence_id
            LIMIT ? OFFSET ?
            """,
            [scenario_id, limit, offset],
        ).fetchall()
        return [self._from_row(row) for row in rows]

    def count_scenario(self, scenario_id: str) -> int:
        row = self.connection.execute(
            "SELECT count(*) FROM evidence WHERE scenario_id = ?", [scenario_id]
        ).fetchone()
        return int(row[0]) if row else 0

    def list_datasets(self) -> list[str]:
        rows = self.connection.execute(
            "SELECT DISTINCT dataset_id FROM evidence ORDER BY dataset_id"
        ).fetchall()
        return [str(row[0]) for row in rows]

    def count(self) -> int:
        row = self.connection.execute("SELECT count(*) FROM evidence").fetchone()
        return int(row[0]) if row else 0
