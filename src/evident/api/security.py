from __future__ import annotations

import hashlib
import ipaddress
import logging
import os
import re
import stat
import threading
import time
from collections import deque
from pathlib import Path
from secrets import compare_digest
from typing import Literal

from fastapi import HTTPException, Request, status

from evident.config import Settings
from evident.exceptions import ConfigurationError

logger = logging.getLogger("evident.api.security")

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]", ""}
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def is_loopback(host: str) -> bool:
    normalized = host.strip().lower()
    if normalized in _LOOPBACK_HOSTS:
        return True
    return normalized.startswith("127.")


def key_digest(key: str) -> str:
    """SHA-256 hex digest of an API key (the only form in which keys are identified)."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def extract_api_key(request: Request) -> str | None:
    """Return the presented API key from ``X-API-Key`` or ``Authorization: Bearer``."""
    header_key = request.headers.get("x-api-key")
    if header_key:
        return header_key.strip()
    authorization = request.headers.get("authorization")
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


SecretFileKind = Literal["api_key_file", "tls_key"]
_SECRET_FILE_LABELS: dict[str, str] = {"api_key_file": "API key file", "tls_key": "TLS key file"}


def secret_file_problem(
    mode: int, owner_uid: int, service_uid: int, kind: SecretFileKind
) -> str | None:
    """POSIX ownership and mode rules for secret files (pure, so it is testable on any OS).

    - The owner must be the service user or root (container secrets are often root-owned).
    - Neither file may be writable by group or others: write access to the key-digest file
      means adding keys; to the TLS key means replacing it.
    - The TLS private key must not be readable by others. Group read is allowed for the
      common ``root:ssl-cert 0640`` layout.
    """
    label = _SECRET_FILE_LABELS[kind]
    if owner_uid not in {service_uid, 0}:
        return f"{label} is not owned by the service user or root"
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        return f"{label} is writable by group or others"
    if kind == "tls_key" and mode & stat.S_IROTH:
        return f"{label} is readable by others"
    return None


def check_secret_file(path: Path | str, kind: SecretFileKind) -> None:
    """Refuse a secret file with unsafe POSIX ownership or mode.

    Not applicable on Windows, where ``st_mode`` does not reflect ACLs; Windows ACLs are not
    checked (documented limitation). Messages never include the path or the content.
    """
    if os.name != "posix":
        return
    try:
        info = Path(path).stat()
    except OSError as exc:
        raise ConfigurationError(f"{_SECRET_FILE_LABELS[kind]} is not readable") from exc
    problem = secret_file_problem(info.st_mode, info.st_uid, os.geteuid(), kind)
    if problem is not None:
        raise ConfigurationError(f"{problem} (production refuses it)")


def load_key_file(path: Path, *, check_permissions: bool = False) -> frozenset[str]:
    """Parse a key-digest file: one SHA-256 hex digest per line, ``#`` comments allowed.

    With ``check_permissions`` (production) the file's POSIX ownership and mode are checked
    first, on every read. Errors never include file content, because a mistaken entry
    could be a plaintext key.
    """
    if check_permissions:
        check_secret_file(path, "api_key_file")
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigurationError("API key file is not readable") from exc
    digests: set[str] = set()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip().lower()
        if not line:
            continue
        if _SHA256_HEX.fullmatch(line) is None:
            raise ConfigurationError(
                f"API key file line {number} is not a SHA-256 hex digest "
                "(store digests, never plaintext keys)"
            )
        digests.add(line)
    return frozenset(digests)


class APIKeyAuthenticator:
    """Constant-time API-key verification.

    Keys can be given in plaintext (``keys``), as SHA-256 digests (``digests``) or in a
    digest file (``keys_file``) that is re-read when it changes, which supports rotation
    and revocation without a restart. If a configured key file later becomes unreadable
    or invalid, its keys are rejected (fail-closed) until it is fixed.

    When nothing is configured the authenticator is disabled and every request is
    allowed. This preserves the historical loopback-only, no-auth development behaviour.
    """

    def __init__(
        self,
        keys: list[str] | None = None,
        min_length: int = 8,
        *,
        digests: list[str] | None = None,
        keys_file: Path | str | None = None,
        reload_seconds: float = 2.0,
        check_file_permissions: bool = False,
    ) -> None:
        self._check_file_permissions = check_file_permissions
        self._keys = [key for key in (keys or []) if key]
        self._min_length = min_length
        self._static_digests = frozenset(d.strip().lower() for d in (digests or []) if d.strip())
        self._keys_file = Path(keys_file) if keys_file else None
        self._reload_seconds = reload_seconds
        self._file_digests: frozenset[str] = frozenset()
        self._file_ok = True
        self._last_check = 0.0
        self._lock = threading.Lock()
        self._validate()
        if self._keys_file is not None:
            self._file_digests = load_key_file(
                self._keys_file, check_permissions=self._check_file_permissions
            )
            self._last_check = time.monotonic()

    def _validate(self) -> None:
        for key in self._keys:
            if len(key) < self._min_length:
                raise ConfigurationError(
                    f"API key is too short (min {self._min_length} characters)"
                )
            if len(set(key)) == 1:
                raise ConfigurationError("API key is too weak (single repeated character)")
        for digest in self._static_digests:
            if _SHA256_HEX.fullmatch(digest) is None:
                raise ConfigurationError("API key digest is not a SHA-256 hex digest")

    def _maybe_reload(self) -> frozenset[str]:
        """Re-read the key file at most once per ``reload_seconds``.

        The file is re-parsed rather than checked by modification time, so a same-size
        replacement within the filesystem's timestamp resolution is never missed.
        """
        if self._keys_file is None:
            return frozenset()
        with self._lock:
            now = time.monotonic()
            if now - self._last_check < self._reload_seconds:
                return self._file_digests
            self._last_check = now
            try:
                digests = load_key_file(
                    self._keys_file, check_permissions=self._check_file_permissions
                )
            except ConfigurationError:
                if self._file_ok:
                    logger.error("API key file unreadable or invalid; file keys rejected")
                self._file_ok = False
                self._file_digests = frozenset()
                return self._file_digests
            if digests != self._file_digests or not self._file_ok:
                logger.info("API key file reloaded (%d key(s))", len(digests))
            self._file_ok = True
            self._file_digests = digests
            return self._file_digests

    @property
    def enabled(self) -> bool:
        return bool(self._keys or self._static_digests or self._keys_file is not None)

    def authenticate(self, presented: str | None) -> bool:
        if not self.enabled:
            return True
        if not presented:
            return False
        digest = key_digest(presented)
        file_digests = self._maybe_reload()
        matched = False
        # Evaluate every candidate so the time taken does not depend on which one matched.
        for key in self._keys:
            matched |= compare_digest(presented.encode("utf-8"), key.encode("utf-8"))
        for candidate in self._static_digests | file_digests:
            matched |= compare_digest(digest, candidate)
        return matched


class SlidingWindowRateLimiter:
    """Thread-safe, memory-bounded per-identity sliding-window limiter.

    ``limit <= 0`` disables limiting. ``window_seconds`` is the window width.
    ``max_identities`` bounds the number of tracked identities; expired then
    oldest entries are evicted. This is a **single-process** limiter (see docs).
    """

    def __init__(self, limit: int, window_seconds: int = 60, max_identities: int = 10_000) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_identities = max_identities
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.limit > 0

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        for identity in list(self._hits.keys()):
            hits = self._hits[identity]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if not hits:
                del self._hits[identity]

    def allow(self, identity: str) -> bool:
        if not self.enabled:
            return True
        now = time.monotonic()
        with self._lock:
            if identity not in self._hits:
                if len(self._hits) >= self.max_identities:
                    self._prune(now)
                if len(self._hits) >= self.max_identities:
                    oldest = next(iter(self._hits))
                    del self._hits[oldest]
            hits = self._hits.setdefault(identity, deque())
            cutoff = now - self.window_seconds
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def exceeded(self, identity: str) -> bool:
        """True when ``identity`` has used its whole window, without recording a hit."""
        if not self.enabled:
            return False
        now = time.monotonic()
        with self._lock:
            hits = self._hits.get(identity)
            if not hits:
                return False
            cutoff = now - self.window_seconds
            while hits and hits[0] <= cutoff:
                hits.popleft()
            return len(hits) >= self.limit

    def retry_after(self, identity: str) -> int:
        with self._lock:
            hits = self._hits.get(identity)
            if not hits:
                return self.window_seconds
            elapsed = time.monotonic() - hits[0]
            return max(1, self.window_seconds - int(elapsed))


_MAX_FORWARDED_BYTES = 2_048
_MAX_FORWARDED_HOPS = 20
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


def parse_networks(entries: list[str]) -> tuple[IPNetwork, ...]:
    return tuple(ipaddress.ip_network(entry, strict=False) for entry in entries)


def _parse_ip(text: str) -> IPAddress | None:
    candidate = text.strip()
    if candidate.startswith("[") and "]" in candidate:  # "[v6]" or "[v6]:port"
        candidate = candidate[1 : candidate.index("]")]
    elif candidate.count(":") == 1:  # "v4:port"
        candidate = candidate.split(":", 1)[0]
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _is_trusted(address: IPAddress | None, networks: tuple[IPNetwork, ...]) -> bool:
    return address is not None and any(address in network for network in networks)


def resolve_client_ip(
    peer: str | None, forwarded_for: list[str], networks: tuple[IPNetwork, ...]
) -> str:
    """Resolve the real client address.

    ``X-Forwarded-For`` is used **only** when the TCP peer is one of the configured
    trusted proxies. The header is then read right to left, skipping trusted proxies; the
    first untrusted, valid address is the client. Anything unexpected (no or several
    headers, oversized header, too many hops, a malformed entry, only trusted hops) falls
    back to the peer address: never spoofable, at worst coarse.
    ``Forwarded`` and ``X-Real-IP`` are never used.
    """
    peer_ip = _parse_ip(peer) if peer else None
    peer_label = str(peer_ip) if peer_ip is not None else (peer or "unknown")
    if not networks or not _is_trusted(peer_ip, networks):
        return peer_label
    if len(forwarded_for) != 1:
        return peer_label
    header = forwarded_for[0]
    if len(header.encode("utf-8", "replace")) > _MAX_FORWARDED_BYTES:
        return peer_label
    hops = header.split(",")
    if len(hops) > _MAX_FORWARDED_HOPS:
        return peer_label
    for hop in reversed(hops):
        address = _parse_ip(hop)
        if address is None:
            return peer_label
        if _is_trusted(address, networks):
            continue
        return str(address)
    return peer_label


def client_address(request: Request) -> str:
    """Client address used for throttling and logs (see ``resolve_client_ip``)."""
    networks: tuple[IPNetwork, ...] = getattr(request.app.state, "trusted_proxy_networks", ())
    peer = request.client.host if request.client else None
    resolved = resolve_client_ip(peer, request.headers.getlist("x-forwarded-for"), networks)
    return f"ip:{resolved}"


def client_identity(request: Request) -> str:
    """Rate-limit identity: digest of the API key, else client address.

    A key is used only when authentication is enabled (so it has already been verified);
    otherwise rotating made-up keys would evade the per-address limit. The raw key is
    never used as an identity, so it is not retained in limiter memory.
    """
    authenticator: APIKeyAuthenticator | None = getattr(
        request.app.state, "api_authenticator", None
    )
    key = extract_api_key(request)
    if key and authenticator is not None and authenticator.enabled:
        return "key:" + key_digest(key)
    return client_address(request)


def principal_identity(request: Request) -> str:
    """Stable, non-reversible identity for job ownership.

    Returns ``local`` for unauthenticated development (auth disabled) and a
    SHA-256 digest of the presented key otherwise. The raw key is never stored.
    """
    authenticator: APIKeyAuthenticator = request.app.state.api_authenticator
    if not authenticator.enabled:
        return "local"
    key = extract_api_key(request)
    if not key:
        return "local"
    return "key:" + key_digest(key)


def require_api_key(request: Request) -> None:
    """FastAPI dependency enforcing API-key auth when configured.

    Failed attempts are counted per client address; once the limit is reached further
    attempts from that address get 429 without the key being checked.
    """
    authenticator: APIKeyAuthenticator = request.app.state.api_authenticator
    if not authenticator.enabled:
        return
    failures: SlidingWindowRateLimiter | None = getattr(
        request.app.state, "auth_failure_limiter", None
    )
    address = client_address(request)
    if failures is not None and failures.exceeded(address):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="too many failed authentication attempts",
            headers={"Retry-After": str(failures.retry_after(address))},
        )
    if not authenticator.authenticate(extract_api_key(request)):
        if failures is not None:
            failures.allow(address)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )


def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing the per-identity request rate limit."""
    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
    identity = client_identity(request)
    if not limiter.allow(identity):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="rate limit exceeded",
            headers={"Retry-After": str(limiter.retry_after(identity))},
        )


def auth_configured(settings: Settings) -> bool:
    return bool(settings.api_keys or settings.api_key_sha256 or settings.api_keys_file)


def tls_configured(settings: Settings) -> bool:
    return settings.tls_certfile is not None or settings.tls_terminated_by_proxy


def build_authenticator(settings: Settings) -> APIKeyAuthenticator:
    return APIKeyAuthenticator(
        list(settings.api_keys),
        settings.api_key_min_length,
        digests=list(settings.api_key_sha256),
        keys_file=settings.api_keys_file,
        reload_seconds=settings.api_keys_file_reload_seconds,
        check_file_permissions=settings.env == "production",
    )


def validate_security_config(settings: Settings) -> None:
    """Fail fast on unsafe or invalid security configurations."""
    for key in settings.api_keys:
        if len(key) < settings.api_key_min_length:
            raise ConfigurationError(
                f"API key is too short (min {settings.api_key_min_length} characters)"
            )
        if len(set(key)) == 1:
            raise ConfigurationError("API key is too weak (single repeated character)")
    production = settings.env == "production"
    if settings.api_keys_file is not None:
        load_key_file(settings.api_keys_file, check_permissions=production)
    for label, path in (("certificate", settings.tls_certfile), ("key", settings.tls_keyfile)):
        if path is not None and not Path(path).is_file():
            raise ConfigurationError(f"TLS {label} file not found")
    if production and settings.tls_keyfile is not None:
        check_secret_file(settings.tls_keyfile, "tls_key")
    if not is_loopback(settings.api_host) and not auth_configured(settings):
        raise ConfigurationError(
            "refusing to bind to a non-loopback interface "
            f"'{settings.api_host}' without API authentication configured"
        )
    if settings.api_workers > 1:
        # The setting was never passed to the server (it was inert). Jobs, rate limits,
        # failed-auth counters and the tool worker pool are all per-process and in memory,
        # so several processes would silently split that state. Refuse rather than mislead.
        raise ConfigurationError(
            "EVIDENT_API_WORKERS > 1 is not supported: jobs, rate limits and tool workers "
            "are per-process and in memory; run a single API process"
        )
    if production:
        if not auth_configured(settings):
            raise ConfigurationError(
                "production requires API authentication (EVIDENT_API_KEY_SHA256 or "
                "EVIDENT_API_KEYS_FILE)"
            )
        if settings.api_keys:
            raise ConfigurationError(
                "production refuses plaintext EVIDENT_API_KEYS: store SHA-256 digests in "
                "EVIDENT_API_KEY_SHA256 or EVIDENT_API_KEYS_FILE "
                "(python -m evident.api.keys digest)"
            )
        if not tls_configured(settings):
            raise ConfigurationError(
                "production requires TLS: set EVIDENT_TLS_CERTFILE and EVIDENT_TLS_KEYFILE, "
                "or EVIDENT_TLS_TERMINATED_BY_PROXY=true behind a TLS-terminating proxy"
            )
        if settings.tls_terminated_by_proxy and not settings.trusted_proxies:
            raise ConfigurationError(
                "production behind a TLS-terminating proxy requires EVIDENT_TRUSTED_PROXIES, "
                "otherwise every client shares the proxy's address for throttling"
            )
        if settings.rate_limit_per_minute <= 0:
            raise ConfigurationError("production requires EVIDENT_RATE_LIMIT_PER_MINUTE > 0")
        if settings.auth_failure_limit_per_minute <= 0:
            raise ConfigurationError(
                "production requires EVIDENT_AUTH_FAILURE_LIMIT_PER_MINUTE > 0"
            )
        if settings.tool_isolation != "process":
            raise ConfigurationError(
                "production requires EVIDENT_TOOL_ISOLATION=process (thread mode cannot "
                "terminate a hung tool call)"
            )
        if settings.backend == "llama":
            # llama-cpp-python hard-depends on diskcache, which has an open advisory with
            # no fixed release (PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v).
            raise ConfigurationError(
                "the llama backend is not permitted in production: its dependency diskcache "
                "has an unresolved advisory (PYSEC-2026-2447); see docs/production"
            )
        if settings.backend == "fixture":
            raise ConfigurationError(
                "the fixture backend is not permitted in production: it returns canned test "
                "responses, not model output"
            )
