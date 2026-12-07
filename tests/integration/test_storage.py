from __future__ import annotations

from pathlib import Path

import pytest

from evident.domain import EvidenceRecord
from evident.exceptions import QueryPolicyError
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool


def make_record(evidence_id: str, scenario_id: str, timestamp: str) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=evidence_id,
        scenario_id=scenario_id,
        dataset_id="fixture",
        source="test",
        timestamp=timestamp,
        content={"message": evidence_id},
        metadata={"kind": "event"},
    )


def test_repository_round_trip_and_upsert(tmp_path: Path) -> None:
    path = tmp_path / "evidence.duckdb"
    with EvidenceRepository(path) as repository:
        assert (
            repository.upsert(
                [
                    make_record("ev-2", "scenario-a", "2026-01-02T00:00:00Z"),
                    make_record("ev-1", "scenario-a", "2026-01-01T00:00:00Z"),
                ]
            )
            == 2
        )
        assert repository.count() == 2
        assert [record.evidence_id for record in repository.list_scenario("scenario-a")] == [
            "ev-1",
            "ev-2",
        ]
        assert repository.get("ev-1").content == {"message": "ev-1"}
        updated = make_record("ev-1", "scenario-a", "2026-01-03T00:00:00Z")
        updated.content = {"message": "updated"}
        repository.upsert([updated])
        assert repository.count() == 2
        assert repository.get("ev-1").content == {"message": "updated"}
    with EvidenceRepository(path) as repository:
        assert repository.count() == 2
        assert repository.list_datasets() == ["fixture"]


def test_sql_tool_is_scenario_isolated_and_decodes_json(tmp_path: Path) -> None:
    with EvidenceRepository(tmp_path / "evidence.duckdb") as repository:
        repository.upsert(
            [
                make_record("ev-a", "scenario-a", "2026-01-01T00:00:00Z"),
                make_record("ev-b", "scenario-b", "2026-01-01T00:00:00Z"),
            ]
        )
        tool = ScenarioSQLTool(repository)
        result = tool.run("SELECT * FROM evidence ORDER BY evidence_id", scenario_id="scenario-a")
        assert result.row_count == 1
        assert result.evidence_ids == ["ev-a"]
        assert result.rows[0]["content"] == {"message": "ev-a"}
        assert result.rows[0]["metadata"] == {"kind": "event"}


def test_sql_tool_applies_row_limit(tmp_path: Path) -> None:
    with EvidenceRepository(tmp_path / "evidence.duckdb") as repository:
        repository.upsert(
            [
                make_record("ev-1", "scenario-a", "2026-01-01T00:00:00Z"),
                make_record("ev-2", "scenario-a", "2026-01-02T00:00:00Z"),
            ]
        )
        result = ScenarioSQLTool(repository, max_rows=1).run(
            "SELECT * FROM evidence ORDER BY evidence_id", scenario_id="scenario-a"
        )
        assert result.row_count == 1
        assert result.truncated is True


def test_sql_tool_rejects_unknown_table(tmp_path: Path) -> None:
    with (
        EvidenceRepository(tmp_path / "evidence.duckdb") as repository,
        pytest.raises(QueryPolicyError, match="table is not allowed"),
    ):
        ScenarioSQLTool(repository).run("SELECT * FROM other", scenario_id="scenario-a")
