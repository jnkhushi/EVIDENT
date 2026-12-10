"""Access-code gate for a public lab deployment.

Streamlit has no built-in user authentication. In public mode every page sits behind an access
code that the operator shares with the people who should use the lab (for example in a CV or an
application). Only a salted PBKDF2-SHA256 hash of the code is configured on the server, through
the ``EVIDENT_LAB_ACCESS_CODE_HASH`` environment variable or the platform's secret store; the
code itself is never stored, logged, or placed in a URL.

* Fail closed: public mode without a valid configured hash shows no lab page at all.
* Comparison uses ``hmac.compare_digest``.
* Attempts are throttled so the code cannot be guessed at speed, without letting one visitor
  lock everyone else out (see ``AttemptThrottle``):

  - per browser session: after ``SESSION_FAILURES`` wrong codes the session waits
    ``LOCKOUT_SECONDS``, doubling on each further lockout up to ``MAX_LOCKOUT_SECONDS``;
  - globally, every verification needs a token from one of two buckets: a session's *first*
    attempt draws on the first-attempt bucket, later attempts on the retry bucket. Someone
    repeating wrong codes drains only the retry bucket (and is locked out quickly), so new
    visitors still get in. Both buckets refill continuously, so there is no long global
    blackout. Together they bound guessing to ``FIRST_BURST + RETRY_BURST`` attempts at once
    and about 6 per minute sustained, the same rate as the earlier fixed global window.

  A script that opens a new session for every guess can still use up the first-attempt bucket
  and delay other visitors while it keeps going; it cannot guess faster than the bound above.
  Streamlit gives the app no trustworthy client address (it may be the platform's proxy and
  is documented as spoofable), so the throttle does not key on one.
* An unlocked session expires after ``SESSION_TTL_SECONDS``.

Open demo: an operator who wants visitors to explore without a code sets
``EVIDENT_LAB_ACCESS=open`` (environment or platform secret store). Only that exact value (case
and surrounding whitespace ignored) skips the gate; anything else, including a typo or a secret
store that cannot be read, keeps it. Skipping the gate changes nothing else: public mode, curated
SQL, the loopback API with its in-memory key, the fixture backend, the per-session and global
budgets and run-ID isolation all depend on public mode, not on the gate.

Generate a hash locally (the code is read without echo, never from the command line)::

    python -m evident.lab.gate
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import os
import secrets
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

ENV_NAME = "EVIDENT_LAB_ACCESS_CODE_HASH"
ACCESS_ENV_NAME = "EVIDENT_LAB_ACCESS"
ACCESS_CODE, ACCESS_OPEN = "code", "open"
SCHEME = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 600_000
MIN_ITERATIONS = 200_000
MIN_CODE_LENGTH = 12
MAX_CODE_LENGTH = 256
SESSION_TTL_SECONDS = 8 * 3600
# Per-session: after this many failures, wait LOCKOUT_SECONDS (doubling per lockout, capped).
SESSION_FAILURES = 5
LOCKOUT_SECONDS = 60.0
MAX_LOCKOUT_SECONDS = 900.0
# Global token buckets: (burst, seconds per new token). 20 + 10 at once, 4 + 2 per minute.
FIRST_BURST, FIRST_INTERVAL_SECONDS = 20, 15.0
RETRY_BURST, RETRY_INTERVAL_SECONDS = 10, 30.0
MAX_TRACKED_SESSIONS = 10_000


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_access_code(
    code: str, *, iterations: int = DEFAULT_ITERATIONS, salt: bytes | None = None
) -> str:
    if not MIN_CODE_LENGTH <= len(code) <= MAX_CODE_LENGTH:
        raise ValueError(
            f"the access code must be {MIN_CODE_LENGTH} to {MAX_CODE_LENGTH} characters long"
        )
    if iterations < MIN_ITERATIONS:
        raise ValueError(f"iterations must be at least {MIN_ITERATIONS}")
    salt = salt if salt is not None else secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), salt, iterations)
    return f"{SCHEME}${iterations}${_b64(salt)}${_b64(derived)}"


@dataclass(frozen=True)
class ParsedHash:
    iterations: int
    salt: bytes
    derived: bytes


def parse_hash(encoded: str) -> ParsedHash | None:
    """Parse a configured hash; ``None`` for anything malformed or too weak."""
    parts = encoded.strip().split("$")
    if len(parts) != 4 or parts[0] != SCHEME:
        return None
    try:
        iterations = int(parts[1])
        salt, derived = _unb64(parts[2]), _unb64(parts[3])
    except (ValueError, TypeError):
        return None
    if iterations < MIN_ITERATIONS or len(salt) < 16 or len(derived) != 32:
        return None
    return ParsedHash(iterations, salt, derived)


def verify_access_code(code: str, encoded: str) -> bool:
    parsed = parse_hash(encoded)
    if parsed is None or not code or len(code) > MAX_CODE_LENGTH:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), parsed.salt, parsed.iterations)
    return hmac.compare_digest(candidate, parsed.derived)


def configured_hash(
    environ: Mapping[str, str] | None = None, secrets_source: Callable[[], Mapping] | None = None
) -> str | None:
    """The hash from the environment, else from Streamlit secrets; ``None`` when invalid."""
    env = os.environ if environ is None else environ
    value = env.get(ENV_NAME, "").strip()
    if not value and secrets_source is not None:
        try:
            raw = secrets_source().get(ENV_NAME, "")
        except Exception:  # noqa: BLE001 - no secrets file configured is a normal state
            raw = ""
        value = str(raw).strip()
    return value if value and parse_hash(value) is not None else None


def access_mode(
    environ: Mapping[str, str] | None = None, secrets_source: Callable[[], Mapping] | None = None
) -> str:
    """``"open"`` only when ``EVIDENT_LAB_ACCESS`` is exactly ``open``; otherwise ``"code"``.

    The environment wins over the secret store, as for the hash. Fails closed: any other value,
    or a secret store that cannot be read, keeps the access-code gate."""
    env = os.environ if environ is None else environ
    value = env.get(ACCESS_ENV_NAME, "").strip()
    if not value and secrets_source is not None:
        try:
            raw = secrets_source().get(ACCESS_ENV_NAME, "")
        except Exception:  # noqa: BLE001 - no secrets file configured is a normal state
            raw = ""
        value = raw.strip() if isinstance(raw, str) else ""
    return ACCESS_OPEN if value.lower() == ACCESS_OPEN else ACCESS_CODE


@dataclass
class TokenBucket:
    """``burst`` tokens, refilled one per ``interval`` seconds. Caller serialises access."""

    burst: int
    interval: float
    tokens: float = -1.0
    updated: float = 0.0

    def take(self, now: float) -> float:
        """Take one token and return 0, or return the seconds until one is available."""
        if self.tokens < 0:
            self.tokens, self.updated = float(self.burst), now
        self.tokens = min(float(self.burst), self.tokens + (now - self.updated) / self.interval)
        self.updated = now
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return 0.0
        return (1.0 - self.tokens) * self.interval


@dataclass
class _SessionRecord:
    attempts: int = 0
    failures: int = 0
    lockouts: int = 0
    locked_until: float = 0.0
    last: float = 0.0


@dataclass(frozen=True)
class Admission:
    """Result of ``AttemptThrottle.admit``: ``wait`` is 0 when the attempt may be verified.
    ``reason`` is ``"session"`` (this session is locked out) or ``"busy"`` (global bucket)."""

    wait: float
    reason: str = ""


@dataclass
class AttemptThrottle:
    """Per-session escalating lockout plus two global token buckets. Thread-safe."""

    session_failures: int = SESSION_FAILURES
    lockout_seconds: float = LOCKOUT_SECONDS
    max_lockout_seconds: float = MAX_LOCKOUT_SECONDS
    first: TokenBucket = field(
        default_factory=lambda: TokenBucket(FIRST_BURST, FIRST_INTERVAL_SECONDS)
    )
    retry: TokenBucket = field(
        default_factory=lambda: TokenBucket(RETRY_BURST, RETRY_INTERVAL_SECONDS)
    )
    clock: Callable[[], float] = time.monotonic
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _sessions: dict[str, _SessionRecord] = field(default_factory=dict, repr=False)

    def _prune(self, now: float) -> None:
        if len(self._sessions) <= MAX_TRACKED_SESSIONS:
            return
        # Drop sessions that are not locked out and have been quiet for the longest lockout.
        # A dropped session starts again from its first attempt, which uses the first-attempt
        # bucket, so pruning never raises the global guessing rate.
        self._sessions = {
            key: record
            for key, record in self._sessions.items()
            if record.locked_until > now or now - record.last < self.max_lockout_seconds
        }

    def admit(self, session: str) -> Admission:
        """Reserve one verification for ``session``. Nothing is reserved when refused."""
        with self._lock:
            now = self.clock()
            self._prune(now)
            record = self._sessions.get(session) or _SessionRecord()
            if record.locked_until > now:
                return Admission(record.locked_until - now, "session")
            bucket = self.first if record.attempts == 0 else self.retry
            wait = bucket.take(now)
            if wait > 0:
                return Admission(wait, "busy")
            record.attempts += 1
            record.last = now
            self._sessions[session] = record
            return Admission(0.0)

    def record_failure(self, session: str) -> None:
        with self._lock:
            now = self.clock()
            record = self._sessions.setdefault(session, _SessionRecord(attempts=1))
            record.failures += 1
            record.last = now
            if record.failures >= self.session_failures:
                lockout = self.lockout_seconds * (2**record.lockouts)
                record.locked_until = now + min(lockout, self.max_lockout_seconds)
                record.lockouts += 1
                record.failures = 0

    def record_success(self, session: str) -> None:
        with self._lock:
            self._sessions.pop(session, None)


THROTTLE = AttemptThrottle()


def _streamlit_secrets() -> Mapping:
    import streamlit as st

    return st.secrets


def require_access() -> bool:
    """Render the gate in public mode. Returns ``True`` when the page may be shown."""
    import streamlit as st

    from evident.lab.policy import is_public

    if not is_public():
        return True
    if access_mode(secrets_source=_streamlit_secrets) == ACCESS_OPEN:
        # Open demo: no code is asked for. Every other public-mode control still applies.
        return True
    state = st.session_state
    unlocked_at = state.get("lab_unlocked_at")
    if isinstance(unlocked_at, float) and time.time() - unlocked_at < SESSION_TTL_SECONDS:
        return True
    state.pop("lab_unlocked_at", None)

    st.title("EVIDENT Reliability Lab")
    st.caption(
        "An interactive demonstration of a tool-using agent runtime. Live runs use a deterministic "
        "fixture backend (canned output, no language model). Recorded research results come from "
        "preserved experiment files."
    )
    encoded = configured_hash(secrets_source=_streamlit_secrets)
    if encoded is None:
        st.error(
            "Access is not configured on this deployment, so the lab is closed. The operator must "
            f"set `{ENV_NAME}`."
        )
        return False
    session = state.setdefault("lab_gate_session", secrets.token_hex(16))
    with st.form("lab_access", clear_on_submit=True):
        code = st.text_input(
            "Access code", type="password", max_chars=MAX_CODE_LENGTH, autocomplete="off"
        )
        submitted = st.form_submit_button("Enter the lab", type="primary")
    if submitted:
        # Admission comes before hashing, so refused attempts cost no PBKDF2 work.
        admission = THROTTLE.admit(session)
        if admission.reason == "session":
            st.error(f"Too many attempts. Try again in {int(admission.wait) + 1} s.")
        elif admission.wait > 0:
            st.error(
                "Many sign-in attempts are being made right now. Try again in "
                f"{int(admission.wait) + 1} s."
            )
        elif verify_access_code(code, encoded):
            THROTTLE.record_success(session)
            state["lab_unlocked_at"] = time.time()
            st.rerun()
        else:
            THROTTLE.record_failure(session)
            st.error("That access code is not valid.")
    st.caption("No account is created and nothing you type here is stored.")
    return False


def main(argv: list[str] | None = None) -> int:
    del argv
    first = getpass.getpass("New access code (12+ characters, not echoed): ")
    second = getpass.getpass("Repeat the access code: ")
    if not hmac.compare_digest(first.encode(), second.encode()):
        print("The two entries differ.", file=sys.stderr)
        return 1
    try:
        print(hash_access_code(first))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
