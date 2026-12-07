from __future__ import annotations

import contextlib
import json
import re
import threading
import time
from typing import Any

from evident.domain import GenerationUsage
from evident.exceptions import ExecutionCancelled, GenerationError, TransientGenerationError
from evident.inference.base import (
    CallBudget,
    GenerationRequest,
    GenerationResult,
    InferenceBackend,
    current_call_budget,
)


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def _llama_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    root = schema

    def simplify(node: Any) -> Any:
        if isinstance(node, list):
            return [simplify(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = root
            for part in node["$ref"].removeprefix("#/").split("/"):
                target = target[part.replace("~1", "/").replace("~0", "~")]
            return simplify(target)
        return {
            key: simplify(value)
            for key, value in node.items()
            # llama.cpp expands string length bounds into recursive grammar rules.
            if key not in {"$defs", "title", "default", "minLength", "maxLength"}
        }

    return simplify(schema)


class FixtureBackend(InferenceBackend):
    name = "fixture"

    def __init__(self, response: str | None = None) -> None:
        self.response = response

    def _default_response(self, request: GenerationRequest) -> str:
        schema = request.json_schema or {}
        properties = schema.get("properties", {})
        if "action" in properties:
            return json.dumps({"action": "final"})
        if "conclusion" not in properties or "claims" not in properties:
            return json.dumps({})
        prompt = "\n".join(message.content for message in request.messages)
        evidence_ids = list(dict.fromkeys(re.findall(r'"evidence_id"\s*:\s*"([^"]+)"', prompt)))
        claims = [
            {
                "claim_id": f"M{index}",
                "statement": f"Fixture accounting for {evidence_id}.",
                "evidence_ids": [evidence_id],
            }
            for index, evidence_id in enumerate(evidence_ids, start=1)
        ]
        return json.dumps(
            {
                "conclusion": "Deterministic fixture output; not a language-model measurement.",
                "claims": claims,
                "dismissals": [],
                "timeline": evidence_ids,
                "confidence": 0.0,
            }
        )

    def generate(self, request: GenerationRequest) -> GenerationResult:
        started = time.perf_counter()
        text = self.response if self.response is not None else self._default_response(request)
        prompt_tokens = sum(_estimate_tokens(message.content) for message in request.messages)
        usage = GenerationUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=_estimate_tokens(text),
            latency_seconds=time.perf_counter() - started,
            model="evident-deterministic-fixture",
            backend=self.name,
            estimated_tokens=True,
        )
        return GenerationResult(
            text=text,
            usage=usage,
            metadata={"language_model": False, "purpose": "pipeline_validation_only"},
        )

    def describe(self) -> dict[str, Any]:
        return {
            "backend": self.name,
            "language_model": False,
            "scripted": self.response is not None,
        }


def _disable_prompt_cache(llm: Any) -> None:
    """Enforce that the llama.cpp model has no prompt cache attached.

    Security policy (PYSEC-2026-2447 / CVE-2025-69872): llama-cpp-python's disk
    prompt cache is backed by ``diskcache``, which unpickles stored values; anyone
    able to write to the cache directory could execute code in this process.
    EVIDENT therefore never attaches any prompt cache. ``Llama`` starts with no
    cache; this makes that explicit and fails closed if one is somehow present.
    """
    set_cache = getattr(llm, "set_cache", None)
    if callable(set_cache):
        set_cache(None)
    if getattr(llm, "cache", None) is not None:
        raise GenerationError("refusing to run: a llama.cpp prompt cache is attached")


class LlamaCppBackend(InferenceBackend):
    name = "llama"

    def __init__(
        self,
        *,
        model_path: Any,
        model_name: str,
        n_ctx: int = 4096,
        threads: int = 4,
        seed: int = 1337,
    ) -> None:
        from pathlib import Path

        from evident.utils import sha256_file

        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise GenerationError(f"GGUF model not found: {self.model_path}")
        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise GenerationError(
                "llama-cpp-python is unavailable; install the CPU wheel with uv sync --extra llama"
            ) from exc
        self.model_name = model_name
        self.seed = seed
        self.model_sha256 = sha256_file(self.model_path)
        self.model_size = self.model_path.stat().st_size
        try:
            self.llm = Llama(
                model_path=str(self.model_path),
                n_ctx=n_ctx,
                n_threads=threads,
                n_gpu_layers=0,
                seed=seed,
                verbose=False,
            )
        except Exception as exc:
            raise GenerationError(f"failed to load GGUF model: {exc}") from exc
        try:
            _disable_prompt_cache(self.llm)
        except GenerationError:
            self.close()
            raise

    def generate(self, request: GenerationRequest) -> GenerationResult:
        started = time.perf_counter()
        kwargs: dict[str, Any] = {
            "messages": [message.model_dump() for message in request.messages],
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "seed": request.seed or self.seed,
        }
        if request.json_schema is not None:
            kwargs["response_format"] = {
                "type": "json_object",
                "schema": _llama_json_schema(request.json_schema),
            }
        try:
            response = self.llm.create_chat_completion(**kwargs)
        except Exception as exc:
            raise GenerationError(f"llama.cpp generation failed: {exc}") from exc
        choice = response["choices"][0]
        raw_usage = response.get("usage") or {}
        usage = GenerationUsage(
            prompt_tokens=int(raw_usage.get("prompt_tokens", 0)),
            completion_tokens=int(raw_usage.get("completion_tokens", 0)),
            latency_seconds=time.perf_counter() - started,
            model=self.model_name,
            backend=self.name,
        )
        return GenerationResult(
            text=choice["message"]["content"],
            usage=usage,
            metadata={
                "finish_reason": choice.get("finish_reason"),
                "model_sha256": self.model_sha256,
            },
        )

    def close(self) -> None:
        close = getattr(self.llm, "close", None)
        if close is not None:
            close()

    def describe(self) -> dict[str, Any]:
        return {
            "backend": self.name,
            "model": self.model_name,
            "model_path": str(self.model_path),
            "model_size": self.model_size,
            "model_sha256": self.model_sha256,
            "n_gpu_layers": 0,
        }


class OllamaBackend(InferenceBackend):
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 600.0) -> None:
        import httpx

        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = float(timeout)
        self.client = httpx.Client(base_url=self.base_url, timeout=timeout, trust_env=False)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        """Generate one reply over Ollama's streaming chat API.

        Bounded by the caller's execution deadline (``current_call_budget``): every network
        wait uses ``min(configured timeout, remaining deadline)``, and a watchdog closes the
        in-flight response as soon as the deadline passes or the execution is cancelled.
        Closing the response drops the HTTP connection. Whether the Ollama server then stops
        generating is the server's behaviour and is not verified by EVIDENT.
        """
        import httpx

        started = time.perf_counter()
        budget = current_call_budget()
        timeout = self.timeout
        if budget is not None:
            if budget.cancelled():
                raise ExecutionCancelled("cancelled")
            remaining = budget.remaining()
            if remaining is not None:
                if remaining <= 0:
                    raise TimeoutError("deadline_exceeded")
                timeout = min(timeout, remaining)
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [message.model_dump() for message in request.messages],
            "stream": True,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
                "seed": request.seed,
            },
        }
        if request.json_schema is not None:
            payload["format"] = request.json_schema
        finished = threading.Event()
        aborted: list[str] = []
        try:
            with self.client.stream("POST", "/api/chat", json=payload, timeout=timeout) as response:
                watchdog = None
                if budget is not None and (
                    budget.deadline_mono is not None or budget.cancel_event is not None
                ):
                    watchdog = threading.Thread(
                        target=_abort_on_budget,
                        args=(response, budget, finished, aborted),
                        name="evident-ollama-watchdog",
                        daemon=True,
                    )
                    watchdog.start()
                try:
                    response.raise_for_status()
                    parts: list[str] = []
                    data: dict[str, Any] = {}
                    for line in response.iter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        if "error" in chunk:
                            raise GenerationError(f"Ollama error: {chunk['error']}")
                        parts.append(str((chunk.get("message") or {}).get("content", "")))
                        if chunk.get("done"):
                            data = chunk
                            break
                    if not data:
                        raise TransientGenerationError("Ollama stream ended before completion")
                finally:
                    finished.set()
                    if watchdog is not None:
                        watchdog.join(1.0)
        except (GenerationError, ExecutionCancelled, TimeoutError):
            self._raise_aborted(aborted, budget)
            raise
        except Exception as exc:
            self._raise_aborted(aborted, budget, exc)
            if budget is not None and budget.cancelled():
                raise ExecutionCancelled("cancelled") from exc
            remaining = budget.remaining() if budget is not None else None
            if remaining is not None and remaining <= 0:
                raise TimeoutError("deadline_exceeded") from exc
            if isinstance(exc, (httpx.TimeoutException, httpx.TransportError, httpx.StreamError)):
                raise TransientGenerationError(f"Ollama generation failed: {exc}") from exc
            raise GenerationError(f"Ollama generation failed: {exc}") from exc
        self._raise_aborted(aborted, budget)
        data = {**data, "message": {"content": "".join(parts)}}
        usage = GenerationUsage(
            prompt_tokens=int(data.get("prompt_eval_count", 0)),
            completion_tokens=int(data.get("eval_count", 0)),
            latency_seconds=time.perf_counter() - started,
            model=self.model,
            backend=self.name,
        )
        return GenerationResult(
            text=data["message"]["content"],
            usage=usage,
            metadata={
                "done": data.get("done"),
                "done_reason": data.get("done_reason"),
                "total_duration_ns": data.get("total_duration"),
            },
        )

    @staticmethod
    def _raise_aborted(
        aborted: list[str], budget: CallBudget | None, cause: BaseException | None = None
    ) -> None:
        """If the watchdog closed the response, report why (cancel or deadline)."""
        if not aborted:
            return
        if aborted[0] == "cancelled":
            raise ExecutionCancelled("cancelled") from cause
        raise TimeoutError("deadline_exceeded") from cause

    def close(self) -> None:
        self.client.close()

    def describe(self) -> dict[str, Any]:
        return {"backend": self.name, "model": self.model, "base_url": self.base_url}


def _abort_on_budget(
    response: Any, budget: CallBudget, finished: threading.Event, aborted: list[str]
) -> None:
    """Close ``response`` when the call's deadline passes or it is cancelled."""
    while not finished.is_set():
        if budget.cancelled():
            reason = "cancelled"
        else:
            remaining = budget.remaining()
            if remaining is None or remaining > 0:
                wait = 0.05 if remaining is None else min(0.05, remaining)
                finished.wait(wait)
                continue
            reason = "deadline_exceeded"
        if finished.is_set():
            return
        aborted.append(reason)
        # Best effort: the reading thread then sees a closed stream.
        with contextlib.suppress(Exception):
            response.close()
        return


def create_backend(settings: Any, *, fixture_response: str | None = None) -> InferenceBackend:
    if settings.backend == "fixture":
        return FixtureBackend(fixture_response)
    if settings.backend == "llama":
        return LlamaCppBackend(
            model_path=settings.model_path,
            model_name=settings.model_name,
            n_ctx=settings.n_ctx,
            threads=settings.threads,
        )
    if settings.backend == "ollama":
        return OllamaBackend(settings.ollama_url, settings.ollama_model)
    raise GenerationError(f"unknown backend: {settings.backend}")
