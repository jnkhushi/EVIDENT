from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn, get_type_hints
from unittest import mock

import pytest

from evident.domain import GenerationUsage, InvestigationTrace
from evident.evaluation.dataset import load_dataset
from evident.exceptions import (
    ConfigurationError,
    ExecutionCancelled,
    GenerationError,
    TransientGenerationError,
)
from evident.inference.backends import FixtureBackend
from evident.inference.base import (
    ChatMessage,
    GenerationRequest,
    GenerationResult,
    InferenceBackend,
)
from evident.inference.reliability import ReliableInferenceBackend
from evident.runtime import EventRecorder, ToolErrorCategory
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool

ROOT = Path(__file__).resolve().parents[2]


def _request() -> GenerationRequest:
    return GenerationRequest(
        messages=[ChatMessage(role="user", content="Return an answer")],
        max_tokens=64,
    )


class _FakeClock:
    """Cooperative fake clock for deterministic deadline tests.

    ``monotonic`` returns the fake ``now``; ``sleep`` advances ``now`` by the
    requested duration instead of blocking on wall-clock time. This removes
    machine-speed and scheduling variability from deadline-expiry assertions.
    """

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)


def _result(text: str = '{"answer":"yes"}') -> GenerationResult:
    return GenerationResult(
        text=text,
        usage=GenerationUsage(
            prompt_tokens=1,
            completion_tokens=1,
            latency_seconds=0.0,
            model="fake",
            backend="fake",
        ),
    )


class _Backend(InferenceBackend):
    name = "fake"

    def __init__(self, behavior: Callable[[GenerationRequest], GenerationResult]) -> None:
        self.behavior = behavior
        self.calls = 0
        self.close_calls = 0

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.calls += 1
        return self.behavior(request)

    def close(self) -> None:
        self.close_calls += 1

    def describe(self) -> dict[str, object]:
        return {"backend": self.name, "model": "fake"}


def _bound(reliable: ReliableInferenceBackend, recorder: EventRecorder | None = None):
    return reliable.bind(
        execution_id="a" * 32,
        deadline_mono=None,
        cancel_event=None,
        recorder=recorder,
    )


def test_success_counts_one_logical_call_and_one_attempt() -> None:
    backend = _Backend(lambda _request: _result())
    reliable = ReliableInferenceBackend(backend)
    recorder = EventRecorder()

    with _bound(reliable, recorder):
        result = reliable.generate(_request())

    assert result.text == '{"answer":"yes"}'
    assert reliable.stats() == {
        "calls": 1,
        "attempts": 1,
        "successes": 1,
        "failures": 0,
        "retries": 0,
        "timeouts": 0,
        "cancelled": 0,
    }
    events = recorder.snapshot()
    assert len(events) == 1
    assert events[0].tool == "inference"
    assert events[0].outcome.value == "SUCCESS"
    assert events[0].attempt == 1


def test_transient_failure_is_retried_with_bounded_attempts() -> None:
    calls = {"n": 0}

    def behavior(_request: GenerationRequest) -> GenerationResult:
        calls["n"] += 1
        if calls["n"] < 3:
            raise TransientGenerationError("temporary")
        return _result()

    reliable = ReliableInferenceBackend(
        _Backend(behavior), max_attempts=3, backoff=0.0, max_backoff=0.0
    )
    recorder = EventRecorder()

    with _bound(reliable, recorder):
        reliable.generate(_request())

    stats = reliable.stats()
    assert stats["calls"] == 1
    assert stats["attempts"] == 3
    assert stats["retries"] == 2
    assert stats["successes"] == 1
    assert [event.retry_decision for event in recorder.snapshot()] == [
        "retry",
        "retry",
        "no_retry",
    ]


def test_max_attempts_is_bounded() -> None:
    backend = _Backend(
        lambda _request: (_ for _ in ()).throw(TransientGenerationError("temporary"))
    )
    reliable = ReliableInferenceBackend(backend, max_attempts=2, backoff=0.0, max_backoff=0.0)

    with _bound(reliable), pytest.raises(TransientGenerationError):
        reliable.generate(_request())

    assert backend.calls == 2
    stats = reliable.stats()
    assert stats["attempts"] == 2
    assert stats["retries"] == 1
    assert stats["failures"] == 1


def test_non_retryable_failure_is_not_retried() -> None:
    backend = _Backend(lambda _request: (_ for _ in ()).throw(GenerationError("bad model")))
    reliable = ReliableInferenceBackend(backend, max_attempts=3, backoff=0.0)

    with _bound(reliable), pytest.raises(GenerationError):
        reliable.generate(_request())

    assert backend.calls == 1
    assert reliable.stats()["attempts"] == 1
    assert reliable.stats()["failures"] == 1


def test_cancellation_before_call_is_not_retried() -> None:
    backend = _Backend(lambda _request: _result())
    reliable = ReliableInferenceBackend(backend, max_attempts=3, backoff=0.0)
    cancel = threading.Event()
    cancel.set()

    with (
        reliable.bind(
            execution_id="a" * 32,
            deadline_mono=None,
            cancel_event=cancel,
            recorder=None,
        ),
        pytest.raises(ExecutionCancelled),
    ):
        reliable.generate(_request())

    assert backend.calls == 0
    assert reliable.stats()["cancelled"] == 1


def test_cancellation_during_backoff_stops_retry() -> None:
    cancel = threading.Event()

    def behavior(_request: GenerationRequest) -> GenerationResult:
        raise TransientGenerationError("temporary")

    reliable = ReliableInferenceBackend(
        _Backend(behavior), max_attempts=3, backoff=0.1, max_backoff=0.1
    )
    timer = threading.Timer(0.02, cancel.set)
    timer.start()

    with (
        reliable.bind(
            execution_id="a" * 32,
            deadline_mono=None,
            cancel_event=cancel,
            recorder=None,
        ),
        pytest.raises(ExecutionCancelled),
    ):
        reliable.generate(_request())
    timer.cancel()

    stats = reliable.stats()
    assert stats["attempts"] == 1
    assert stats["retries"] == 1
    assert stats["cancelled"] == 1


def test_deadline_before_call_prevents_backend_invocation() -> None:
    backend = _Backend(lambda _request: _result())
    reliable = ReliableInferenceBackend(backend)

    with (
        reliable.bind(
            execution_id="a" * 32,
            deadline_mono=time.monotonic() - 1.0,
            cancel_event=None,
            recorder=None,
        ),
        pytest.raises(TimeoutError),
    ):
        reliable.generate(_request())

    assert backend.calls == 0
    assert reliable.stats()["timeouts"] == 1


def test_success_after_deadline_is_reported_as_timeout() -> None:
    def behavior(_request: GenerationRequest) -> GenerationResult:
        time.sleep(0.02)
        return _result()

    reliable = ReliableInferenceBackend(_Backend(behavior))

    with (
        reliable.bind(
            execution_id="a" * 32,
            deadline_mono=time.monotonic() + 0.01,
            cancel_event=None,
            recorder=None,
        ),
        pytest.raises(TimeoutError),
    ):
        reliable.generate(_request())

    stats = reliable.stats()
    assert stats["successes"] == 0
    assert stats["timeouts"] == 1


def test_deadline_expiring_during_backoff_is_not_retried() -> None:
    # Deterministic deadline-expiry: the deadline expires during the first
    # backoff (after attempt 1 has been recorded), so no second attempt is
    # ever made. A cooperative fake clock removes machine-speed variability
    # that previously made a 20 ms wall-clock deadline expire during semaphore
    # acquisition overhead instead of during backoff.
    clock = _FakeClock()
    clock.now = 0.0
    deadline_mono = clock.now + 0.03  # expires inside the first 0.05s backoff

    reliable = ReliableInferenceBackend(
        _Backend(lambda _request: (_ for _ in ()).throw(TransientGenerationError("temporary"))),
        max_attempts=3,
        backoff=0.05,
        max_backoff=0.05,
    )

    # Patch only the ``time`` name inside the module under test, not the global
    # ``time`` module, so other threads/libraries keep the real clock.
    # ``perf_counter`` stays real: it is used only for latency measurement.
    fake_time = SimpleNamespace(
        monotonic=clock.monotonic, sleep=clock.sleep, perf_counter=time.perf_counter
    )

    with (
        mock.patch("evident.inference.reliability.time", fake_time),
        reliable.bind(
            execution_id="a" * 32,
            deadline_mono=deadline_mono,
            cancel_event=None,
            recorder=None,
        ),
        pytest.raises(TimeoutError),
    ):
        reliable.generate(_request())

    stats = reliable.stats()
    assert stats["attempts"] == 1
    assert stats["retries"] == 1
    assert stats["timeouts"] == 1


def test_concurrent_calls_are_bounded_and_close_is_rejected_while_active() -> None:
    release = threading.Event()
    entered = threading.Event()

    def behavior(_request: GenerationRequest) -> GenerationResult:
        entered.set()
        release.wait(1.0)
        return _result()

    reliable = ReliableInferenceBackend(_Backend(behavior), max_concurrent=1)
    errors: list[BaseException] = []

    def call() -> None:
        try:
            with _bound(reliable):
                reliable.generate(_request())
        except BaseException as exc:  # noqa: BLE001 - test collects thread errors
            errors.append(exc)

    first = threading.Thread(target=call)
    second = threading.Thread(target=call)
    first.start()
    assert entered.wait(1.0)
    second.start()
    time.sleep(0.05)
    assert reliable.active == 1
    with pytest.raises(GenerationError):
        reliable.close()
    release.set()
    first.join(1.0)
    second.join(1.0)
    assert not errors
    assert reliable.active == 0


def test_reliable_backend_preserves_all_four_arm_outputs(tmp_path: Path) -> None:
    from evident.agents.runner import ARMS, InvestigationAgent

    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "reliability.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    scenario = dataset.scenarios[0]
    direct = InvestigationAgent(FixtureBackend(), sql_tool)
    wrapped = InvestigationAgent(ReliableInferenceBackend(FixtureBackend()), sql_tool)

    def stable(trace: InvestigationTrace) -> dict[str, object]:
        data = trace.model_dump(mode="json")
        for step in data.get("steps", []):
            step["latency_ms"] = 0.0
        for generation in data.get("generations", []):
            generation["latency_seconds"] = 0.0
        return data

    for arm in ARMS:
        assert stable(wrapped.run(scenario, arm, seed=1337)) == stable(
            direct.run(scenario, arm, seed=1337)
        )
    repository.close()


def test_generate_after_close_is_rejected_without_backend_call() -> None:
    backend = _Backend(lambda _request: _result())
    reliable = ReliableInferenceBackend(backend)
    reliable.close()

    with pytest.raises(GenerationError, match="shut down"):
        reliable.generate(_request())

    assert backend.calls == 0
    assert backend.close_calls == 1


def test_repeated_close_is_idempotent() -> None:
    backend = _Backend(lambda _request: _result())
    reliable = ReliableInferenceBackend(backend)

    reliable.close()
    reliable.close()

    assert backend.close_calls == 1
    assert reliable.closed is True
    assert reliable.accepting is False


def test_close_while_active_preserves_call_then_closes() -> None:
    release = threading.Event()
    entered = threading.Event()

    def behavior(_request: GenerationRequest) -> GenerationResult:
        entered.set()
        release.wait(1.0)
        return _result()

    backend = _Backend(behavior)
    reliable = ReliableInferenceBackend(backend, max_concurrent=1)
    errors: list[BaseException] = []

    def call() -> None:
        try:
            with _bound(reliable):
                reliable.generate(_request())
        except BaseException as exc:  # noqa: BLE001 - test collects thread errors
            errors.append(exc)

    thread = threading.Thread(target=call)
    thread.start()
    assert entered.wait(1.0)
    with pytest.raises(GenerationError):
        reliable.close()
    assert backend.close_calls == 0
    release.set()
    thread.join(1.0)

    assert not errors
    assert reliable.active == 0
    reliable.close()
    assert backend.close_calls == 1


def test_generate_racing_with_close_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = _Backend(lambda _request: _result())
    reliable = ReliableInferenceBackend(backend, max_concurrent=1)
    entered = threading.Event()
    allow = threading.Event()
    original_acquire = reliable._acquire

    def paused_acquire(state):
        acquired = original_acquire(state)
        if acquired:
            entered.set()
            allow.wait(1.0)
        return acquired

    monkeypatch.setattr(reliable, "_acquire", paused_acquire)
    errors: list[BaseException] = []

    def call() -> None:
        try:
            with _bound(reliable):
                reliable.generate(_request())
        except BaseException as exc:  # noqa: BLE001 - test collects thread errors
            errors.append(exc)

    thread = threading.Thread(target=call)
    thread.start()
    assert entered.wait(1.0)
    reliable.close()
    allow.set()
    thread.join(1.0)

    assert not thread.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], GenerationError)
    assert backend.calls == 0
    assert backend.close_calls == 1
    assert reliable.active == 0


def test_concurrent_calls_have_isolated_metrics() -> None:
    local = threading.local()

    def behavior(request: GenerationRequest) -> GenerationResult:
        count = getattr(local, "count", 0) + 1
        local.count = count
        content = request.messages[0].content
        if "retry" in content and count < 3:
            raise TransientGenerationError("temporary")
        if "slow" in content:
            time.sleep(0.01)
        return _result()

    reliable = ReliableInferenceBackend(
        _Backend(behavior), max_attempts=3, backoff=0.0, max_backoff=0.0
    )
    barrier = threading.Barrier(2)
    results: dict[str, dict[str, int]] = {}

    def call(name: str, content: str) -> None:
        barrier.wait(1.0)
        with _bound(reliable):
            reliable.generate(
                GenerationRequest(
                    messages=[ChatMessage(role="user", content=content)], max_tokens=64
                )
            )
            results[name] = reliable.stats()

    retry = threading.Thread(target=call, args=("retry", "retry"))
    slow = threading.Thread(target=call, args=("slow", "slow"))
    retry.start()
    slow.start()
    retry.join(2.0)
    slow.join(2.0)

    assert results["retry"]["calls"] == 1
    assert results["retry"]["attempts"] == 3
    assert results["retry"]["retries"] == 2
    assert results["retry"]["successes"] == 1
    assert results["slow"]["calls"] == 1
    assert results["slow"]["attempts"] == 1
    assert results["slow"]["retries"] == 0
    assert results["slow"]["successes"] == 1


def test_backoff_jitter_never_exceeds_max(monkeypatch: pytest.MonkeyPatch) -> None:
    delays: list[float] = []
    calls = {"count": 0}

    def behavior(_request: GenerationRequest) -> GenerationResult:
        calls["count"] += 1
        if calls["count"] == 1:
            raise TransientGenerationError("temporary")
        return _result()

    reliable = ReliableInferenceBackend(
        _Backend(behavior), max_attempts=2, backoff=1.0, max_backoff=1.0
    )
    monkeypatch.setattr(reliable, "_sleep", lambda _state, delay: delays.append(delay))
    monkeypatch.setattr("evident.inference.reliability.random.uniform", lambda _a, _b: _b)

    with _bound(reliable):
        reliable.generate(_request())

    assert delays == [1.0]

    delays.clear()
    calls["count"] = 0
    lower = ReliableInferenceBackend(
        _Backend(behavior), max_attempts=2, backoff=0.1, max_backoff=0.1
    )
    monkeypatch.setattr(lower, "_sleep", lambda _state, delay: delays.append(delay))
    monkeypatch.setattr("evident.inference.reliability.random.uniform", lambda _a, _b: 0.0)

    with _bound(lower):
        lower.generate(_request())

    assert delays == [0.1]


def test_configuration_error_is_non_retryable_configuration_category() -> None:
    backend = _Backend(lambda _request: (_ for _ in ()).throw(ConfigurationError("bad config")))
    reliable = ReliableInferenceBackend(backend, max_attempts=3, backoff=0.0)
    recorder = EventRecorder()

    with (
        _bound(reliable, recorder),
        pytest.raises(ConfigurationError),
    ):
        reliable.generate(_request())

    stats = reliable.stats()
    assert stats["attempts"] == 1
    assert stats["failures"] == 1
    assert stats["retries"] == 0
    event = recorder.snapshot()[0]
    assert event.error_category is ToolErrorCategory.VALIDATION
    assert event.retry_decision == "no_retry"


def test_unavailable_is_declared_no_return() -> None:
    hints = get_type_hints(ReliableInferenceBackend._unavailable)
    assert hints["return"] is NoReturn
