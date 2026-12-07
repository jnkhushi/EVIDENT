from __future__ import annotations

import json
from pathlib import Path

import pytest

from evident.config import Settings
from evident.domain import InvestigationOutput
from evident.inference.backends import LlamaCppBackend
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator


@pytest.mark.llama
def test_real_gguf_smoke(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, backend="llama", n_ctx=512, threads=2)
    if not settings.model_path.is_file():
        pytest.skip("local GGUF model is not installed")
    backend = LlamaCppBackend(
        model_path=settings.model_path,
        model_name=settings.model_name,
        n_ctx=settings.n_ctx,
        threads=settings.threads,
    )
    try:
        generation = StructuredGenerator(backend).generate(
            GenerationRequest(
                messages=[
                    ChatMessage(
                        role="user",
                        content=(
                            "Return JSON with conclusion, claims, dismissals, timeline, "
                            "and confidence. Conclude that the evidence is insufficient; "
                            "do not invent citations."
                        ),
                    )
                ],
                max_tokens=192,
                temperature=0.0,
            ),
            InvestigationOutput,
        )
        assert generation.schema_valid, generation.errors
        assert generation.value is not None
        assert generation.usage.prompt_tokens > 0
        assert generation.usage.completion_tokens > 0
        assert generation.usage.estimated_tokens is False
        result = {
            "schema_valid": generation.schema_valid,
            "usage": generation.usage.model_dump(mode="json"),
            "backend": backend.describe(),
            "output": generation.value.model_dump(mode="json"),
        }
        path = tmp_path / "llama_smoke.json"
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    finally:
        backend.close()
