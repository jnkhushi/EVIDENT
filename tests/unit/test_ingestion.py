from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from evident.exceptions import IngestionError
from evident.ingestion.loaders import ingest_evidence_file, ingest_rows


def sample_row(evidence_id: str | None = None) -> dict[str, object]:
    row: dict[str, object] = {
        "scenario_id": "scenario-a",
        "timestamp": "2026-01-01T00:00:00Z",
        "content": {"message": "login succeeded"},
    }
    if evidence_id:
        row["evidence_id"] = evidence_id
    return row


def test_json_ingestion_derives_stable_ids(tmp_path: Path) -> None:
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps([sample_row()]), encoding="utf-8")
    records, report = ingest_evidence_file(path, dataset_id="fixture", source="test")
    assert len(records) == 1
    assert records[0].evidence_id.startswith("ev-")
    assert report.accepted_rows == 1
    assert report.rejected_rows == 0
    assert report.byte_size == path.stat().st_size
    assert len(report.sha256) == 64


def test_malformed_row_is_reported_and_strict_mode_raises(tmp_path: Path) -> None:
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps([sample_row(), {"content": {}}]), encoding="utf-8")
    records, report = ingest_evidence_file(path, dataset_id="fixture", source="test")
    assert len(records) == 1
    assert report.rejected_rows == 1
    assert report.errors[0].row == 2
    with pytest.raises(IngestionError, match="row 2"):
        ingest_evidence_file(path, dataset_id="fixture", source="test", strict=True)


def test_jsonl_parse_error_is_counted(tmp_path: Path) -> None:
    path = tmp_path / "evidence.jsonl"
    path.write_text(json.dumps(sample_row()) + "\nnot-json\n", encoding="utf-8")
    records, report = ingest_evidence_file(path, dataset_id="fixture", source="test")
    assert len(records) == 1
    assert report.total_rows == 2
    assert report.rejected_rows == 1


def test_csv_content_is_parsed_and_extra_columns_are_preserved(tmp_path: Path) -> None:
    path = tmp_path / "evidence.csv"
    path.write_text(
        "scenario_id,timestamp,message\nscenario-a,2026-01-01T00:00:00Z,hello\n",
        encoding="utf-8",
    )
    records, report = ingest_evidence_file(path, dataset_id="fixture", source="test")
    assert report.accepted_rows == 1
    assert records[0].content == {"message": "hello"}


def test_parquet_ingestion(tmp_path: Path) -> None:
    path = tmp_path / "evidence.parquet"
    table = pa.table(
        {
            "evidence_id": ["ev-parquet"],
            "scenario_id": ["scenario-a"],
            "timestamp": ["2026-01-01T00:00:00Z"],
            "content": [json.dumps({"message": "from parquet"})],
        }
    )
    pq.write_table(table, path)
    records, report = ingest_evidence_file(path, dataset_id="fixture", source="test")
    assert report.accepted_rows == 1
    assert records[0].content == {"message": "from parquet"}


def test_record_limit_bounds_rows_read(tmp_path: Path) -> None:
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps([sample_row(), sample_row(), sample_row()]), encoding="utf-8")
    records, report = ingest_evidence_file(path, dataset_id="fixture", source="test", max_records=2)
    assert len(records) == 2
    assert report.total_rows == 2


def test_ingest_rows_rejects_invalid_limit(tmp_path: Path) -> None:
    path = tmp_path / "evidence.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="max_records"):
        ingest_rows(
            [], path=path, file_format="json", dataset_id="fixture", source="test", max_records=0
        )


def test_invalid_json_is_an_ingestion_error(tmp_path: Path) -> None:
    path = tmp_path / "evidence.json"
    path.write_text("{invalid", encoding="utf-8")
    with pytest.raises(IngestionError, match="invalid JSON"):
        ingest_evidence_file(path, dataset_id="fixture", source="test")
