"""Lightweight EVIDENT API client.

Importable without a running EVIDENT server. Only depends on ``httpx``, which is
already a project dependency.
"""

from __future__ import annotations

from typing import Any

import httpx


class EvidentAPIError(Exception):
    """Raised when the API returns an error status.

    Attributes:
        status_code: HTTP status code.
        detail: Human-readable error detail from the API.
        request_id: Correlation/request id from the API, when available.
        body: Raw response body text.
    """

    def __init__(
        self,
        status_code: int,
        detail: str,
        request_id: str | None = None,
        body: str = "",
    ) -> None:
        self.status_code = status_code
        self.detail = detail
        self.request_id = request_id
        self.body = body
        super().__init__(
            f"{status_code} {detail}" + (f" (request_id={request_id})" if request_id else "")
        )


class EvidentConnectionError(EvidentAPIError):
    """Raised when the API cannot be reached.

    No HTTP response was received, so ``status_code`` is ``0`` (a sentinel, not
    an HTTP status) and ``request_id`` is ``None``. Because this subclasses
    ``EvidentAPIError``, ``except EvidentAPIError`` also catches transport
    failures; check ``isinstance(exc, EvidentConnectionError)`` to distinguish.
    """


class EvidentTimeoutError(EvidentConnectionError):
    """Raised when a request times out."""


class EvidentClient:
    """Small synchronous client for the EVIDENT API.

    No hidden retries are performed, so non-idempotent calls such as
    ``POST /investigate`` are not duplicated automatically. Timeouts and
    connection failures are raised explicitly. API keys are only sent in
    request headers and are never included in exceptions, reprs, or logs.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        *,
        api_key: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._base_url = str(base_url).rstrip("/")
        headers: dict[str, str] = {}
        if api_key:
            headers["X-API-Key"] = api_key
        self._client = httpx.Client(base_url=self._base_url, headers=headers, timeout=timeout)
        self._timeout = timeout

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> EvidentClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"EvidentClient(base_url={self._base_url!r}, api_key=***)"

    def _request(
        self,
        method: str,
        path: str,
        *,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        url = f"{self._base_url}/{path.lstrip('/')}"
        try:
            response = self._client.request(
                method, url, timeout=(timeout if timeout is not None else self._timeout), **kwargs
            )
        except httpx.TimeoutException as exc:
            raise EvidentTimeoutError(0, str(exc)) from exc
        except httpx.RequestError as exc:
            raise EvidentConnectionError(0, str(exc)) from exc

        if response.status_code >= 400:
            detail = response.text
            request_id: str | None = None
            try:
                body = response.json()
                if isinstance(body, dict):
                    detail = str(body.get("detail", detail))
                    request_id = body.get("request_id") or response.headers.get("x-request-id")
            except ValueError:
                pass
            if not request_id:
                request_id = response.headers.get("x-request-id")
            raise EvidentAPIError(response.status_code, detail, request_id, response.text) from None
        return response

    def _json(self, response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {"data": data}

    def investigate(
        self,
        scenario_id: str,
        *,
        arm: str = "coverage_verification",
        seed: int = 1337,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        payload = {"scenario_id": scenario_id, "arm": arm, "seed": seed}
        response = self._request("POST", "/v1/investigate", json=payload, timeout=timeout)
        return self._json(response)

    def investigate_query(
        self,
        scenario_id: str,
        *,
        seed: int = 1337,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        payload = {"scenario_id": scenario_id, "seed": seed}
        response = self._request("POST", "/v1/investigate_query", json=payload, timeout=timeout)
        return self._json(response)

    def query(
        self,
        sql: str,
        scenario_id: str,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        payload = {"sql": sql, "scenario_id": scenario_id}
        response = self._request("POST", "/v1/query", json=payload, timeout=timeout)
        return self._json(response)

    def create_run(
        self,
        scenario_id: str,
        *,
        arm: str = "coverage_verification",
        seed: int = 1337,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        payload = {"scenario_id": scenario_id, "arm": arm, "seed": seed}
        response = self._request("POST", "/v1/runs", json=payload, timeout=timeout)
        return self._json(response)

    def get_run(self, run_id: str, *, timeout: float | None = None) -> dict[str, Any]:
        response = self._request("GET", f"/v1/runs/{run_id}", timeout=timeout)
        return self._json(response)

    def get_run_trace(self, run_id: str, *, timeout: float | None = None) -> dict[str, Any]:
        response = self._request("GET", f"/v1/runs/{run_id}/trace", timeout=timeout)
        return self._json(response)

    def cancel_run(self, run_id: str, *, timeout: float | None = None) -> dict[str, Any]:
        response = self._request("DELETE", f"/v1/runs/{run_id}", timeout=timeout)
        return self._json(response)

    def get_scenarios(self, *, timeout: float | None = None) -> list[dict[str, Any]]:
        """Return the scenario list exactly as ``GET /v1/scenarios`` sends it.

        Error statuses raise ``EvidentAPIError``. A successful response whose body is
        not a JSON list (a server contract violation) yields ``[]`` rather than raising.
        """
        response = self._request("GET", "/v1/scenarios", timeout=timeout)
        try:
            data = response.json()
        except ValueError:
            return []
        return data if isinstance(data, list) else []

    def get_health(self, *, timeout: float | None = None) -> dict[str, Any]:
        response = self._request("GET", "/v1/health", timeout=timeout)
        return self._json(response)

    def get_arms(self, *, timeout: float | None = None) -> dict[str, Any]:
        response = self._request("GET", "/v1/arms", timeout=timeout)
        return self._json(response)
