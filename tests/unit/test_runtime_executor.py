from __future__ import annotations

import threading
import time

import pytest
from pydantic import BaseModel

from evident.exceptions import CapacityError
from evident.runtime import (
    EventRecorder,
    ToolErrorCategory,
    ToolEvent,
    ToolExecutor,
    ToolOutcome,
    ToolRegistrationError,
    ToolRegistry,
    ToolSpec,
)


class Input(BaseModel):
    value: str = "x"


def _executor(
    handler, *, retryable: bool = False, interrupt=None, output_model=None, **kwargs
) -> tuple[ToolExecutor, str]:
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="t",
            description="test tool",
            input_model=Input,
            handler=handler,
            retryable=retryable,
            timeout_seconds=kwargs.pop("timeout_seconds", None),
            interrupt=interrupt,
            output_model=output_model,
        )
    )
    return ToolExecutor(registry, **kwargs), "t"


def test_success_records_event() -> None:
    executor, name = _executor(lambda p: {"ok": p.value})
    recorder = EventRecorder()
    result = executor.execute(
        name,
        {"value": "a"},
        execution_id="e1",
        recorder=recorder,
        deadline=time.monotonic() + 5,
    )
    try:
        assert result.ok and result.output == {"ok": "a"}
        events = recorder.snapshot()
        assert len(events) == 1
        assert events[0].outcome == ToolOutcome.SUCCESS
        assert events[0].retry_decision == "no_retry"
    finally:
        executor.shutdown()


def test_timeout_not_retried_when_not_retryable() -> None:
    def slow(_p: Input) -> dict[str, str]:
        time.sleep(0.5)
        return {"ok": "1"}

    executor, name = _executor(slow, timeout_seconds=0.05)
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name,
            {},
            execution_id="e2",
            recorder=recorder,
            deadline=time.monotonic() + 5,
        )
        assert not result.ok
        assert result.error_category == ToolErrorCategory.TIMEOUT
        assert result.attempts == 1
        assert recorder.snapshot()[0].retry_decision == "no_retry"
    finally:
        executor.shutdown()


def test_retryable_failure_retries_then_succeeds() -> None:
    calls = {"n": 0}

    def flaky(_p: Input) -> dict[str, str]:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("boom")
        return {"ok": "1"}

    executor, name = _executor(flaky, retryable=True, max_attempts=3, backoff=0.0, max_backoff=0.0)
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name,
            {},
            execution_id="e3",
            recorder=recorder,
            deadline=time.monotonic() + 5,
        )
        assert result.ok and result.attempts == 3
        decisions = [e.retry_decision for e in recorder.snapshot()]
        assert decisions == ["retry", "retry", "no_retry"]
    finally:
        executor.shutdown()


def test_non_retryable_failure_not_retried() -> None:
    def boom(_p: Input) -> dict[str, str]:
        raise RuntimeError("boom")

    executor, name = _executor(boom, retryable=False, max_attempts=3, backoff=0.0)
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name,
            {},
            execution_id="e4",
            recorder=recorder,
            deadline=time.monotonic() + 5,
        )
        assert not result.ok and result.attempts == 1
        assert result.error_category == ToolErrorCategory.RETRYABLE
    finally:
        executor.shutdown()


def test_retry_limit_bounded() -> None:
    def always(_p: Input) -> dict[str, str]:
        raise RuntimeError("boom")

    executor, name = _executor(always, retryable=True, max_attempts=2, backoff=0.0)
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name,
            {},
            execution_id="e5",
            recorder=recorder,
            deadline=time.monotonic() + 5,
        )
        assert not result.ok and result.attempts == 2
        assert len(recorder.snapshot()) == 2
    finally:
        executor.shutdown()


def test_input_too_large_is_validation() -> None:
    executor, name = _executor(lambda p: {"ok": "1"}, input_max_bytes=32)
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name,
            {"value": "x" * 100},
            execution_id="e6",
            recorder=recorder,
            deadline=time.monotonic() + 5,
        )
        assert result.error_category == ToolErrorCategory.VALIDATION
    finally:
        executor.shutdown()


def test_output_too_large_is_permanent() -> None:
    executor, name = _executor(lambda p: {"blob": "x" * 1000}, output_max_bytes=64)
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name,
            {},
            execution_id="e7",
            recorder=recorder,
            deadline=time.monotonic() + 5,
        )
        assert result.error_category == ToolErrorCategory.PERMANENT
    finally:
        executor.shutdown()


def test_cancellation() -> None:
    executor, name = _executor(lambda p: {"ok": "1"})
    recorder = EventRecorder()
    cancel = threading.Event()
    cancel.set()
    try:
        result = executor.execute(
            name,
            {},
            execution_id="e8",
            recorder=recorder,
            deadline=time.monotonic() + 5,
            cancel_event=cancel,
        )
        assert result.error_category == ToolErrorCategory.CANCELLED
        assert recorder.snapshot()[0].outcome == ToolOutcome.CANCELLED
    finally:
        executor.shutdown()


def test_capacity_rejection() -> None:
    release = threading.Event()

    def block(_p: Input) -> dict[str, str]:
        release.wait(timeout=5)
        return {"ok": "1"}

    executor, name = _executor(block, max_concurrent=1, queue_limit=0)
    recorder = EventRecorder()
    first = threading.Thread(
        target=lambda: executor.execute(
            name, {}, execution_id="a", recorder=recorder, deadline=time.monotonic() + 5
        )
    )
    first.start()
    time.sleep(0.1)
    try:
        with pytest.raises(CapacityError):
            executor.execute(
                name, {}, execution_id="b", recorder=recorder, deadline=time.monotonic() + 5
            )
    finally:
        release.set()
        first.join(timeout=5)
        executor.shutdown()


def test_concurrency_limit_enforced() -> None:
    active = {"n": 0, "max": 0}
    lock = threading.Lock()

    def work(_p: Input) -> dict[str, str]:
        with lock:
            active["n"] += 1
            active["max"] = max(active["max"], active["n"])
        time.sleep(0.15)
        with lock:
            active["n"] -= 1
        return {"ok": "1"}

    executor, name = _executor(work, max_concurrent=2, queue_limit=8)
    recorder = EventRecorder()
    threads = [
        threading.Thread(
            target=lambda i=i: executor.execute(
                name,
                {},
                execution_id=f"t{i}",
                recorder=recorder,
                deadline=time.monotonic() + 5,
            )
        )
        for i in range(4)
    ]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
        assert active["max"] <= 2
    finally:
        executor.shutdown()


def test_timeout_marks_abandoned_and_never_retries() -> None:
    def hang(_p: Input) -> dict[str, str]:
        time.sleep(0.5)
        return {"ok": "1"}

    executor, name = _executor(
        hang,
        retryable=True,
        max_attempts=3,
        timeout_seconds=0.05,
        interrupt_grace=0.0,
        max_concurrent=1,
        queue_limit=0,
        backoff=0.0,
    )
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name, {}, execution_id="h1", recorder=recorder, deadline=time.monotonic() + 5
        )
        assert result.error_category == ToolErrorCategory.TIMEOUT
        assert result.abandoned is True
        assert result.attempts == 1
        assert executor.abandoned == 1
        with pytest.raises(CapacityError):
            executor.execute(
                name, {}, execution_id="h2", recorder=recorder, deadline=time.monotonic() + 5
            )
    finally:
        executor.shutdown()


def test_interrupt_hook_invoked_on_timeout() -> None:
    called = threading.Event()

    def hang(_p: Input) -> dict[str, str]:
        time.sleep(0.3)
        return {"ok": "1"}

    executor, name = _executor(
        hang,
        timeout_seconds=0.05,
        interrupt_grace=0.0,
        interrupt=called.set,
        max_concurrent=1,
        queue_limit=0,
    )
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name, {}, execution_id="i1", recorder=recorder, deadline=time.monotonic() + 5
        )
        assert result.abandoned is True
        assert called.wait(timeout=1)
    finally:
        executor.shutdown()


def test_output_schema_validation() -> None:
    class Out(BaseModel):
        value: str

    executor, name = _executor(lambda p: {"wrong": "shape"}, output_model=Out)
    recorder = EventRecorder()
    try:
        result = executor.execute(
            name, {}, execution_id="o1", recorder=recorder, deadline=time.monotonic() + 5
        )
        assert result.error_category == ToolErrorCategory.VALIDATION
        assert result.error == "invalid_output"
    finally:
        executor.shutdown()


def test_shutdown_rejects_new_work_and_reports_active() -> None:
    release = threading.Event()

    def block(_p: Input) -> dict[str, str]:
        release.wait(timeout=5)
        return {"ok": "1"}

    executor, name = _executor(block, max_concurrent=1, queue_limit=0)
    recorder = EventRecorder()
    thread = threading.Thread(
        target=lambda: executor.execute(
            name, {}, execution_id="s1", recorder=recorder, deadline=time.monotonic() + 5
        )
    )
    thread.start()
    time.sleep(0.1)
    try:
        assert executor.shutdown(timeout=0.05) == 1
        with pytest.raises(CapacityError):
            executor.execute(
                name, {}, execution_id="s2", recorder=recorder, deadline=time.monotonic() + 5
            )
    finally:
        release.set()
        thread.join(timeout=5)


def test_abandoned_capacity_blocks_until_handler_exits() -> None:
    release = threading.Event()

    def hang(_p: Input) -> dict[str, str]:
        release.wait(timeout=5)
        return {"ok": "1"}

    executor, name = _executor(
        hang,
        timeout_seconds=0.05,
        interrupt_grace=0.0,
        max_concurrent=1,
        queue_limit=0,
    )
    recorder = EventRecorder()
    try:
        first = executor.execute(
            name, {}, execution_id="a1", recorder=recorder, deadline=time.monotonic() + 5
        )
        assert first.abandoned is True
        assert executor.abandoned == 1
        with pytest.raises(CapacityError):
            executor.execute(
                name, {}, execution_id="a2", recorder=recorder, deadline=time.monotonic() + 5
            )
        release.set()
        deadline = time.time() + 3
        while executor.abandoned and time.time() < deadline:
            time.sleep(0.01)
        assert executor.abandoned == 0
        recovered = executor.execute(
            name, {}, execution_id="a3", recorder=recorder, deadline=time.monotonic() + 5
        )
        assert recovered.ok is True
    finally:
        release.set()
        executor.shutdown()


def test_no_worker_multiplication_with_abandonment() -> None:
    lock = threading.Lock()
    state = {"active": 0, "max": 0}

    def handler(_p: Input) -> dict[str, str]:
        with lock:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
        time.sleep(0.05)
        with lock:
            state["active"] -= 1
        return {"ok": "1"}

    executor, name = _executor(handler, max_concurrent=2, queue_limit=8)
    recorder = EventRecorder()
    threads = [
        threading.Thread(
            target=lambda i=i: executor.execute(
                name,
                {},
                execution_id=f"m{i}",
                recorder=recorder,
                deadline=time.monotonic() + 5,
            )
        )
        for i in range(8)
    ]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        assert state["max"] <= 2
        assert executor.abandoned == 0
    finally:
        executor.shutdown()


def test_shutdown_waits_for_abandoned_handler() -> None:
    release = threading.Event()

    def hang(_p: Input) -> dict[str, str]:
        release.wait(timeout=5)
        return {"ok": "1"}

    executor, name = _executor(
        hang, timeout_seconds=0.05, interrupt_grace=0.0, max_concurrent=1, queue_limit=0
    )
    recorder = EventRecorder()
    result = executor.execute(
        name, {}, execution_id="sd1", recorder=recorder, deadline=time.monotonic() + 5
    )
    assert result.abandoned is True
    assert executor.abandoned == 1
    outcome: dict[str, int] = {}
    thread = threading.Thread(
        target=lambda: outcome.setdefault("n", executor.shutdown(timeout=0.05))
    )
    thread.start()
    thread.join(timeout=2)
    assert outcome["n"] == 1
    release.set()
    deadline = time.time() + 3
    while executor.abandoned and time.time() < deadline:
        time.sleep(0.01)
    assert executor.shutdown(timeout=1) == 0


def test_event_recorder_is_bounded_and_reports_drops() -> None:
    recorder = EventRecorder(max_events=1)

    def event(attempt: int) -> ToolEvent:
        return ToolEvent(
            execution_id="e",
            tool="t",
            timestamp="now",
            input_meta={},
            output_meta={},
            attempt=attempt,
            duration_ms=0.0,
            outcome=ToolOutcome.SUCCESS,
            error_category=None,
            retry_decision="no_retry",
        )

    recorder.add(event(1))
    recorder.add(event(2))
    recorder.add(event(3))
    assert len(recorder.snapshot()) == 1
    assert recorder.dropped == 2
    assert recorder.total == 3


def test_registry_rejects_missing_handler() -> None:
    registry = ToolRegistry()
    with pytest.raises(ToolRegistrationError):
        registry.register(
            ToolSpec(name="t", description="no handler", input_model=Input, handler=None)
        )
