"""Phase 2 (step C): Ollama calls are bounded by the execution deadline and cancellation.

Tested with a fake Ollama: a local loopback HTTP server that streams NDJSON like
``/api/chat``. No real Ollama server is involved, so whether a real server stops generating
after the client disconnects is NOT verified here.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from evident.exceptions import ExecutionCancelled, TransientGenerationError
from evident.inference.backends import OllamaBackend
from evident.inference.base import ChatMessage, GenerationRequest, call_budget
from evident.inference.reliability import ReliableInferenceBackend


class _FakeOllama(BaseHTTPRequestHandler):
    mode = "normal"
    disconnects: list[float] = []  # noqa: RUF012 - shared test state

    def log_message(self, *_args: object) -> None:  # silence
        return

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        assert body["stream"] is True
        if self.mode == "slow_headers":
            time.sleep(5)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        try:
            if self.mode == "normal":
                for token in ('{"answer":', '"yes"}'):
                    self._chunk({"message": {"content": token}, "done": False})
                self._chunk(
                    {
                        "message": {"content": ""},
                        "done": True,
                        "done_reason": "stop",
                        "prompt_eval_count": 11,
                        "eval_count": 7,
                    }
                )
                return
            if self.mode == "truncated":
                self._chunk({"message": {"content": "partial"}, "done": False})
                return
            # "endless": one token every 100 ms until the client goes away.
            for _ in range(600):
                self._chunk({"message": {"content": "x"}, "done": False})
                time.sleep(0.1)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            type(self).disconnects.append(time.monotonic())

    def _chunk(self, obj: dict[str, object]) -> None:
        self.wfile.write(json.dumps(obj).encode() + b"\n")
        self.wfile.flush()


@pytest.fixture
def server() -> Iterator[tuple[str, type[_FakeOllama]]]:
    handler = type("Handler", (_FakeOllama,), {"mode": "normal", "disconnects": []})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}", handler
    finally:
        httpd.shutdown()
        httpd.server_close()


def _request() -> GenerationRequest:
    return GenerationRequest(messages=[ChatMessage(role="user", content="hi")])


def test_streamed_reply_is_assembled(server) -> None:
    url, _ = server
    backend = OllamaBackend(url, "m")
    try:
        result = backend.generate(_request())
    finally:
        backend.close()
    assert result.text == '{"answer":"yes"}'
    assert result.usage.prompt_tokens == 11
    assert result.usage.completion_tokens == 7
    assert result.metadata["done_reason"] == "stop"


def test_truncated_stream_is_transient(server) -> None:
    url, handler = server
    handler.mode = "truncated"
    backend = OllamaBackend(url, "m")
    try:
        with pytest.raises(TransientGenerationError):
            backend.generate(_request())
    finally:
        backend.close()


def test_deadline_closes_an_endless_stream(server) -> None:
    url, handler = server
    handler.mode = "endless"
    backend = OllamaBackend(url, "m", timeout=600)
    started = time.monotonic()
    try:
        with call_budget(time.monotonic() + 0.6, None), pytest.raises(TimeoutError):
            backend.generate(_request())
    finally:
        backend.close()
    elapsed = time.monotonic() - started
    assert elapsed < 0.6 + 1.0, elapsed
    # The fake server observes the dropped connection on its next write.
    deadline = time.monotonic() + 3
    while not handler.disconnects and time.monotonic() < deadline:
        time.sleep(0.05)
    assert handler.disconnects, "the HTTP connection was not closed"


def test_cancel_closes_an_endless_stream(server) -> None:
    url, handler = server
    handler.mode = "endless"
    backend = OllamaBackend(url, "m", timeout=600)
    cancel = threading.Event()
    threading.Timer(0.4, cancel.set).start()
    started = time.monotonic()
    try:
        with call_budget(time.monotonic() + 60, cancel), pytest.raises(ExecutionCancelled):
            backend.generate(_request())
    finally:
        backend.close()
    assert time.monotonic() - started < 0.4 + 1.0


def test_header_wait_is_bounded_by_the_remaining_deadline(server) -> None:
    """Before any byte arrives, the per-request timeout (min(configured, remaining)) applies."""
    url, handler = server
    handler.mode = "slow_headers"
    backend = OllamaBackend(url, "m", timeout=600)
    started = time.monotonic()
    try:
        with call_budget(time.monotonic() + 0.5, None), pytest.raises(TimeoutError):
            backend.generate(_request())
    finally:
        backend.close()
    assert time.monotonic() - started < 0.5 + 1.0


def test_expired_budget_never_sends_a_request(server) -> None:
    url, handler = server
    backend = OllamaBackend(url, "m")
    try:
        with call_budget(time.monotonic() - 1, None), pytest.raises(TimeoutError):
            backend.generate(_request())
        cancelled = threading.Event()
        cancelled.set()
        with call_budget(None, cancelled), pytest.raises(ExecutionCancelled):
            backend.generate(_request())
    finally:
        backend.close()


def test_reliable_backend_passes_its_execution_deadline(server) -> None:
    url, handler = server
    handler.mode = "endless"
    reliable = ReliableInferenceBackend(OllamaBackend(url, "m", timeout=600), max_attempts=1)
    started = time.monotonic()
    try:
        with (
            reliable.bind(
                execution_id="d" * 32,
                deadline_mono=time.monotonic() + 0.7,
                cancel_event=None,
                recorder=None,
            ),
            pytest.raises(TimeoutError),
        ):
            reliable.generate(_request())
    finally:
        reliable.close()
    assert time.monotonic() - started < 0.7 + 1.0
