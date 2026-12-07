from __future__ import annotations

import inspect
import json
import logging
import ssl
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.types import Message, Receive, Scope, Send

from evident.agents.runner import ARMS, Arm
from evident.api.jobs import RunManager
from evident.api.models import (
    InvestigateRequest,
    QueryLoopRequest,
    QueryRequest,
)
from evident.api.security import (
    SlidingWindowRateLimiter,
    build_authenticator,
    enforce_rate_limit,
    parse_networks,
    principal_identity,
    require_api_key,
    tls_configured,
    validate_security_config,
)
from evident.config import Settings
from evident.evaluation.dataset import load_dataset
from evident.evaluation.metrics import compute_metrics
from evident.exceptions import (
    CapacityError,
    ConfigurationError,
    GenerationError,
    QueryPolicyError,
)
from evident.inference.backends import create_backend
from evident.inference.base import InferenceBackend
from evident.runtime import ExecutionOutcome, ExecutionService, validate_runtime_config
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool

logger = logging.getLogger("evident.api")

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "-")


def _json(
    status_code: int,
    detail: str,
    correlation_id: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail, "request_id": correlation_id},
        headers={**_SECURITY_HEADERS, "X-Request-ID": correlation_id, **(headers or {})},
    )


class BodySizeMiddleware:
    """Pure-ASGI request body limit (no framework internals).

    Rejects oversized bodies with 413 before routing. Chunked bodies are buffered
    up to the limit and replayed to the application.
    """

    def __init__(self, app: Any, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    await self._reject(send, 413, "request body too large")
                    return
            except ValueError:
                await self._reject(send, 400, "invalid content-length")
                return
            await self.app(scope, receive, send)
            return

        body = bytearray()
        too_large = False
        while True:
            message = await receive()
            if message["type"] == "http.request":
                body.extend(message.get("body", b""))
                if len(body) > self.max_bytes:
                    too_large = True
                    break
                if not message.get("more_body", False):
                    break
            elif message["type"] == "http.disconnect":
                break
        if too_large:
            await self._reject(send, 413, "request body too large")
            return

        buffered = bytes(body)
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": buffered, "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay, send)

    async def _reject(self, send: Send, status_code: int, detail: str) -> None:
        correlation_id = uuid.uuid4().hex
        body = json.dumps({"detail": detail, "request_id": correlation_id}).encode("utf-8")
        headers = [(b"content-type", b"application/json")]
        headers.extend(
            (key.encode("latin-1"), value.encode("latin-1"))
            for key, value in {**_SECURITY_HEADERS, "X-Request-ID": correlation_id}.items()
        )
        await send({"type": "http.response.start", "status": status_code, "headers": headers})
        await send({"type": "http.response.body", "body": body})


def _execution_payload(outcome: ExecutionOutcome) -> dict[str, Any]:
    return {
        "execution_id": outcome.execution_id,
        "agent": outcome.agent,
        "error": outcome.error,
        "events": [asdict(event) for event in outcome.events],
        "partial_evidence_ids": outcome.partial_evidence_ids,
        "verified_evidence_ids": outcome.verified_evidence_ids,
        "dropped_events": outcome.dropped_events,
        "request_id": outcome.request_id,
        "duration_ms": outcome.duration_ms,
        "metrics": outcome.metrics,
        "trace_persisted": outcome.trace_persisted,
        "trace_error": outcome.trace_error,
        # Canonical lifecycle status (lowercase), matching _outcome_status() used
        # by /runs and the /v1 router, so legacy and versioned endpoints agree.
        "state": _outcome_status(outcome),
    }


def _outcome_status(outcome: ExecutionOutcome) -> str:
    return {
        "COMPLETED": "completed",
        "FAILED": "failed",
        "CANCELLED": "cancelled",
        "TIMED_OUT": "timed_out",
    }.get(outcome.state.value, "failed")


def _raise_for_sync(outcome: ExecutionOutcome) -> None:
    if outcome.state.value == "COMPLETED":
        return
    if outcome.state.value == "TIMED_OUT":
        raise TimeoutError(outcome.error or "timeout")
    raise GenerationError(outcome.error or "execution failed")


def _investigate(
    application: FastAPI,
    scenario: Any,
    arm: Arm,
    seed: int,
    request_id: str,
    owner: str,
) -> dict[str, Any]:
    outcome = application.state.execution.run_investigation(
        scenario, arm, seed, request_id=request_id, owner=owner
    )
    _raise_for_sync(outcome)
    trace = outcome.result
    metrics = compute_metrics(
        scenario,
        trace,
        end_to_end_latency_seconds=sum(usage.latency_seconds for usage in trace.generations),
    )
    return {
        "trace": trace.model_dump(mode="json"),
        "metrics": metrics.model_dump(mode="json"),
        "execution": _execution_payload(outcome),
    }


def _investigate_query(
    application: FastAPI,
    scenario: Any,
    seed: int,
    request_id: str,
    owner: str,
) -> dict[str, Any]:
    outcome = application.state.execution.run_query_loop(
        scenario, seed, request_id=request_id, owner=owner
    )
    _raise_for_sync(outcome)
    trace = outcome.result
    metrics = compute_metrics(
        scenario,
        trace,
        end_to_end_latency_seconds=sum(usage.latency_seconds for usage in trace.generations),
    )
    return {
        "trace": trace.model_dump(mode="json"),
        "metrics": metrics.model_dump(mode="json"),
        "execution": _execution_payload(outcome),
    }


async def _execute_sync(request: Request, func: Any, *args: Any) -> dict[str, Any]:
    """Run a synchronous investigation in the threadpool with shared error mapping.

    Used by both the legacy and the ``/v1`` investigate endpoints so that the
    same failure always produces the same status code and generic detail:
    ``TimeoutError`` -> 504, ``CapacityError`` -> 503, ``GenerationError`` -> 502.
    Exception messages are never returned to the client; anything else falls
    through to the generic 500 handler.
    """
    correlation_id = _correlation_id(request)
    try:
        return await run_in_threadpool(func, *args)
    except TimeoutError:
        logger.error("execution timed out [%s]", correlation_id)
        raise HTTPException(
            status_code=504,
            detail="execution timed out",
            headers={"X-Request-ID": correlation_id},
        ) from None
    except CapacityError:
        raise HTTPException(
            status_code=503,
            detail="tool capacity exhausted",
            headers={"X-Request-ID": correlation_id},
        ) from None
    except GenerationError:
        logger.error("generation failed [%s]", correlation_id)
        raise HTTPException(
            status_code=502,
            detail="generation failed",
            headers={"X-Request-ID": correlation_id},
        ) from None


def _run_engine(
    application: FastAPI,
    scenario: Any,
    arm: Arm,
    seed: int,
    cancel_event: Any,
    execution_id: str,
    request_id: str = "",
    owner: str = "local",
) -> dict[str, Any]:
    outcome = application.state.execution.run_investigation(
        scenario,
        arm,
        seed,
        cancel_event=cancel_event,
        execution_id=execution_id,
        request_id=request_id,
        owner=owner,
    )
    payload: dict[str, Any] = {
        "execution": _execution_payload(outcome),
        "outcome_status": _outcome_status(outcome),
        "error": outcome.error,
        "trace": None,
        "metrics": None,
    }
    if outcome.result is not None:
        trace = outcome.result
        payload["trace"] = trace.model_dump(mode="json")
        payload["metrics"] = compute_metrics(
            scenario,
            trace,
            end_to_end_latency_seconds=sum(usage.latency_seconds for usage in trace.generations),
        ).model_dump(mode="json")
    return payload


def create_app(
    settings: Settings | None = None,
    *,
    backend: InferenceBackend | None = None,
    executor: Any = None,
) -> FastAPI:
    active_settings = settings or Settings()
    validate_security_config(active_settings)
    validate_runtime_config(active_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        dataset = load_dataset(active_settings.dataset_dir)
        repository = EvidenceRepository(active_settings.db_path)
        repository.upsert(dataset.records)
        active_backend = backend or create_backend(active_settings)
        application.state.settings = active_settings
        application.state.dataset = dataset
        application.state.repository = repository
        application.state.sql_tool = ScenarioSQLTool(repository)
        application.state.backend = active_backend
        application.state.scenarios = {
            scenario.scenario_id: scenario for scenario in dataset.scenarios
        }
        application.state.api_authenticator = build_authenticator(active_settings)
        application.state.rate_limiter = SlidingWindowRateLimiter(
            active_settings.rate_limit_per_minute,
            max_identities=active_settings.rate_limit_max_identities,
        )
        application.state.trusted_proxy_networks = parse_networks(
            list(active_settings.trusted_proxies)
        )
        application.state.auth_failure_limiter = SlidingWindowRateLimiter(
            active_settings.auth_failure_limit_per_minute,
            max_identities=active_settings.rate_limit_max_identities,
        )
        execution = ExecutionService(
            active_backend, application.state.sql_tool, active_settings, executor=executor
        )
        application.state.execution = execution
        run_manager = RunManager(
            max_concurrent=active_settings.job_max_concurrent,
            queue_limit=active_settings.job_queue_limit,
            timeout_seconds=active_settings.job_timeout_seconds,
            result_max_bytes=active_settings.job_result_max_bytes,
            ttl_seconds=active_settings.job_ttl_seconds,
            trace_store=execution.trace_store,
        )
        run_manager.start()
        application.state.run_manager = run_manager
        try:
            yield
        finally:
            # 1) stop accepting new work and cancel queued/running jobs
            await run_manager.shutdown()
            # 2) drain tool handlers and physical inference calls before storage/backend
            remaining_handlers = application.state.execution.shutdown()
            # 3) close storage/backend only when no handler or inference call can use them
            if remaining_handlers == 0:
                repository.close()
                if backend is None:
                    application.state.execution.engine.inference.close()
            else:
                logger.error(
                    "shutdown incomplete: %d tool handler(s)/inference call(s) still alive; "
                    "storage/backend left open",
                    remaining_handlers,
                )

    docs_enabled = active_settings.docs_enabled
    application = FastAPI(
        title="EVIDENT API",
        description="Evidence-verified investigation traces on a loopback-only default service",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    application.add_middleware(BodySizeMiddleware, max_bytes=active_settings.max_request_bytes)
    response_headers = dict(_SECURITY_HEADERS)
    if tls_configured(active_settings):
        response_headers["Strict-Transport-Security"] = "max-age=31536000"

    @application.middleware("http")
    async def http_guard(request: Request, call_next: Any) -> Any:
        correlation_id = uuid.uuid4().hex
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        for header, value in response_headers.items():
            response.headers[header] = value
        response.headers["X-Request-ID"] = correlation_id
        return response

    @application.exception_handler(RequestValidationError)
    async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _json(422, "validation error", _correlation_id(request))

    @application.exception_handler(HTTPException)
    async def _http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return _json(exc.status_code, exc.detail, _correlation_id(request), headers=exc.headers)

    @application.exception_handler(Exception)
    async def _internal_handler(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = _correlation_id(request)
        logger.error(
            "unhandled error [%s] %s: %s",
            correlation_id,
            request.url.path,
            type(exc).__name__,
        )
        logger.debug("traceback for [%s]", correlation_id, exc_info=exc)
        return _json(500, "internal server error", correlation_id)

    protected = [Depends(require_api_key), Depends(enforce_rate_limit)]

    @application.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok"}

    @application.get("/scenarios", dependencies=protected)
    async def scenarios(request: Request) -> list[dict[str, Any]]:
        return [
            {
                "scenario_id": scenario.scenario_id,
                "domain": scenario.domain,
                "question": scenario.question,
                "evidence_count": request.app.state.repository.count_scenario(scenario.scenario_id),
            }
            for scenario in request.app.state.scenarios.values()
        ]

    @application.post("/investigate", dependencies=protected)
    async def investigate(payload: InvestigateRequest, request: Request) -> dict[str, Any]:
        scenario = request.app.state.scenarios.get(payload.scenario_id)
        if scenario is None:
            raise HTTPException(status_code=404, detail="unknown scenario_id")
        return await _execute_sync(
            request,
            _investigate,
            request.app,
            scenario,
            payload.arm,
            payload.seed,
            _correlation_id(request),
            principal_identity(request),
        )

    @application.post("/investigate_query", dependencies=protected)
    async def investigate_query(payload: QueryLoopRequest, request: Request) -> dict[str, Any]:
        scenario = request.app.state.scenarios.get(payload.scenario_id)
        if scenario is None:
            raise HTTPException(status_code=404, detail="unknown scenario_id")
        return await _execute_sync(
            request,
            _investigate_query,
            request.app,
            scenario,
            payload.seed,
            _correlation_id(request),
            principal_identity(request),
        )

    @application.post("/query", dependencies=protected)
    async def query(payload: QueryRequest, request: Request) -> dict[str, Any]:
        if payload.scenario_id not in request.app.state.scenarios:
            raise HTTPException(status_code=404, detail="unknown scenario_id")
        try:
            result = await run_in_threadpool(
                request.app.state.execution.run_sql,
                payload.sql,
                payload.scenario_id,
            )
        except QueryPolicyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TimeoutError:
            raise HTTPException(
                status_code=504,
                detail="query timed out",
                headers={"X-Request-ID": _correlation_id(request)},
            ) from None
        except CapacityError:
            raise HTTPException(
                status_code=503,
                detail="tool capacity exhausted",
                headers={"X-Request-ID": _correlation_id(request)},
            ) from None
        return result.model_dump(mode="json")

    @application.post("/runs", dependencies=protected, status_code=status.HTTP_202_ACCEPTED)
    async def create_run(payload: InvestigateRequest, request: Request) -> dict[str, Any]:
        scenario = request.app.state.scenarios.get(payload.scenario_id)
        if scenario is None:
            raise HTTPException(status_code=404, detail="unknown scenario_id")
        manager: RunManager = request.app.state.run_manager
        owner = principal_identity(request)
        if not manager.has_capacity():
            raise HTTPException(status_code=503, detail="job queue is full")
        run_id = manager.create(
            owner=owner, scenario_id=payload.scenario_id, arm=payload.arm, seed=payload.seed
        )
        cancel_event = manager.event_for(run_id)

        async def _work() -> dict[str, Any]:
            return await run_in_threadpool(
                _run_engine,
                request.app,
                scenario,
                payload.arm,
                payload.seed,
                cancel_event,
                run_id,
                run_id,
                owner,
            )

        try:
            await manager.submit(run_id, _work)
        except CapacityError:
            manager.discard(run_id)
            raise HTTPException(status_code=503, detail="job queue is full") from None
        return {"run_id": run_id, "status": "pending"}

    @application.get("/runs/{run_id}", dependencies=protected)
    async def get_run(run_id: str, request: Request) -> dict[str, Any]:
        manager: RunManager = request.app.state.run_manager
        run = manager.get(run_id, principal_identity(request))
        if run is None:
            raise HTTPException(status_code=404, detail="unknown run_id")
        return run

    @application.get("/runs/{run_id}/trace", dependencies=protected)
    async def get_run_trace(run_id: str, request: Request) -> dict[str, Any]:
        owner = principal_identity(request)
        store = getattr(request.app.state.execution, "trace_store", None)
        record = store.read(run_id, owner) if store is not None else None
        if record is None:
            raise HTTPException(status_code=404, detail="trace not available")
        max_bytes = request.app.state.settings.trace_response_max_bytes
        if len(json.dumps(record, default=str).encode("utf-8")) > max_bytes:
            raise HTTPException(status_code=404, detail="trace not available")
        return {"run_id": run_id, "trace": record}

    @application.delete("/runs/{run_id}", dependencies=protected)
    async def cancel_run(run_id: str, request: Request) -> dict[str, Any]:
        manager: RunManager = request.app.state.run_manager
        result = await run_in_threadpool(manager.cancel, run_id, principal_identity(request))
        if result is None:
            raise HTTPException(status_code=404, detail="unknown run_id")
        return {"run_id": run_id, "status": result}

    @application.get("/arms")
    def arms() -> dict[str, Any]:
        return {"arms": list(ARMS)}

    from evident.api.v1 import router as v1_router

    application.include_router(v1_router)

    return application


app = create_app()


def main() -> None:
    import uvicorn

    settings = Settings()
    uvicorn.run(app, **uvicorn_options(settings), **tls_options(settings))


MIN_TLS_VERSION = ssl.TLSVersion.TLSv1_2


def harden_tls_context(context: ssl.SSLContext) -> ssl.SSLContext:
    """Apply EVIDENT's TLS policy: TLS 1.2 or newer, set explicitly rather than relying on
    the Python/OpenSSL defaults of the host. Ciphers stay at OpenSSL's defaults."""
    if context.minimum_version < MIN_TLS_VERSION:
        context.minimum_version = MIN_TLS_VERSION
    return context


def _tls_context_factory(
    _config: Any, default_factory: Callable[[], ssl.SSLContext]
) -> ssl.SSLContext:
    return harden_tls_context(default_factory())


def tls_options(settings: Settings) -> dict[str, Any]:
    """uvicorn TLS options, or ``{}`` when EVIDENT does not serve TLS itself."""
    if settings.tls_certfile is None or settings.tls_keyfile is None:
        return {}
    import uvicorn

    if "ssl_context_factory" not in inspect.signature(uvicorn.Config).parameters:
        # Fail closed: without the hook the minimum TLS version could not be enforced.
        raise ConfigurationError("installed uvicorn cannot enforce the TLS policy; upgrade it")
    return {
        "ssl_certfile": str(settings.tls_certfile),
        "ssl_keyfile": str(settings.tls_keyfile),
        "ssl_context_factory": _tls_context_factory,
    }


def uvicorn_options(settings: Settings) -> dict[str, Any]:
    """Server options. Uvicorn's own proxy-header handling is switched off: by default it
    trusts ``X-Forwarded-For`` from loopback (or from ``FORWARDED_ALLOW_IPS``) and rewrites
    the client address, which would let a client choose its own address. EVIDENT resolves
    forwarded addresses itself, only from ``EVIDENT_TRUSTED_PROXIES``."""
    return {
        "host": settings.api_host,
        "port": settings.api_port,
        "proxy_headers": False,
        "forwarded_allow_ips": "",
        "server_header": False,
    }
