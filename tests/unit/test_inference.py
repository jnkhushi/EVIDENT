from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict

from evident.config import Settings
from evident.domain import GenerationUsage, InvestigationOutput
from evident.exceptions import GenerationError
from evident.inference.backends import (
    FixtureBackend,
    LlamaCppBackend,
    OllamaBackend,
    _llama_json_schema,
    create_backend,
)
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator, extract_json_text


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str


def request(schema: dict | None = None) -> GenerationRequest:
    return GenerationRequest(
        messages=[ChatMessage(role="user", content="Return an answer")],
        json_schema=schema,
        max_tokens=64,
    )


def test_fixture_backend_is_deterministic_and_marks_estimated_tokens() -> None:
    backend = FixtureBackend('{"answer":"yes"}')
    first = backend.generate(request())
    second = backend.generate(request())
    assert first.text == second.text
    assert first.usage.estimated_tokens is True
    assert first.metadata["language_model"] is False
    assert first.usage.prompt_tokens > 0


def test_structured_generator_validates_schema_and_model() -> None:
    generation = StructuredGenerator(FixtureBackend('{"answer":"yes"}')).generate(request(), Answer)
    assert generation.schema_valid is True
    assert generation.value.answer == "yes"


def test_structured_generator_honors_request_schema_enum() -> None:
    schema = Answer.model_json_schema()
    schema["properties"]["answer"]["enum"] = ["yes"]
    generation = StructuredGenerator(FixtureBackend('{"answer":"no"}')).generate(
        request(schema), Answer
    )
    assert generation.schema_valid is False
    assert generation.value is None
    assert any("is not one of" in error for error in generation.errors)


def test_structured_generator_reports_invalid_json_without_hiding_raw_output() -> None:
    generation = StructuredGenerator(FixtureBackend("not json")).generate(request(), Answer)
    assert generation.schema_valid is False
    assert generation.value is None
    assert generation.raw_output == "not json"
    assert generation.errors


def test_structured_generator_rejects_extra_fields() -> None:
    generation = StructuredGenerator(FixtureBackend('{"answer":"yes","extra":1}')).generate(
        request(), Answer
    )
    assert generation.schema_valid is False
    assert any("Additional properties" in error and "extra" in error for error in generation.errors)


def test_extract_json_from_markdown_fence() -> None:
    assert extract_json_text('```json\n{"answer":"yes"}\n```') == '{"answer":"yes"}'


class Wrapper(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conclusion: str
    claims: list[dict]


def test_extract_json_tolerates_literal_control_chars_in_strings() -> None:
    raw = (
        '{"conclusion":"line one \n1. first \n2. second",'
        '"claims":[{"claim_id":"c1","statement":"s","evidence_ids":["ev-1"]}]}'
    )
    extracted = extract_json_text(raw)
    assert extracted == raw
    generation = StructuredGenerator(FixtureBackend(raw)).generate(request(), Wrapper)
    assert generation.schema_valid is True
    assert generation.value is not None
    assert generation.value.claims[0]["claim_id"] == "c1"


def test_control_char_repair_does_not_mask_real_schema_violation() -> None:
    raw = '{"conclusion":"has \n newline","claims":"not-a-list"}'
    generation = StructuredGenerator(FixtureBackend(raw)).generate(request(), Wrapper)
    assert generation.schema_valid is False
    assert generation.value is None


def test_llama_schema_flattens_refs_and_avoids_recursive_length_grammar() -> None:
    schema = _llama_json_schema(InvestigationOutput.model_json_schema())
    serialized = str(schema)
    assert "$defs" not in serialized
    assert "$ref" not in serialized
    assert "maxLength" not in serialized
    assert schema["properties"]["claims"]["items"]["properties"]["claim_id"]["type"] == "string"
    assert schema["required"] == ["conclusion"]


def test_missing_model_fails_clearly(tmp_path: Path) -> None:
    with pytest.raises(GenerationError, match="GGUF model not found"):
        LlamaCppBackend(
            model_path=tmp_path / "missing.gguf",
            model_name="missing",
        )


def test_backend_registry_uses_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVIDENT_BACKEND", "fixture")
    backend = create_backend(Settings(_env_file=None))
    assert isinstance(backend, FixtureBackend)


def test_ollama_parses_usage() -> None:
    import httpx

    def handler(http_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": '{"answer":"yes"}'},
                "prompt_eval_count": 11,
                "eval_count": 7,
                "done": True,
                "done_reason": "stop",
            },
        )

    backend = OllamaBackend("http://127.0.0.1:11434", "test-model")
    backend.client.close()
    backend.client = httpx.Client(
        base_url="http://127.0.0.1:11434",
        transport=httpx.MockTransport(handler),
        trust_env=False,
    )
    result = backend.generate(request())
    assert result.usage.prompt_tokens == 11
    assert result.usage.completion_tokens == 7
    assert result.usage.estimated_tokens is False
    backend.close()


def test_generation_usage_default_is_not_estimated() -> None:
    assert GenerationUsage().estimated_tokens is False
