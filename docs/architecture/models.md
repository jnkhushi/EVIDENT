# Local model guide

## Pinned artifact

| Field | Value |
|---|---|
| Repository | `Qwen/Qwen2.5-0.5B-Instruct-GGUF` |
| File | `qwen2.5-0.5b-instruct-q4_k_m.gguf` |
| Bytes | `491400032` |
| SHA-256 | `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db` |
| Model license | Apache-2.0 |
| Runtime | llama.cpp through `llama-cpp-python`, CPU (`n_gpu_layers=0`) |

## Install and verify

```powershell
uv sync --extra dev --extra llama --extra models
.\.venv\Scripts\python.exe scripts\download_model.py
.\.venv\Scripts\python.exe -m pytest -q -m llama
```

The downloader sanitizes malformed proxy-bypass entries only inside its process. It never changes system proxy settings or prints proxy values. A model is accepted only when both byte size and SHA-256 match the pinned artifact.

## Run a real pilot

```powershell
.\.venv\Scripts\python.exe -m evident.evaluation.runner --backend llama --repeats 1 --scenario-limit 2 --max-repairs 2 --max-tokens 512 --bootstrap-resamples 1000
```

The run manifest records the model path, byte size, SHA-256, package versions, host, seed, decoding settings, and every result-file hash. Real token efficiency is reported only when backend token counts are not estimates.

## Measured pilot

Run `20261128T164940Z-a85a8903` executed eight units (two synthetic scenarios × four arms) with zero execution failures. Every arm obtained zero evidence coverage, zero task completion, and zero rule-based answer correctness. Attribution and unsupported-claim rates are `N/A`, not zero, because no factual claims were produced. Both repair arms exhausted two repairs; mean total tokens were 457.5 for structured output, 2017.5 for coverage, and 2143.5 for coverage plus verification. This is a negative feasibility result for one small model on two synthetic scenarios, not evidence that coverage enforcement cannot help in other settings.

## Current host constraint

The audited host has no CUDA GPU. GPU offloading and VRAM measurements are therefore not claimed. The pinned artifact was downloaded on 2026-11-28 and verified at exactly 491,400,032 bytes with the SHA-256 above. In the final full suite, the real schema-constrained smoke test passed within a `96 passed` run completed in 19.91 seconds; its generation used 57 prompt tokens and 77 completion tokens in 8.392 seconds.

The first smoke attempt failed because llama.cpp expanded Pydantic string-length bounds into a grammar beyond its recursion limit, followed by a native access violation. The backend now sends a flattened grammar without string-length expansion and applies the full Pydantic contract afterward. The retry passed; no schema-validation requirement was removed.
