from __future__ import annotations

import runpy

import pytest


@pytest.mark.parametrize("entry", ["localhost", "example.com", "127.0.0.1", "*"])
def test_proxy_bypass_accepts_plain_host_entries(entry: str) -> None:
    module = runpy.run_path("scripts/download_model.py")
    assert module["_valid_no_proxy_entry"](entry) is True


@pytest.mark.parametrize(
    "entry",
    ["[::1]", "bad]:1", "example.com:not-a-port", "", "[::1]:8080"],
)
def test_proxy_bypass_rejects_entries_httpx_cannot_mount(entry: str) -> None:
    module = runpy.run_path("scripts/download_model.py")
    assert module["_valid_no_proxy_entry"](entry) is False
