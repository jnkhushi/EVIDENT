from __future__ import annotations

import ipaddress
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


class Settings(BaseSettings):
    # hide_input_in_errors: a rejected value (for example a malformed EVIDENT_API_KEYS) must
    # never be echoed into startup errors or logs, because it may contain a secret.
    model_config = SettingsConfigDict(
        env_prefix="EVIDENT_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    # Deployment profile. ``production`` turns on fail-closed security requirements
    # (see ``evident.api.security.validate_security_config``); unknown values are rejected.
    env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    db_path: Path = Path("var/evident.duckdb")
    dataset_dir: Path = Path("data/synthetic")
    results_dir: Path = Path("experiments/results")
    max_repairs: int = Field(default=2, ge=0, le=5)
    backend: str = "fixture"
    model_path: Path = Path("models/qwen2.5-0.5b-instruct-q4_k_m.gguf")
    model_name: str = "Qwen2.5-0.5B-Instruct-Q4_K_M"
    n_ctx: int = Field(default=4096, ge=512, le=32768)
    threads: int = Field(default=4, ge=1, le=64)
    max_tokens: int = Field(default=768, ge=32, le=8192)
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:0.5b"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    # --- API security (Stage 1 / 1.1) ---
    # Empty list => authentication disabled (backward-compatible loopback default).
    # Configure via EVIDENT_API_KEYS as a JSON list or comma-separated string.
    # The ``| str`` lets a raw non-JSON environment value reach ``_split_api_keys``
    # (pydantic-settings would otherwise try to JSON-decode it and fail at startup);
    # the validator always returns a list, so the value is a ``list[str]`` at runtime.
    api_keys: list[str] | str = Field(default_factory=list)
    # SHA-256 hex digests of accepted keys (same list formats as EVIDENT_API_KEYS), so that
    # plaintext keys need not be stored in configuration.
    api_key_sha256: list[str] | str = Field(default_factory=list)
    # Optional file of SHA-256 key digests, one per line ('#' comments allowed). It is
    # re-read when it changes, so keys can be rotated or revoked without a restart.
    api_keys_file: Path | None = None
    api_keys_file_reload_seconds: float = Field(default=2.0, ge=0.0, le=3_600.0)
    api_key_min_length: int = Field(default=8, ge=8, le=128)
    # Failed authentication attempts allowed per client address per 60 s (0 disables).
    auth_failure_limit_per_minute: int = Field(default=10, ge=0, le=100_000)
    # --- Transport security ---
    # Serve HTTPS directly (both required together) ...
    tls_certfile: Path | None = None
    tls_keyfile: Path | None = None
    # ... or declare that TLS is terminated by a reverse proxy in front of the API.
    tls_terminated_by_proxy: bool = False
    # Reverse proxies whose X-Forwarded-For header is trusted (IP addresses or CIDR ranges,
    # same list formats as EVIDENT_API_KEYS). Empty => forwarded headers are never used.
    trusted_proxies: list[str] | str = Field(default_factory=list)
    # Interactive API docs (/docs, /redoc, /openapi.json). None => on in development and
    # test, off in production.
    api_docs_enabled: bool | None = None
    # 0 disables rate limiting; otherwise requests per key per 60s window.
    rate_limit_per_minute: int = Field(default=0, ge=0, le=100_000)
    rate_limit_max_identities: int = Field(default=10_000, ge=100, le=1_000_000)
    # Number of uvicorn workers; >1 with rate limiting enabled is rejected (in-memory limiter).
    api_workers: int = Field(default=1, ge=1, le=64)
    # Maximum accepted request body size in bytes (abuse protection).
    max_request_bytes: int = Field(default=65_536, ge=1_024, le=10_000_000)
    # --- Bounded async job execution (Stage 1.1) ---
    job_max_concurrent: int = Field(default=4, ge=1, le=64)
    job_queue_limit: int = Field(default=16, ge=0, le=1_000)
    job_timeout_seconds: int = Field(default=300, ge=1, le=86_400)
    job_result_max_bytes: int = Field(default=1_000_000, ge=1_024, le=100_000_000)
    job_ttl_seconds: int = Field(default=3_600, ge=60, le=604_800)
    # --- Tool runtime (Stage 2) ---
    tool_timeout_seconds: float = Field(default=30.0, gt=0.0, le=3_600.0)
    tool_max_concurrent: int = Field(default=4, ge=1, le=64)
    tool_queue_limit: int = Field(default=16, ge=0, le=1_000)
    tool_max_attempts: int = Field(default=3, ge=1, le=10)
    tool_retry_backoff_seconds: float = Field(default=0.2, ge=0.0, le=60.0)
    tool_retry_max_backoff_seconds: float = Field(default=5.0, ge=0.0, le=300.0)
    tool_input_max_bytes: int = Field(default=65_536, ge=1_024, le=10_000_000)
    tool_output_max_bytes: int = Field(default=1_000_000, ge=1_024, le=100_000_000)
    tool_interrupt_grace_seconds: float = Field(default=0.5, ge=0.0, le=30.0)
    tool_shutdown_timeout_seconds: float = Field(default=5.0, gt=0.0, le=300.0)
    # --- Tool isolation (Phase 2) ---
    # "process": each tool call runs in a supervised worker process that is terminated on
    # timeout or cancellation. "thread": in-process, cooperative only (no termination).
    tool_isolation: Literal["process", "thread"] = "process"
    tool_kill_grace_seconds: float = Field(default=1.0, ge=0.0, le=30.0)
    tool_worker_memory_mb: int = Field(default=1_024, ge=128, le=65_536)
    tool_worker_duckdb_memory_mb: int = Field(default=256, ge=32, le=65_536)
    tool_worker_duckdb_threads: int = Field(default=1, ge=1, le=64)
    tool_worker_startup_timeout_seconds: float = Field(default=30.0, gt=0.0, le=300.0)
    # Worker processes kept started ahead of time and replaced in the background after a
    # kill, so a request does not pay a worker's start-up time. 0 disables the warm spare.
    tool_worker_min_idle: int = Field(default=1, ge=0, le=64)
    # Stop worker processes that have been idle this long (never below min_idle), so memory is
    # only held while tools are in use. 0 keeps idle workers until shutdown.
    tool_worker_idle_timeout_seconds: float = Field(default=0.0, ge=0.0, le=86_400.0)
    event_recorder_max_events: int = Field(default=256, ge=1, le=10_000)
    execution_deadline_seconds: float = Field(default=300.0, gt=0.0, le=86_400.0)
    # --- Inference reliability (Stage 4.2) ---
    inference_max_attempts: int = Field(default=3, ge=1, le=10)
    inference_retry_backoff_seconds: float = Field(default=0.2, ge=0.0, le=60.0)
    inference_retry_max_backoff_seconds: float = Field(default=5.0, ge=0.0, le=300.0)
    inference_max_concurrent: int = Field(default=4, ge=1, le=64)
    # --- Observability (Stage 3) ---
    trace_enabled: bool = True
    trace_store_dir: Path = Path("var/traces")
    trace_retention_files: int = Field(default=1_000, ge=1, le=100_000)
    trace_retention_seconds: int = Field(default=604_800, ge=60, le=31_536_000)
    trace_max_file_bytes: int = Field(default=1_000_000, ge=1_024, le=100_000_000)
    trace_response_max_bytes: int = Field(default=1_000_000, ge=1_024, le=100_000_000)

    @model_validator(mode="after")
    def _check_timeout_hierarchy(self) -> Settings:
        if self.tool_timeout_seconds > self.execution_deadline_seconds:
            raise ValueError("tool_timeout_seconds must be <= execution_deadline_seconds")
        if self.execution_deadline_seconds > self.job_timeout_seconds:
            raise ValueError("execution_deadline_seconds must be <= job_timeout_seconds")
        if self.tool_worker_min_idle > self.tool_max_concurrent:
            raise ValueError("tool_worker_min_idle must be <= tool_max_concurrent")
        if self.inference_retry_max_backoff_seconds < self.inference_retry_backoff_seconds:
            raise ValueError("inference_retry_max_backoff_seconds must be >= backoff")
        return self

    @field_validator("trusted_proxies", mode="after")
    @classmethod
    def _check_proxies(cls, value: list[str] | str) -> list[str]:
        entries = [value] if isinstance(value, str) else list(value)
        normalized: list[str] = []
        for entry in (item.strip() for item in entries):
            if not entry:
                continue
            try:
                network = ipaddress.ip_network(entry, strict=False)
            except ValueError as exc:
                raise ValueError(
                    "EVIDENT_TRUSTED_PROXIES entries must be IP addresses or CIDR ranges"
                ) from exc
            if network.prefixlen == 0:
                raise ValueError("EVIDENT_TRUSTED_PROXIES must not trust every address")
            normalized.append(str(network))
        return normalized

    @field_validator("api_keys", "api_key_sha256", "trusted_proxies", mode="before")
    @classmethod
    def _split_api_keys(cls, value: object, info: ValidationInfo) -> object:
        name = f"EVIDENT_{(info.field_name or 'api_keys').upper()}"
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                try:
                    decoded = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{name} is not a valid JSON list") from exc
                if not isinstance(decoded, list) or not all(isinstance(k, str) for k in decoded):
                    raise ValueError(f"{name} JSON must be a list of strings")
                return [k.strip() for k in decoded if k.strip()]
            return [item.strip() for item in text.split(",") if item.strip()]
        return value

    @field_validator("api_key_sha256", mode="after")
    @classmethod
    def _check_digests(cls, value: list[str] | str) -> list[str]:
        digests = [value] if isinstance(value, str) else list(value)
        normalized = [digest.strip().lower() for digest in digests if digest.strip()]
        for digest in normalized:
            if _SHA256_HEX.fullmatch(digest) is None:
                raise ValueError("EVIDENT_API_KEY_SHA256 entries must be 64-character hex digests")
        return normalized

    @model_validator(mode="after")
    def _check_worker_memory(self) -> Settings:
        if self.tool_worker_duckdb_memory_mb >= self.tool_worker_memory_mb:
            raise ValueError("tool_worker_duckdb_memory_mb must be < tool_worker_memory_mb")
        return self

    @model_validator(mode="after")
    def _check_tls_pair(self) -> Settings:
        if (self.tls_certfile is None) != (self.tls_keyfile is None):
            raise ValueError("tls_certfile and tls_keyfile must be set together")
        return self

    @property
    def docs_enabled(self) -> bool:
        if self.api_docs_enabled is not None:
            return self.api_docs_enabled
        return self.env != "production"


def load_settings() -> Settings:
    return Settings()
