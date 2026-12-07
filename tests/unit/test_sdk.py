from __future__ import annotations

from typing import Any

import httpx
import pytest

from evident.sdk.client import (
    EvidentAPIError,
    EvidentClient,
    EvidentConnectionError,
    EvidentTimeoutError,
)

BASE_URL = "http://test"
PAYLOAD = {
    "trace": {"arm": "structured", "schema_valid": True},
    "metrics": {"coverage_rate": 1.0},
    "execution": {"execution_id": "abc", "state": "COMPLETED"},
}


def _request() -> httpx.Request:
    return httpx.Request("POST", f"{BASE_URL}/v1/investigate")


def _response(status: int, json: Any = None) -> httpx.Response:
    return httpx.Response(status, json=json, request=_request())


def _install_fake_response(
    monkeypatch: pytest.MonkeyPatch, client: EvidentClient, response: httpx.Response
) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    def fake_request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        captured["method"] = method
        captured["url"] = url
        captured["kwargs"] = kwargs
        return response

    monkeypatch.setattr("evident.sdk.client.httpx.Client.request", fake_request)
    return captured


def test_sdk_importable_without_server() -> None:
    client = EvidentClient(BASE_URL)
    try:
        assert client._base_url == BASE_URL
    finally:
        client.close()


def test_sdk_client_redacts_key_in_repr() -> None:
    client = EvidentClient(BASE_URL, api_key="secret-key-12345678")
    try:
        assert "secret-key-12345678" not in repr(client)
    finally:
        client.close()


def test_sdk_investigate_success_sends_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = EvidentClient(BASE_URL, api_key="secret-key-12345678")
    captured = _install_fake_response(monkeypatch, client, _response(200, PAYLOAD))
    try:
        result = client.investigate("sec-credential-task")
        assert result == PAYLOAD
        assert captured["method"] == "POST"
        assert captured["url"] == f"{BASE_URL}/v1/investigate"
        assert captured["kwargs"]["json"] == {
            "scenario_id": "sec-credential-task",
            "arm": "coverage_verification",
            "seed": 1337,
        }
        assert client._client.headers.get("X-API-Key") == "secret-key-12345678"
    finally:
        client.close()


def test_sdk_investigate_no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = EvidentClient(BASE_URL)
    captured = _install_fake_response(monkeypatch, client, _response(200, PAYLOAD))
    try:
        client.investigate("sec-credential-task")
        assert "X-API-Key" not in (captured["kwargs"].get("headers") or {})
    finally:
        client.close()


def test_sdk_api_error_does_not_leak_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = EvidentClient(BASE_URL, api_key="secret-key-12345678")
    _install_fake_response(
        monkeypatch,
        client,
        _response(401, {"detail": "invalid or missing API key", "request_id": "req-1"}),
    )
    try:
        with pytest.raises(EvidentAPIError) as exc:
            client.investigate("sec-credential-task")
        assert exc.value.status_code == 401
        assert exc.value.detail == "invalid or missing API key"
        assert exc.value.request_id == "req-1"
        assert "secret-key-12345678" not in str(exc.value)
        assert "secret-key-12345678" not in repr(exc.value)
    finally:
        client.close()


def test_sdk_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = EvidentClient(BASE_URL)
    monkeypatch.setattr(
        "evident.sdk.client.httpx.Client.request",
        lambda self, method, url, **kwargs: (_ for _ in ()).throw(
            httpx.ConnectError("boom", request=_request())
        ),
    )
    try:
        with pytest.raises(EvidentConnectionError):
            client.investigate("sec-credential-task")
    finally:
        client.close()


def test_sdk_timeout_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = EvidentClient(BASE_URL, timeout=2.0)
    monkeypatch.setattr(
        "evident.sdk.client.httpx.Client.request",
        lambda self, method, url, **kwargs: (_ for _ in ()).throw(
            httpx.TimeoutException("boom", request=_request())
        ),
    )
    try:
        with pytest.raises(EvidentTimeoutError):
            client.investigate("sec-credential-task", timeout=5.0)
    finally:
        client.close()


def test_sdk_timeout_parameter_passed(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_request(method: str, url: str, **kwargs: Any) -> httpx.Response:
        captured["timeout"] = kwargs.get("timeout")
        return httpx.Response(200, json={}, request=httpx.Request("GET", url))

    client = EvidentClient(BASE_URL, timeout=1.0)
    monkeypatch.setattr(client._client, "request", fake_request)
    try:
        client.get_health(timeout=9.0)
        assert captured["timeout"] == 9.0
    finally:
        client.close()
