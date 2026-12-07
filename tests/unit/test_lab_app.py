"""Render every lab page headlessly with Streamlit's AppTest and check what it shows."""

from __future__ import annotations

import socket

import pytest
from streamlit.testing.v1 import AppTest


def _unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(autouse=True)
def _offline_api(monkeypatch: pytest.MonkeyPatch) -> None:
    # Nothing listens on this port: pages must degrade to clear messages, not crash.
    monkeypatch.setenv("EVIDENT_API_URL", f"http://127.0.0.1:{_unused_port()}")
    monkeypatch.setenv("EVIDENT_API_KEY", "offline-test-key-123")
    monkeypatch.delenv("EVIDENT_LAB_MODE", raising=False)


def _page(name: str) -> AppTest:
    def script(page_name: str) -> None:
        from evident.lab import app

        getattr(app, f"page_{page_name}")()

    return AppTest.from_function(script, kwargs={"page_name": name}, default_timeout=60)


def _text(at: AppTest) -> str:
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption]
    parts += (
        [e.value for e in at.error] + [w.value for w in at.warning] + [i.value for i in at.info]
    )
    return "\n".join(str(p) for p in parts)


def test_home_separates_recorded_and_live() -> None:
    at = _page("home").run()
    assert not at.exception
    text = _text(at)
    assert "NO-GO" in text and "Recorded research results" in text
    assert "Historical" in text and "Live." in text
    assert "offline" in text  # the API is down and the page says so
    assert "0.60" in text


def test_home_without_recorded_artifacts(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    # An installation without experiments/ (for example the container image) must not crash.
    (tmp_path / "experiments").mkdir()
    monkeypatch.setenv("EVIDENT_LAB_ROOT", str(tmp_path))
    at = _page("home").run()
    assert not at.exception
    assert any("not present" in i.value for i in at.info)
    comparison = _page("comparison").run()
    assert not comparison.exception
    assert any("No recorded experiments" in e.value for e in comparison.error)


def test_comparison_studio_shows_verdict_and_sample_sizes() -> None:
    at = _page("comparison").run()
    assert not at.exception
    text = _text(at)
    assert "NO-GO" in text and "adaptive_fallback is not a success" in text
    assert "synthetic" in text
    assert at.dataframe  # arm table and paired differences
    at.selectbox[0].select("phase12").run()
    assert not at.exception
    assert "Hypothesis not supported" in _text(at)
    at.selectbox[0].select("fixture-20261128T165654Z-87238452").run()
    fixture_text = _text(at)
    assert "say nothing about a language model" in fixture_text


def test_playground_without_api_disables_runs() -> None:
    at = _page("playground").run()
    assert not at.exception
    assert any("not reachable" in e.value for e in at.error)
    assert not at.button  # no run controls when the API is unavailable


def test_reliability_page_previews_policy_without_api() -> None:
    at = _page("reliability").run()
    assert not at.exception
    text = _text(at)
    assert "Resource isolation, not a sandbox" in text
    assert any("allowed" in s.value for s in at.success)
    at.text_area(key="policy_sql").set_value("DROP TABLE evidence").run()
    assert any("rejected" in e.value for e in at.error)
    send = next(b for b in at.button if b.label == "Send to the API")
    assert send.disabled  # the API is unreachable, so nothing can be sent


def test_restricted_mode_blocks_custom_sql(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVIDENT_LAB_MODE", "restricted")
    at = _page("reliability").run()
    at.text_area(key="policy_sql").set_value("SELECT source FROM evidence").run()
    send = next(b for b in at.button if b.label == "Send to the API")
    assert send.disabled


def test_transparency_keeps_the_advisory_and_limits_visible() -> None:
    at = _page("transparency").run()
    assert not at.exception
    text = _text(at)
    assert "PYSEC-2026-2447" in text and "not a pass" in text
    assert "not a security sandbox" in text


def test_explorer_without_runs() -> None:
    at = _page("explorer").run()
    assert not at.exception
    assert any("Start a run" in i.value for i in at.info)


def test_full_app_navigation_renders() -> None:
    at = AppTest.from_file("../../src/evident/dashboard.py", default_timeout=60).run()
    assert not at.exception
    assert "EVIDENT" in _text(at)
