"""The recorded research artifacts and protected configuration must stay byte-for-byte unchanged.

`protected_blobs.json` pins every protected path to the git blob ID of its stored content. Git
blob IDs are used instead of hashes of the checked-out files because a Windows checkout may
convert line endings; the stored content is identical on every platform.

The manifest has two parts:

* `blobs`, the original baseline (223 files, identical to the evidence repository), which is never
  edited;
* `authorized_changes`, explicitly approved changes to protected configuration, each naming its
  baseline blob (or null for a new file), the approved blob, the approval and the reason.

The expected state is the baseline with the authorized changes applied. Anything else under a
protected path fails: a changed, removed or added file without a matching authorized change, or an
authorized change whose baseline does not match. Research artifacts under `experiments/` and
`data/` can never be changed through `authorized_changes`.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("protected_blobs.json")
PREFIXES = ("experiments/", "data/", ".github/", "scripts/")
FILES = ("pyproject.toml", "uv.lock")
RESEARCH_PREFIXES = ("experiments/", "data/")
BASELINE_COUNT = 223
BLOB_ID = re.compile(r"[0-9a-f]{40}")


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


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def expected_blobs(manifest: dict) -> dict[str, str]:
    """The baseline with every authorized change applied; raises on an invalid change record."""
    baseline: dict[str, str] = manifest["blobs"]
    expected = dict(baseline)
    seen: set[str] = set()
    for change in manifest.get("authorized_changes", []):
        path = change["path"]
        if path in seen:
            raise ValueError(f"{path}: more than one authorized change")
        seen.add(path)
        if not _is_protected(path):
            raise ValueError(f"{path}: not a protected path")
        if path.startswith(RESEARCH_PREFIXES):
            raise ValueError(f"{path}: research artifacts cannot be changed")
        if not str(change.get("approved", "")).strip() or not str(change.get("reason", "")).strip():
            raise ValueError(f"{path}: the change has no recorded approval or reason")
        if not BLOB_ID.fullmatch(str(change.get("blob", ""))):
            raise ValueError(f"{path}: the approved blob is not a blob ID")
        if baseline.get(path) != change["baseline_blob"]:
            raise ValueError(f"{path}: the recorded baseline blob does not match the baseline")
        expected[path] = change["blob"]
    return expected


def compare(expected: dict[str, str], committed: dict[str, str]) -> list[str]:
    """Describe every difference between the expected and the committed protected files."""
    problems = []
    missing = sorted(set(expected) - set(committed))
    added = sorted(set(committed) - set(expected))
    changed = sorted(p for p in expected if p in committed and committed[p] != expected[p])
    if missing:
        problems.append(f"protected files removed: {missing}")
    if added:
        problems.append(f"files added under protected paths without an authorized change: {added}")
    if changed:
        problems.append(f"protected files changed without an authorized change: {changed}")
    return problems


def _committed() -> dict[str, str]:
    committed: dict[str, str] = {}
    for line in _git("ls-tree", "-r", "HEAD", "--format=%(objectname) %(path)").splitlines():
        blob, path = line.split(" ", 1)
        if _is_protected(path):
            committed[path] = blob
    return committed


def test_baseline_is_complete_and_research_artifacts_are_untouched() -> None:
    manifest = _manifest()
    # 223 here: the evidence repository also holds the third-party DiagChain archive, which is
    # not distributed in the public repository (docs/research/diagchain_reference.md).
    assert manifest["count"] == len(manifest["blobs"]) == BASELINE_COUNT
    committed = _committed()
    research = {p: b for p, b in manifest["blobs"].items() if p.startswith(RESEARCH_PREFIXES)}
    assert research, "the baseline lists no research artifacts"
    assert {p: committed.get(p) for p in research} == research


def test_committed_protected_files_match_the_manifest() -> None:
    problems = compare(expected_blobs(_manifest()), _committed())
    assert not problems, "\n".join(problems)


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


# --- The checks above must catch tampering. These tests feed them altered data. ---

WORKFLOW = ".github/workflows/ci.yml"


def test_unauthorized_workflow_change_is_detected() -> None:
    expected = expected_blobs(_manifest())
    tampered = dict(expected, **{WORKFLOW: "0" * 40})
    assert compare(expected, tampered) == [
        f"protected files changed without an authorized change: ['{WORKFLOW}']"
    ]


def test_reverting_the_workflow_to_its_baseline_is_detected() -> None:
    manifest = _manifest()
    expected = expected_blobs(manifest)
    reverted = dict(expected, **{WORKFLOW: manifest["blobs"][WORKFLOW]})
    assert compare(expected, reverted)


def test_added_or_removed_protected_files_are_detected() -> None:
    expected = expected_blobs(_manifest())
    added = dict(expected, **{".github/workflows/extra.yml": "1" * 40})
    removed = {p: b for p, b in expected.items() if p != WORKFLOW}
    assert compare(expected, added) == [
        "files added under protected paths without an authorized change: "
        "['.github/workflows/extra.yml']"
    ]
    assert compare(expected, removed) == [f"protected files removed: ['{WORKFLOW}']"]


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("baseline_blob", "2" * 40, "baseline blob does not match"),
        ("approved", "", "no recorded approval"),
        ("blob", "not-a-blob", "not a blob ID"),
        ("path", "README.md", "not a protected path"),
    ],
)
def test_invalid_authorized_changes_are_rejected(field: str, value: str, message: str) -> None:
    manifest = _manifest()
    change = dict(manifest["authorized_changes"][0], **{field: value})
    manifest["authorized_changes"] = [change]
    with pytest.raises(ValueError, match=message):
        expected_blobs(manifest)


def test_research_artifacts_cannot_be_authorized_away() -> None:
    manifest = _manifest()
    path = next(p for p in manifest["blobs"] if p.startswith("experiments/"))
    manifest["authorized_changes"] = [
        {
            "path": path,
            "baseline_blob": manifest["blobs"][path],
            "blob": "3" * 40,
            "approved": "anyone",
            "reason": "any",
        }
    ]
    with pytest.raises(ValueError, match="research artifacts cannot be changed"):
        expected_blobs(manifest)


def test_duplicate_authorized_changes_are_rejected() -> None:
    manifest = _manifest()
    manifest["authorized_changes"] = [manifest["authorized_changes"][0]] * 2
    with pytest.raises(ValueError, match="more than one authorized change"):
        expected_blobs(manifest)
