from __future__ import annotations

import pytest
from pydantic import BaseModel, Field

from evident.runtime import (
    ToolRegistrationError,
    ToolRegistry,
    ToolSpec,
    ToolValidationError,
)


class EchoInput(BaseModel):
    value: str = Field(min_length=1, max_length=16)


def _spec(name: str = "echo", retryable: bool = False) -> ToolSpec:
    return ToolSpec(
        name=name,
        description="echo tool",
        input_model=EchoInput,
        handler=lambda payload: {"value": payload.value},
        retryable=retryable,
    )


def test_register_and_discover() -> None:
    registry = ToolRegistry()
    registry.register(_spec())
    assert registry.names() == ["echo"]
    assert registry.get("echo").description == "echo tool"


def test_duplicate_registration_rejected() -> None:
    registry = ToolRegistry()
    registry.register(_spec())
    with pytest.raises(ToolRegistrationError):
        registry.register(_spec())


def test_invalid_name_rejected() -> None:
    registry = ToolRegistry()
    with pytest.raises(ToolRegistrationError):
        registry.register(_spec(name="Bad-Name"))


def test_unknown_tool_rejected() -> None:
    registry = ToolRegistry()
    with pytest.raises(ToolRegistrationError):
        registry.get("missing")


def test_input_schema_validation() -> None:
    registry = ToolRegistry()
    registry.register(_spec())
    assert registry.validate("echo", {"value": "ok"}).value == "ok"
    with pytest.raises(ToolValidationError):
        registry.validate("echo", {"value": ""})
    with pytest.raises(ToolValidationError):
        registry.validate("echo", {"unexpected": 1})


def test_non_model_input_rejected() -> None:
    registry = ToolRegistry()
    with pytest.raises(ToolRegistrationError):
        registry.register(
            ToolSpec(name="bad", description="x", input_model=dict)  # type: ignore[arg-type]
        )
