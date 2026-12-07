from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from starlette.concurrency import run_in_threadpool

from evident.agents.runner import ARMS
from evident.api.models import (
    V1Arms,
    V1CancelResponse,
    V1Health,
    V1InvestigateQueryRequest,
    V1InvestigateRequest,
    V1InvestigateResponse,
    V1QueryRequest,
    V1Run,
    V1RunCreateResponse,
    V1RunTrace,
)
from evident.api.security import enforce_rate_limit, require_api_key
from evident.exceptions import CapacityError, QueryPolicyError

protected = [Depends(require_api_key), Depends(enforce_rate_limit)]

router = APIRouter(prefix="/v1", dependencies=protected)


@router.get("/health", response_model=V1Health)
async def v1_health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/scenarios", response_model=list[dict[str, Any]])
async def v1_scenarios(request: Request) -> list[dict[str, Any]]:
    return [
        {
            "scenario_id": scenario.scenario_id,
            "domain": scenario.domain,
            "question": scenario.question,
            "evidence_count": request.app.state.repository.count_scenario(scenario.scenario_id),
        }
        for scenario in request.app.state.scenarios.values()
    ]


@router.post("/investigate", response_model=V1InvestigateResponse)
async def v1_investigate(payload: V1InvestigateRequest, request: Request) -> dict[str, Any]:
    from evident.api import main

    scenario = request.app.state.scenarios.get(payload.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="unknown scenario_id")
    # Same execution + error mapping as legacy /investigate. Lifecycle state is
    # already canonical lowercase via main._execution_payload/_outcome_status.
    return await main._execute_sync(
        request,
        main._investigate,
        request.app,
        scenario,
        payload.arm,
        payload.seed,
        main._correlation_id(request),
        main.principal_identity(request),
    )


@router.post("/investigate_query", response_model=V1InvestigateResponse)
async def v1_investigate_query(
    payload: V1InvestigateQueryRequest, request: Request
) -> dict[str, Any]:
    from evident.api import main

    scenario = request.app.state.scenarios.get(payload.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="unknown scenario_id")
    return await main._execute_sync(
        request,
        main._investigate_query,
        request.app,
        scenario,
        payload.seed,
        main._correlation_id(request),
        main.principal_identity(request),
    )


@router.post("/query", response_model=dict[str, Any])
async def v1_query(payload: V1QueryRequest, request: Request) -> dict[str, Any]:
    from evident.api import main

    if payload.scenario_id not in request.app.state.scenarios:
        raise HTTPException(status_code=404, detail="unknown scenario_id")
    try:
        result = await run_in_threadpool(
            request.app.state.execution.run_sql, payload.sql, payload.scenario_id
        )
    except QueryPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TimeoutError:
        correlation_id = main._correlation_id(request)
        raise HTTPException(
            status_code=504,
            detail="query timed out",
            headers={"X-Request-ID": correlation_id},
        ) from None
    except CapacityError:
        correlation_id = main._correlation_id(request)
        raise HTTPException(
            status_code=503,
            detail="tool capacity exhausted",
            headers={"X-Request-ID": correlation_id},
        ) from None
    return result.model_dump(mode="json")


@router.post(
    "/runs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=V1RunCreateResponse,
)
async def v1_create_run(payload: V1InvestigateRequest, request: Request) -> dict[str, Any]:
    from evident.api import main

    scenario = request.app.state.scenarios.get(payload.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="unknown scenario_id")
    manager: Any = request.app.state.run_manager
    owner = main.principal_identity(request)
    if not manager.has_capacity():
        raise HTTPException(status_code=503, detail="job queue is full")
    run_id = manager.create(
        owner=owner, scenario_id=payload.scenario_id, arm=payload.arm, seed=payload.seed
    )
    cancel_event = manager.event_for(run_id)

    async def _work() -> dict[str, Any]:
        return await run_in_threadpool(
            main._run_engine,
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


@router.get("/runs/{run_id}", response_model=V1Run)
async def v1_get_run(run_id: str, request: Request) -> dict[str, Any]:
    from evident.api import main

    manager: Any = request.app.state.run_manager
    run = manager.get(run_id, main.principal_identity(request))
    if run is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    return run


@router.get("/runs/{run_id}/trace", response_model=V1RunTrace)
async def v1_get_run_trace(run_id: str, request: Request) -> dict[str, Any]:
    from evident.api import main

    owner = main.principal_identity(request)
    store = getattr(request.app.state.execution, "trace_store", None)
    record = store.read(run_id, owner) if store is not None else None
    if record is None:
        raise HTTPException(status_code=404, detail="trace not available")
    max_bytes = request.app.state.settings.trace_response_max_bytes
    if len(json.dumps(record, default=str).encode("utf-8")) > max_bytes:
        raise HTTPException(status_code=404, detail="trace not available")
    return {"run_id": run_id, "trace": record}


@router.delete("/runs/{run_id}", response_model=V1CancelResponse)
async def v1_cancel_run(run_id: str, request: Request) -> dict[str, Any]:
    from evident.api import main

    manager: Any = request.app.state.run_manager
    result = await run_in_threadpool(manager.cancel, run_id, main.principal_identity(request))
    if result is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    return {"run_id": run_id, "status": result}


@router.get("/arms", response_model=V1Arms)
async def v1_arms() -> dict[str, list[str]]:
    return {"arms": list(ARMS)}
