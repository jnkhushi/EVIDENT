# Compute and feasibility assessment

Date: 2026-11-29
Audited host (measured this session):

| Resource | Value |
|---|---|
| RAM | 7.74 GiB |
| CPU | 11th Gen Intel Core i3-1125G4, 4 cores / 8 logical |
| GPU | Intel UHD Graphics (no CUDA, no `nvidia-smi`) |
| Disk free | C: 4.83 GiB, D: 59.55 GiB |
| Python | 3.12.13 (isolated .venv) |
| Backend | llama-cpp-python 0.3.38, CPU only |

## 1. Is the 1.5B model an adequate research subject?

Adequate as a **floor stress test**: it reliably exposes the capability limit (typed extraction fails, prose survives). It is **not adequate to separate model-capability from architecture effects**, because it sits at the floor on every typed arm — there is no headroom to show a mechanism helping. Phase 12's negative result is therefore a valid stress-test outcome, not a model-vs-architecture discriminator.

## 2. Feasibility of a larger model (3B–8B)

| Model (Q4_K_M, approx) | Weights | RAM need (weights + 4096 ctx KV) | Verdict on this host |
|---|---|---|---|
| 1.5B (current) | ~1.0 GB | ~1.1–1.3 GB peak RSS observed | Feasible (current) |
| 3B | ~2.0 GB | ~2.5–3.0 GB | **Marginal but feasible**; CPU-only, slow (~2–3× latency) |
| 8B | ~4.7 GB | ~5.5–6.5 GB | **Infeasible** (7.74 GB total RAM, no GPU) |

A 3B Q4_K_M comparison is the only larger tier that could fit, and only as a single capability-gate + small pilot, not a full 192-unit run. It would help distinguish "1.5B too weak" from "typed architecture wrong," but at high latency and with no GPU.

## 3. Storage

D: 59.5 GiB free is sufficient for a 3B GGUF (~2 GB) plus artifacts. C: 4.8 GiB free is tight; keep models and caches on D:. Do not download any model without re-checking free space and RAM at download time.

## 4. What is NOT feasible here

- 8B+ models, GPU/VRAM measurement, split-file large GGUF.
- Official ExCyTIn/SecRespond containerized environments (no Docker/WSL).
- Hosted CI, model routing with a real escalation tier.

## 5. Recommendation

- Keep 1.5B as the floor stress test for Phase 13 adaptive verification (cheap, fast enough).
- Optionally add a **single** 3B Q4_K_M capability-gate + 24-unit pilot as a model-capability discriminator, only after checking RAM/storage, and only if the joint completion+correctness floor is met.
- Do not attempt 8B or GPU-dependent work on this host.