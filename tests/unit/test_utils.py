from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from evident.utils import JsonFormatter, canonical_json, json_safe, sha256_file, stable_id


def test_canonical_json_is_order_independent() -> None:
    assert canonical_json({"b": 2, "a": 1}) == canonical_json({"a": 1, "b": 2})


def test_stable_id_is_deterministic_and_content_sensitive() -> None:
    assert stable_id("ev", {"value": 1}) == stable_id("ev", {"value": 1})
    assert stable_id("ev", {"value": 1}) != stable_id("ev", {"value": 2})


def test_sha256_file_reads_exact_bytes(tmp_path: Path) -> None:
    path = tmp_path / "sample.bin"
    path.write_bytes(b"abc")
    assert sha256_file(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_json_safe_handles_nested_dates_and_paths() -> None:
    payload = {"when": datetime(2026, 1, 1, tzinfo=UTC), "path": Path("sample"), "items": (1, 2)}
    safe = json_safe(payload)
    assert safe["when"] == "2026-01-01T00:00:00+00:00"
    assert safe["path"] == "sample"
    assert safe["items"] == [1, 2]
    json.dumps(safe)


def test_json_formatter_emits_parseable_json() -> None:
    record = logging.getLogger("test").makeRecord(
        name="test",
        level=logging.INFO,
        fn="test",
        lno=1,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "hello world"
    assert payload["level"] == "INFO"
