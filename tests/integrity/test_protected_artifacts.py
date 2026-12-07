"""The recorded research artifacts and protected configuration must stay byte-for-byte unchanged.

`protected_blobs.json` pins every protected path to the git blob ID of its stored content. Git
blob IDs are used instead of hashes of the checked-out files because a Windows checkout may
convert line endings; the stored content is identical on every platform.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("protected_blobs.json")
PREFIXES = ("experiments/", "data/", ".github/", "scripts/")
FILES = ("pyproject.toml", "uv.lock")


def _git(*args: str) -> str:
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout of the repository and git on PATH")
    result = subprocess.run(  # noqa: S603 - fixed git arguments, no shell
        [git, "-C", str(ROOT), *args], capture_output=True, text=True, check=True
    )
    return result.stdout


def _is_protected(path: str) -> bool:
    return path.startswith(PREFIXES) or path in FILES


def test_committed_protected_files_match_the_manifest() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    # 223 here: the evidence repository also holds the third-party DiagChain archive, which is
    # not distributed in the public repository (docs/research/diagchain_reference.md).
    assert manifest["count"] == len(manifest["blobs"]) == 223

    committed: dict[str, str] = {}
    for line in _git("ls-tree", "-r", "HEAD", "--format=%(objectname) %(path)").splitlines():
        blob, path = line.split(" ", 1)
        if _is_protected(path):
            committed[path] = blob

    missing = sorted(set(manifest["blobs"]) - set(committed))
    added = sorted(set(committed) - set(manifest["blobs"]))
    changed = sorted(
        p for p in manifest["blobs"] if p in committed and committed[p] != manifest["blobs"][p]
    )
    assert not missing, f"protected files removed: {missing}"
    assert not added, f"files added under protected paths without a manifest update: {added}"
    assert not changed, f"protected files changed: {changed}"


def test_protected_files_are_unmodified_in_the_working_tree() -> None:
    status = _git(
        "status",
        "--porcelain=v1",
        "--untracked-files=no",
        "--",
        *(prefix.rstrip("/") for prefix in PREFIXES),
        *FILES,
    )
    assert status == "", f"protected files modified in the working tree:\n{status}"
