"""`diskcache` (CVE-2025-69872, no fixed release) must stay out of the runtime dependency set.

`llama-cpp-python` imports `diskcache` unconditionally (`llama_cpp/llama_cache.py`), so it cannot
be removed while the optional `llama` extra exists. These tests read the committed `uv.lock`, so
they fail if a dependency change ever pulls `diskcache` into the base install, which is what the
hosted lab and `uv sync` without extras install. They do not make the advisory go away: any
install with the `llama` extra still contains it.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VULNERABLE = "diskcache"


def _lock() -> dict[str, dict]:
    data = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    return {package["name"]: package for package in data["package"]}


def _closure(packages: dict[str, dict], roots: list[str]) -> set[str]:
    # Markers are ignored on purpose: a dependency counts if it can be installed on any platform.
    seen: set[str] = set()
    todo = list(roots)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo.extend(dep["name"] for dep in packages[name].get("dependencies", []))
    return seen


def _extra(packages: dict[str, dict], extra: str) -> list[str]:
    return [dep["name"] for dep in packages["evident"]["optional-dependencies"][extra]]


def test_runtime_dependency_set_excludes_diskcache() -> None:
    packages = _lock()
    runtime = _closure(packages, [dep["name"] for dep in packages["evident"]["dependencies"]])
    assert VULNERABLE not in runtime
    for extra in ("dev", "models"):
        assert VULNERABLE not in _closure(packages, _extra(packages, extra)), extra


def test_diskcache_is_reachable_only_through_llama_cpp_python() -> None:
    packages = _lock()
    dependents = sorted(
        name
        for name, package in packages.items()
        if any(dep["name"] == VULNERABLE for dep in package.get("dependencies", []))
    )
    assert dependents == ["llama-cpp-python"]
    assert _extra(packages, "llama") == ["llama-cpp-python"]
