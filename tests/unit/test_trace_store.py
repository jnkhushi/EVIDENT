from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from evident.observability.traces import TraceStore, TraceWriteResult


def _record(execution_id: str, owner: str = "local") -> dict[str, object]:
    return {
        "execution_id": execution_id,
        "owner": owner,
        "state": "COMPLETED",
        "lifecycle": [],
        "events": [],
    }


def test_trace_roundtrip_and_owner_isolation(tmp_path: Path) -> None:
    store = TraceStore(tmp_path)
    assert store.write(_record("a" * 32)) is True
    assert store.read("a" * 32, "local") is not None
    assert store.read("a" * 32, "other") is None
    assert store.read("a" * 32, "") is None


def test_trace_rejects_malformed_execution_ids(tmp_path: Path) -> None:
    store = TraceStore(tmp_path)
    malformed = [
        "../escape",
        "a" * 31,
        "a" * 33,
        "A" * 32,
        "a" * 32 + "\n",
        " a" + "a" * 31,
        "a" * 32 + "/x",
    ]
    for execution_id in malformed:
        assert store.write(_record(execution_id)) is False
        assert store.read(execution_id, "local") is None
    assert list(tmp_path.glob("*.json")) == []


def test_trace_corrupt_file_is_ignored(tmp_path: Path) -> None:
    store = TraceStore(tmp_path)
    path = tmp_path / f"{'b' * 32}.json"
    path.write_text("{not json", encoding="utf-8")
    assert store.read("b" * 32, "local") is None


def test_trace_retention_is_per_owner(tmp_path: Path) -> None:
    store = TraceStore(tmp_path, max_files=1)
    assert store.write(_record("a" * 32, "owner-a")) is True
    assert store.write(_record("b" * 32, "owner-b")) is True
    assert store.write(_record("c" * 32, "owner-a")) is True
    assert store.read("a" * 32, "owner-a") is None
    assert store.read("c" * 32, "owner-a") is not None
    assert store.read("b" * 32, "owner-b") is not None


def test_trace_retention_preserves_unrelated_json(tmp_path: Path) -> None:
    unrelated = tmp_path / "unrelated.json"
    unrelated.write_text("{}", encoding="utf-8")
    near_valid = tmp_path / f"{'7' * 32}.json"
    near_valid.write_text(
        json.dumps({"execution_id": "7" * 32, "owner": "local", "state": "COMPLETED"}),
        encoding="utf-8",
    )
    old = time.time() - 100
    os.utime(unrelated, (old, old))
    os.utime(near_valid, (old, old))
    store = TraceStore(tmp_path, max_files=1)
    assert store.write(_record("d" * 32)) is True
    assert unrelated.exists()
    assert near_valid.exists()
    assert store.read("7" * 32, "local") is None
    assert store.read("d" * 32, "local") is not None


def test_trace_retention_removes_old_files(tmp_path: Path) -> None:
    store = TraceStore(tmp_path, max_age_seconds=1)
    old_id = "d" * 32
    assert store.write(_record(old_id)) is True
    old = time.time() - 10
    os.utime(tmp_path / f"{old_id}.json", (old, old))
    assert store.write(_record("e" * 32)) is True
    assert store.read(old_id, "local") is None
    assert store.read("e" * 32, "local") is not None


def test_trace_retention_boundary_keeps_max_files(tmp_path: Path) -> None:
    store = TraceStore(tmp_path, max_files=2)
    for index in range(4):
        assert store.write(_record(f"{index:032x}")) is True
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_concurrent_same_id_writes_are_valid(tmp_path: Path) -> None:
    store = TraceStore(tmp_path)
    execution_id = "c" * 32

    def write(index: int) -> bool:
        return store.write(_record(execution_id, f"owner-{index}"))

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(write, range(32)))
    assert all(results)
    record = store.read(execution_id, "owner-0")
    if record is None:
        record = next(
            (
                store.read(execution_id, f"owner-{index}")
                for index in range(32)
                if store.read(execution_id, f"owner-{index}") is not None
            ),
            None,
        )
    assert record is not None
    assert record["execution_id"] == execution_id
    assert list(tmp_path.glob("*.tmp")) == []


def test_cleanup_failure_does_not_change_persistence(tmp_path: Path) -> None:
    store = TraceStore(tmp_path)
    with patch.object(TraceStore, "_cleanup_locked", side_effect=OSError("cleanup boom")):
        result = store.write_result(_record("f" * 32))
    assert result == TraceWriteResult(True, False, "cleanup_error")
    assert (tmp_path / f"{'f' * 32}.json").exists()


def test_replace_failure_cleans_temp_file(tmp_path: Path) -> None:
    store = TraceStore(tmp_path)
    with patch.object(Path, "replace", side_effect=OSError("replace boom")):
        result = store.write_result(_record("g" * 32))
    assert result.persisted is False
    assert list(tmp_path.glob("*.tmp")) == []


def test_stale_temp_cleanup_is_narrow(tmp_path: Path) -> None:
    stale = tmp_path / f".{'1' * 32}.old.tmp"
    stale.write_text("partial", encoding="utf-8")
    old = time.time() - 100
    os.utime(stale, (old, old))
    unrelated = tmp_path / ".keep.tmp"
    unrelated.write_text("keep", encoding="utf-8")
    store = TraceStore(tmp_path, max_age_seconds=1)
    assert store.write(_record("2" * 32)) is True
    assert not stale.exists()
    assert unrelated.exists()


def test_oversized_trace_is_not_written_or_read(tmp_path: Path) -> None:
    store = TraceStore(tmp_path, max_file_bytes=128)
    execution_id = "3" * 32
    record = _record(execution_id)
    record["pad"] = "x" * 200
    assert store.write(record) is False
    assert not (tmp_path / f"{execution_id}.json").exists()
    (tmp_path / f"{execution_id}.json").write_text(json.dumps(record), encoding="utf-8")
    assert store.read(execution_id, "local") is None


def test_deeply_nested_trace_is_rejected(tmp_path: Path) -> None:
    store = TraceStore(tmp_path, max_file_bytes=10_000_000)
    execution_id = "4" * 32
    path = tmp_path / f"{execution_id}.json"
    path.write_text("[" * 2000 + "]" * 2000, encoding="utf-8")
    assert store.read(execution_id, "local") is None


def test_trace_root_must_be_directory(tmp_path: Path) -> None:
    root = tmp_path / "not-a-dir"
    root.write_text("x", encoding="utf-8")
    store = TraceStore(root)
    assert store.write(_record("5" * 32)) is False


def test_trace_write_creates_nested_directory(tmp_path: Path) -> None:
    store = TraceStore(tmp_path / "missing" / "nested")
    assert store.write(_record("6" * 32)) is True
    assert json.loads((store.root / f"{'6' * 32}.json").read_text())["owner"] == "local"
