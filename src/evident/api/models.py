from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evident.agents.runner import Arm
from evident.runtime.service import SQLToolInput

# The direct-SQL request and the tool input are the same shape; keep one model.
ScenarioSQLInput = SQLToolInput
QueryRequest = SQLToolInput


class InvestigateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(min_length=1, max_length=128)
    arm: Arm = "coverage_verification"
    seed: int = 1337


class QueryLoopRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(min_length=1, max_length=128)
    seed: int = 1337


class V1InvestigateRequest(InvestigateRequest):
    """Version 1 investigate request; inherits validation from InvestigateRequest."""

    pass


class V1InvestigateQueryRequest(QueryLoopRequest):
    """Version 1 query-loop investigation request (``POST /v1/investigate_query``).

    Same contract as the legacy ``/investigate_query`` body: ``scenario_id`` and
    an optional ``seed``; unknown fields are rejected.
    """

    pass


class V1QueryRequest(QueryRequest):
    """Version 1 direct-SQL request (``POST /v1/query``); inherits QueryRequest validation."""

    pass


class V1InvestigateResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    trace: dict[str, Any]
    metrics: dict[str, Any]
    execution: dict[str, Any]


class V1Run(BaseModel):
    model_config = ConfigDict(extra="ignore")

    run_id: str
    owner: str
    status: str
    scenario_id: str
    arm: str
    seed: int
    created_at: float
    result: Any = None
    error: str | None = None
    trace_written: bool = False


class V1RunCreateResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    run_id: str
    status: str


class V1RunTrace(BaseModel):
    model_config = ConfigDict(extra="ignore")

    run_id: str
    trace: dict[str, Any]


class V1CancelResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    run_id: str
    status: str


class V1Health(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: str


class V1Arms(BaseModel):
    model_config = ConfigDict(extra="ignore")

    arms: list[str]
