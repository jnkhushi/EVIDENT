from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from evident.domain import GenerationUsage


@dataclass(frozen=True)
class CallBudget:
    """The execution deadline and cancel signal of the physical call in progress.

    Set by ``ReliableInferenceBackend`` around each backend call. Backends that can bound
    or abort their own I/O (the Ollama HTTP backend) read it; others ignore it.
    """

    deadline_mono: float | None = None
    cancel_event: threading.Event | None = None

    def remaining(self) -> float | None:
        if self.deadline_mono is None:
            return None
        return self.deadline_mono - time.monotonic()

    def cancelled(self) -> bool:
        return self.cancel_event is not None and self.cancel_event.is_set()


_CALL_BUDGET: ContextVar[CallBudget | None] = ContextVar("evident_call_budget", default=None)


def current_call_budget() -> CallBudget | None:
    return _CALL_BUDGET.get()


@contextmanager
def call_budget(
    deadline_mono: float | None, cancel_event: threading.Event | None
) -> Iterator[CallBudget]:
    budget = CallBudget(deadline_mono, cancel_event)
    token = _CALL_BUDGET.set(budget)
    try:
        yield budget
    finally:
        _CALL_BUDGET.reset(token)


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "user", "assistant"]
    content: str


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[ChatMessage]
    json_schema: dict[str, Any] | None = None
    max_tokens: int = Field(default=768, ge=1, le=8192)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    seed: int = 1337


class GenerationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    usage: GenerationUsage
    metadata: dict[str, Any] = Field(default_factory=dict)


class InferenceBackend(ABC):
    name: str

    @abstractmethod
    def generate(self, request: GenerationRequest) -> GenerationResult:
        raise NotImplementedError

    def close(self) -> None:
        return None

    @abstractmethod
    def describe(self) -> dict[str, Any]:
        raise NotImplementedError
