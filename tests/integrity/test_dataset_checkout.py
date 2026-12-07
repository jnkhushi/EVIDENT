"""Hash-verified dataset files must be checked out byte-for-byte on every platform.

A fresh Windows clone with Git's default `core.autocrlf=true` converted these files to CRLF, so
their SHA-256 no longer matched `data/synthetic/manifest.json` and dataset loading failed
(found 2026-12-07: 160 failures in a clean clone). `.gitattributes` marks them `-text`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from evident.utils import sha256_file

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "synthetic"


def _verified_files() -> list[str]:
    manifest = json.loads((DATASET / "manifest.json").read_text(encoding="utf-8"))
    return [entry["path"] for entry in manifest["files"]]


def test_every_hash_verified_dataset_file_is_exempt_from_line_ending_conversion() -> None:
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout of the repository and git on PATH")
    paths = [f"data/synthetic/{name}" for name in _verified_files()]
    output = subprocess.run(  # noqa: S603 - fixed git arguments, no shell
        [git, "-C", str(ROOT), "check-attr", "text", "--", *paths],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    attributes = dict(line.rsplit(": text: ", 1) for line in output.splitlines())
    assert attributes == {path: "unset" for path in paths}


def test_checked_out_dataset_files_match_their_manifest_hashes() -> None:
    manifest = json.loads((DATASET / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        path = DATASET / entry["path"]
        assert path.stat().st_size == entry["bytes"], entry["path"]
        assert sha256_file(path) == entry["sha256"], entry["path"]
