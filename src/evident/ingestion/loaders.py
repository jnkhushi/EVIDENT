from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Literal

import pyarrow.parquet as pq
from pydantic import BaseModel, ConfigDict, Field

from evident.domain import EvidenceRecord
from evident.exceptions import IngestionError
from evident.utils import sha256_file, stable_id, utc_now


class RowError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row: int
    message: str


class IngestionReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    format: Literal["json", "jsonl", "csv", "parquet"]
    sha256: str
    byte_size: int
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    errors: list[RowError] = Field(default_factory=list)
    ingested_at: str


def _parse_json_object(value: Any, field: str) -> dict[str, Any]:
    if value is None or value == "":
        return {}
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{field} must be a JSON object: {exc.msg}") from exc
        if isinstance(parsed, dict):
            return parsed
    raise ValueError(f"{field} must be a JSON object")


def record_from_mapping(
    row: Mapping[str, Any],
    *,
    dataset_id: str,
    source: str,
    scenario_id: str | None,
) -> EvidenceRecord:
    payload = dict(row)
    if scenario_id is not None:
        payload["scenario_id"] = scenario_id
    payload.setdefault("dataset_id", dataset_id)
    payload.setdefault("source", source)
    payload["content"] = _parse_json_object(payload.get("content", {}), "content")
    payload["metadata"] = _parse_json_object(payload.get("metadata", {}), "metadata")
    if not payload.get("evidence_id"):
        identity = {key: value for key, value in payload.items() if key != "evidence_id"}
        payload["evidence_id"] = stable_id("ev", identity)
    return EvidenceRecord.model_validate(payload)


def ingest_rows(
    rows: Iterable[Mapping[str, Any]],
    *,
    path: Path,
    file_format: Literal["json", "jsonl", "csv", "parquet"],
    dataset_id: str,
    source: str,
    scenario_id: str | None = None,
    max_records: int = 10_000,
    strict: bool = False,
) -> tuple[list[EvidenceRecord], IngestionReport]:
    if max_records < 1:
        raise ValueError("max_records must be positive")
    records: list[EvidenceRecord] = []
    errors: list[RowError] = []
    total_rows = 0
    for row_number, row in enumerate(rows, start=1):
        if total_rows >= max_records:
            break
        total_rows += 1
        try:
            if not isinstance(row, Mapping):
                raise ValueError("row must be an object")
            records.append(
                record_from_mapping(
                    row,
                    dataset_id=dataset_id,
                    source=source,
                    scenario_id=scenario_id,
                )
            )
        except (ValueError, TypeError) as exc:
            errors.append(RowError(row=row_number, message=str(exc)))
            if strict:
                raise IngestionError(f"{path}: row {row_number}: {exc}") from exc
    report = IngestionReport(
        path=str(path),
        format=file_format,
        sha256=sha256_file(path),
        byte_size=path.stat().st_size,
        total_rows=total_rows,
        accepted_rows=len(records),
        rejected_rows=len(errors),
        errors=errors,
        ingested_at=utc_now().isoformat(),
    )
    return records, report


def _json_rows(path: Path) -> list[Mapping[str, Any]]:
    try:
        with path.open(encoding="utf-8-sig") as handle:
            payload = json.load(handle)
    except json.JSONDecodeError as exc:
        raise IngestionError(f"{path}: invalid JSON: {exc.msg}") from exc
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        if isinstance(payload.get("evidence"), list):
            return payload["evidence"]
        return [payload]
    raise IngestionError(f"{path}: top-level JSON must be an array or object")


def _jsonl_rows(path: Path) -> Iterable[Mapping[str, Any]]:
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                yield {"__line_number__": line_number, "__parse_error__": exc.msg}
                continue
            if isinstance(payload, dict):
                yield payload
            else:
                yield {"__line_number__": line_number, "__parse_error__": "line must be an object"}


def _reject_jsonl_parse_errors(
    rows: Iterable[Mapping[str, Any]], path: Path, strict: bool
) -> Iterable[Mapping[str, Any]]:
    for row in rows:
        if "__parse_error__" in row:
            message = f"line {row.get('__line_number__', '?')}: {row['__parse_error__']}"
            if strict:
                raise IngestionError(f"{path}: {message}")
            yield {"__invalid__": message}
        else:
            yield row


def _csv_rows(path: Path) -> Iterable[Mapping[str, Any]]:
    reserved = {
        "evidence_id",
        "scenario_id",
        "dataset_id",
        "source",
        "timestamp",
        "entity",
        "content",
        "metadata",
    }
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            return
        for row in reader:
            payload = {key: value for key, value in row.items() if key in reserved}
            if "content" not in payload:
                payload["content"] = {
                    key: value for key, value in row.items() if key not in reserved
                }
            yield payload


def _parquet_rows(path: Path) -> Iterable[Mapping[str, Any]]:
    parquet = pq.ParquetFile(path)
    for batch in parquet.iter_batches():
        yield from batch.to_pylist()


def ingest_evidence_file(
    path: Path,
    *,
    dataset_id: str,
    source: str,
    scenario_id: str | None = None,
    max_records: int = 10_000,
    max_file_mb: int = 512,
    strict: bool = False,
) -> tuple[list[EvidenceRecord], IngestionReport]:
    path = Path(path)
    if not path.is_file():
        raise IngestionError(f"evidence file does not exist: {path}")
    if path.stat().st_size > max_file_mb * 1024 * 1024:
        raise IngestionError(f"evidence file exceeds {max_file_mb} MiB: {path}")
    suffix = path.suffix.lower()
    if suffix == ".json":
        file_format: Literal["json", "jsonl", "csv", "parquet"] = "json"
        rows: Iterable[Mapping[str, Any]] = _json_rows(path)
    elif suffix == ".jsonl":
        file_format = "jsonl"
        rows = _reject_jsonl_parse_errors(_jsonl_rows(path), path, strict)
    elif suffix == ".csv":
        file_format = "csv"
        rows = _csv_rows(path)
    elif suffix in {".parquet", ".pq"}:
        file_format = "parquet"
        rows = _parquet_rows(path)
    else:
        raise IngestionError(f"unsupported evidence format: {path.suffix}")
    return ingest_rows(
        rows,
        path=path,
        file_format=file_format,
        dataset_id=dataset_id,
        source=source,
        scenario_id=scenario_id,
        max_records=max_records,
        strict=strict,
    )
