from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, TypeVar

from jsonschema import Draft202012Validator

from evident.domain import GenerationUsage
from evident.inference.base import GenerationRequest, GenerationResult, InferenceBackend

T = TypeVar("T")


@dataclass
class StructuredGeneration[T]:
    value: T | None
    result: GenerationResult
    raw_output: str
    usage: GenerationUsage
    schema_valid: bool
    errors: list[str]


def extract_json_text(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 3 and lines[-1].strip() == "```":
            stripped = "\n".join(lines[1:-1]).strip()
    try:
        json.loads(stripped, strict=False)
        return stripped
    except json.JSONDecodeError:
        decoder = json.JSONDecoder(strict=False)
        for index, character in enumerate(stripped):
            if character == "{":
                try:
                    _, end = decoder.raw_decode(stripped[index:])
                    return stripped[index : index + end]
                except json.JSONDecodeError:
                    continue
    return stripped


class StructuredGenerator:
    def __init__(self, backend: InferenceBackend) -> None:
        self.backend = backend

    def generate(
        self,
        request: GenerationRequest,
        model_type: type[T],
        *,
        schema: dict[str, Any] | None = None,
    ) -> StructuredGeneration[T]:
        active_schema = schema or request.json_schema or model_type.model_json_schema()
        result: GenerationResult = self.backend.generate(
            request.model_copy(update={"json_schema": active_schema})
        )
        errors: list[str] = []
        value: T | None = None
        try:
            payload = json.loads(extract_json_text(result.text), strict=False)
        except json.JSONDecodeError as exc:
            errors.append(f"invalid JSON: {exc.msg}")
        else:
            validation_errors = sorted(
                Draft202012Validator(active_schema).iter_errors(payload),
                key=lambda error: list(error.absolute_path),
            )
            errors.extend(
                f"{'.'.join(str(part) for part in error.absolute_path) or '$'}: {error.message}"
                for error in validation_errors
            )
            if not errors:
                try:
                    value = model_type.model_validate(payload)
                except ValueError as exc:
                    errors.append(str(exc))
        return StructuredGeneration(
            value=value,
            result=result,
            raw_output=result.text,
            usage=result.usage,
            schema_valid=value is not None,
            errors=errors,
        )
