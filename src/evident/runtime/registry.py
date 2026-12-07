from __future__ import annotations

import re

from pydantic import BaseModel, ValidationError

from evident.runtime.types import ToolSpec

_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class ToolRegistrationError(ValueError):
    """Raised when a tool definition is invalid or duplicated."""


class ToolValidationError(ValueError):
    """Raised when tool input fails schema validation (never retried)."""


class ToolRegistry:
    """Explicit, in-memory registry of tool definitions.

    Definitions are data (name, schema, policy); invocation is performed by the
    executor. No dynamic code loading or execution is supported.
    """

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if not _NAME_PATTERN.match(spec.name):
            raise ToolRegistrationError(f"invalid tool name: {spec.name!r}")
        if spec.name in self._tools:
            raise ToolRegistrationError(f"tool already registered: {spec.name}")
        if not (isinstance(spec.input_model, type) and issubclass(spec.input_model, BaseModel)):
            raise ToolRegistrationError("input_model must be a pydantic BaseModel subclass")
        if spec.output_model is not None and not (
            isinstance(spec.output_model, type) and issubclass(spec.output_model, BaseModel)
        ):
            raise ToolRegistrationError("output_model must be a pydantic BaseModel subclass")
        if spec.handler is None or not callable(spec.handler):
            raise ToolRegistrationError("handler must be callable")
        if spec.interrupt is not None and not callable(spec.interrupt):
            raise ToolRegistrationError("interrupt must be callable")
        if spec.timeout_seconds is not None and spec.timeout_seconds <= 0:
            raise ToolRegistrationError("timeout_seconds must be positive")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise ToolRegistrationError(f"unknown tool: {name}") from exc

    def names(self) -> list[str]:
        return sorted(self._tools)

    def validate(self, name: str, payload: dict[str, object]) -> BaseModel:
        spec = self.get(name)
        try:
            return spec.input_model.model_validate(payload)
        except ValidationError as exc:
            raise ToolValidationError(str(exc)) from exc
