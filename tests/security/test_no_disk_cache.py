"""Regression guard for PYSEC-2026-2447 / CVE-2025-69872 (diskcache 5.6.3).

``diskcache`` (pulled in transitively by llama-cpp-python) unpickles stored
values, so a process that reads a diskcache store can execute code planted by
anyone able to write to the cache directory. EVIDENT's policy is that no prompt
cache, and in particular no disk-backed cache, is ever attached or created.
These tests fail if that policy is broken in source, in the llama backend, or
at runtime through the API.
"""

from __future__ import annotations

import ast
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.config import Settings
from evident.exceptions import GenerationError
from evident.inference.backends import FixtureBackend, LlamaCppBackend

ROOT = Path(__file__).resolve().parents[2]
SCANNED_DIRS = ("src", "scripts")


# --- 1. Static policy: no code may use diskcache or attach a llama prompt cache ---------


def _violations(source: str, filename: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source, filename=filename)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == "diskcache" or alias.name == "llama_cpp.server":
                    found.append(f"{filename}:{node.lineno} import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.split(".")[0] == "diskcache" or module.startswith("llama_cpp.server"):
                found.append(f"{filename}:{node.lineno} from {module} import ...")
            for alias in node.names:
                if alias.name in {"LlamaDiskCache", "LlamaRAMCache", "LlamaCache"}:
                    found.append(f"{filename}:{node.lineno} imports {alias.name}")
        elif (isinstance(node, ast.Attribute) and node.attr == "LlamaDiskCache") or (
            isinstance(node, ast.Name) and node.id == "LlamaDiskCache"
        ):
            found.append(f"{filename}:{node.lineno} uses LlamaDiskCache")
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name == "set_cache":
                clears = (
                    len(node.args) == 1
                    and not node.keywords
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value is None
                )
                if not clears:
                    found.append(f"{filename}:{node.lineno} set_cache(...) with a cache")
    return found


def test_scanner_detects_forbidden_patterns() -> None:
    """The scanner itself must not be vacuous."""
    bad = (
        "import diskcache\n"
        "from diskcache import Cache\n"
        "from llama_cpp import LlamaDiskCache\n"
        "import llama_cpp.server\n"
        "llm.set_cache(llama_cpp.LlamaDiskCache())\n"
        "llm.set_cache(cache=None)\n"
    )
    assert len(_violations(bad, "bad.py")) >= 6
    assert _violations("llm.set_cache(None)\n", "ok.py") == []


def test_project_source_never_uses_disk_cache() -> None:
    files = sorted(p for d in SCANNED_DIRS for p in (ROOT / d).rglob("*.py"))
    assert files, "no source files scanned"
    violations = [
        v
        for path in files
        for v in _violations(path.read_text(encoding="utf-8"), str(path.relative_to(ROOT)))
    ]
    assert violations == []


# --- 2. Backend guard: LlamaCppBackend clears and verifies the prompt cache ---------------


class _FakeLlama:
    """Stand-in for llama_cpp.Llama; records cache handling, loads no model."""

    instances: list[_FakeLlama] = []
    initial_cache: Any = None
    honour_set_cache = True

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.cache = type(self).initial_cache
        self.set_cache_calls: list[Any] = []
        self.closed = False
        type(self).instances.append(self)

    def set_cache(self, cache: Any) -> None:
        self.set_cache_calls.append(cache)
        if type(self).honour_set_cache:
            self.cache = cache

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def fake_llama(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[type[_FakeLlama], Path]:
    fake_cls = type("FakeLlama", (_FakeLlama,), {"instances": []})
    module = types.ModuleType("llama_cpp")
    module.Llama = fake_cls  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "llama_cpp", module)
    model = tmp_path / "model.gguf"
    model.write_bytes(b"not a real model")
    return fake_cls, model


def test_llama_backend_attaches_no_prompt_cache(fake_llama: tuple[type[_FakeLlama], Path]) -> None:
    fake_cls, model = fake_llama
    LlamaCppBackend(model_path=model, model_name="fake")
    (llm,) = fake_cls.instances
    assert "cache" not in llm.kwargs
    assert llm.set_cache_calls == [None]
    assert llm.cache is None
    assert llm.closed is False


def test_llama_backend_clears_a_preexisting_cache(
    fake_llama: tuple[type[_FakeLlama], Path],
) -> None:
    fake_cls, model = fake_llama
    fake_cls.initial_cache = object()
    LlamaCppBackend(model_path=model, model_name="fake")
    (llm,) = fake_cls.instances
    assert llm.set_cache_calls == [None]
    assert llm.cache is None


def test_llama_backend_fails_closed_if_cache_cannot_be_cleared(
    fake_llama: tuple[type[_FakeLlama], Path],
) -> None:
    fake_cls, model = fake_llama
    fake_cls.initial_cache = object()
    fake_cls.honour_set_cache = False
    with pytest.raises(GenerationError, match="prompt cache is attached"):
        LlamaCppBackend(model_path=model, model_name="fake")
    (llm,) = fake_cls.instances
    assert llm.closed is True


# --- 3/4. Runtime: no diskcache store is created and no cache files appear ----------------


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        trace_store_dir=tmp_path / "traces",
        dataset_dir=ROOT / "data" / "synthetic",
        backend="fixture",
        api_host="127.0.0.1",
        api_keys=[],
        api_key_min_length=8,
        rate_limit_per_minute=600,
    )


def test_no_diskcache_store_is_created_at_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_llama: tuple[type[_FakeLlama], Path],
) -> None:
    diskcache = pytest.importorskip("diskcache")
    attempts: list[Any] = []

    def _forbidden(self: Any, *args: Any, **kwargs: Any) -> None:
        attempts.append((args, kwargs))
        raise AssertionError("diskcache.Cache must never be instantiated")

    monkeypatch.setattr(diskcache.Cache, "__init__", _forbidden)
    monkeypatch.chdir(tmp_path)

    _, model = fake_llama
    LlamaCppBackend(model_path=model, model_name="fake")

    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        for path in ("/investigate", "/v1/investigate"):
            response = client.post(
                path, json={"scenario_id": "sec-credential-task", "arm": "structured"}
            )
            assert response.status_code == 200, response.text
        response = client.post("/v1/investigate_query", json={"scenario_id": "sec-credential-task"})
        assert response.status_code == 200, response.text

    assert attempts == []
    assert not (tmp_path / ".cache" / "llama_cache").exists()
    assert list(tmp_path.rglob("cache.db")) == []
