"""Thin, safe client for the EVIDENT ``/v1`` API, used by the lab UI.

The API key is read from the server-side environment and is only ever sent as a request
header. Errors are mapped to short, fixed messages so that stack traces, internal paths and
key material never reach the page. Run records are stripped of the key-derived ``owner``.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

TERMINAL_STATES = frozenset({"completed", "failed", "cancelled", "timed_out"})
# Details the API returns for these statuses are fixed strings or policy messages about the
# caller's own SQL, so they are safe to show. Everything else gets a generic message.
_DETAIL_STATUSES = frozenset({400, 404, 409, 422, 503, 504})
_STATUS_MESSAGES = {
    400: "Rejected by the API.",
    401: "Unauthorized: missing or invalid API key.",
    403: "Forbidden.",
    404: "Not found.",
    413: "Request too large.",
    422: "Request rejected by validation.",
    429: "Rate limit exceeded; wait a moment and retry.",
    503: "Service at capacity; retry shortly.",
    504: "Timed out.",
}
_MAX_DETAIL = 240


class LabAPIError(Exception):
    """A failed API call, carrying only a safe, user-facing message."""

    def __init__(self, message: str, status: int | None = None, request_id: str | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.request_id = request_id


def _detail_text(response: httpx.Response) -> str | None:
    try:
        body = response.json()
    except ValueError:
        return None
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, str) and detail.strip():
        text = " ".join(detail.split())
        return text if len(text) <= _MAX_DETAIL else text[: _MAX_DETAIL - 1] + "…"
    return None


def safe_error(exc: Exception) -> LabAPIError:
    if isinstance(exc, LabAPIError):
        return exc
    if isinstance(exc, httpx.TimeoutException):
        return LabAPIError("The API did not answer in time.")
    if isinstance(exc, httpx.HTTPStatusError):
        response = exc.response
        status = response.status_code
        base = _STATUS_MESSAGES.get(status, "The API request failed.")
        detail = _detail_text(response) if status in _DETAIL_STATUSES else None
        message = f"{base} ({detail})" if detail and detail.lower() not in base.lower() else base
        request_id = response.headers.get("X-Request-ID")
        return LabAPIError(message, status=status, request_id=request_id)
    if isinstance(exc, httpx.HTTPError):
        return LabAPIError("The API is unavailable.")
    if isinstance(exc, ValueError):
        return LabAPIError("The API returned a malformed response.")
    return LabAPIError("Unexpected error while calling the API.")


def public_run(run: Any) -> dict[str, Any]:
    """Drop fields the UI must not display (the key-derived owner)."""
    if not isinstance(run, dict):
        return {}
    return {key: value for key, value in run.items() if key != "owner"}


@dataclass
class LabClient:
    base_url: str
    api_key: str = ""
    timeout: float = 15.0
    http: httpx.Client | None = None
    # Optional per-visitor request budget: called before every request; a positive return value
    # (seconds to wait) refuses the request without sending it.
    meter: Callable[[], float] | None = None

    @classmethod
    def from_env(cls) -> LabClient:
        return cls(
            base_url=os.environ.get("EVIDENT_API_URL", "http://127.0.0.1:8000").rstrip("/"),
            api_key=os.environ.get("EVIDENT_API_KEY", "").strip(),
        )

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)

    def _headers(self, authenticate: bool = True) -> dict[str, str]:
        return {"X-API-Key": self.api_key} if authenticate and self.api_key else {}

    def _call(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout: float | None = None,
        authenticate: bool = True,
    ) -> Any:
        if self.meter is not None:
            wait = self.meter()
            if wait > 0:
                raise LabAPIError(
                    f"Usage limit reached for this session. Try again in about {int(wait) + 1} s.",
                    status=429,
                )
        url = f"{self.base_url}/v1{path}" if self.http is None else f"/v1{path}"
        try:
            if self.http is not None:
                response = self.http.request(
                    method,
                    url,
                    json=json_body,
                    headers=self._headers(authenticate),
                    timeout=timeout or self.timeout,
                )
            else:
                response = httpx.request(
                    method,
                    url,
                    json=json_body,
                    headers=self._headers(authenticate),
                    timeout=timeout or self.timeout,
                    trust_env=False,
                )
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001 - every failure is mapped to a safe message
            raise safe_error(exc) from None

    def health(self) -> dict[str, Any]:
        return self._call("GET", "/health", timeout=5.0)

    def unauthenticated_health_status(self) -> int | None:
        """Status of ``/v1/health`` sent without the key; used by the auth demo."""
        try:
            self._call("GET", "/health", timeout=5.0, authenticate=False)
        except LabAPIError as exc:
            return exc.status
        return 200

    def scenarios(self) -> list[dict[str, Any]]:
        data = self._call("GET", "/scenarios")
        return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []

    def arms(self) -> list[str]:
        data = self._call("GET", "/arms")
        arms = data.get("arms") if isinstance(data, dict) else None
        return [str(arm) for arm in arms] if isinstance(arms, list) else []

    def create_run(self, scenario_id: str, arm: str, seed: int) -> dict[str, Any]:
        return self._call(
            "POST", "/runs", json_body={"scenario_id": scenario_id, "arm": arm, "seed": seed}
        )

    def get_run(self, run_id: str) -> dict[str, Any]:
        return public_run(self._call("GET", f"/runs/{quote(run_id, safe='')}"))

    def cancel_run(self, run_id: str) -> dict[str, Any]:
        return self._call("DELETE", f"/runs/{quote(run_id, safe='')}")

    def trace(self, run_id: str) -> dict[str, Any] | None:
        data = self._call("GET", f"/runs/{quote(run_id, safe='')}/trace")
        record = data.get("trace") if isinstance(data, dict) else None
        if not isinstance(record, dict):
            raise LabAPIError("The API returned a malformed trace.")
        return record

    def investigate_query(self, scenario_id: str, seed: int) -> dict[str, Any]:
        return self._call(
            "POST",
            "/investigate_query",
            json_body={"scenario_id": scenario_id, "seed": seed},
            timeout=120.0,
        )

    def query(self, scenario_id: str, sql: str, timeout: float = 60.0) -> dict[str, Any]:
        return self._call(
            "POST", "/query", json_body={"scenario_id": scenario_id, "sql": sql}, timeout=timeout
        )

    def wait_for_run(
        self,
        run_id: str,
        *,
        deadline_seconds: float = 60.0,
        poll_seconds: float = 0.25,
        on_update: Callable[[dict[str, Any]], None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> dict[str, Any]:
        """Poll until the run reaches a terminal state or the client-side deadline passes.

        Hitting the deadline does not cancel the run; the returned record says what the API
        last reported, and the caller decides whether to cancel.
        """
        stop = clock() + deadline_seconds
        run = self.get_run(run_id)
        while str(run.get("status")) not in TERMINAL_STATES:
            if on_update is not None:
                on_update(run)
            if clock() >= stop:
                return {**run, "client_deadline_exceeded": True}
            sleep(poll_seconds)
            run = self.get_run(run_id)
        if on_update is not None:
            on_update(run)
        return run
