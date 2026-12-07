# Architecture decisions

## ADR-001 — CPU-first, local-only default

**Date:** 2026-11-28  
**Status:** accepted

The audited host has 7.74 GiB RAM, no CUDA device, and no Docker. vLLM/CUDA serving is therefore not a viable default. llama.cpp through optional `llama-cpp-python` is the preferred local backend; Ollama is optional; a deterministic fixture backend supports end-to-end engineering tests. Fixture output is never counted as LM reliability evidence.

## ADR-002 — Python 3.12/3.13 only

**Date:** 2026-11-28  
**Status:** accepted

The installed global interpreter is 3.14.6, but local-inference wheels and the broader Python ML ecosystem lag that version. The project uses an isolated uv-managed CPython 3.12.13 environment. No system interpreter configuration is changed.

## ADR-003 — DuckDB as the evidence substrate

**Date:** 2026-11-28  
**Status:** accepted

DuckDB provides a local, reproducible analytical store without a server. Evidence is stored as records with stable IDs and JSON content; retrieval uses parameterized queries and a read-only SQL policy.

## ADR-004 — Controlled claim catalog, hidden from generation

**Date:** 2026-11-28  
**Status:** accepted

Each scenario contains gold claim definitions and supporting evidence IDs. The model sees evidence but not gold claim IDs or support mappings. This permits deterministic coverage and attribution evaluation without leaking answers into the prompt.

## ADR-005 — Coverage accounting includes justified dismissal

**Date:** 2026-11-28  
**Status:** accepted

A required evidence item is covered when cited by a claim or explicitly dismissed with a reason. Mere mention in a conclusion, duplicate citations, and unknown IDs do not count. Distractors are not required and are not forced into conclusions.

## ADR-006 — Retrieval quality isolated from evidence utilization

**Date:** 2026-11-28  
**Status:** accepted

The main four-arm reliability experiment starts from the same pre-observed evidence set for every arm. An optional model-driven query loop is tested separately. Otherwise retrieval differences would confound whether the model used evidence.

## ADR-007 — Official benchmarks are not relabeled

**Date:** 2026-11-28  
**Status:** accepted

Synthetic EVIDENT security/SQL scenarios are explicitly labeled as generated fixtures. Full ExCyTIn-Bench and SecRespond execution is infeasible on this host. A possible Spider mini-subset remains separately attributed and licensed; no synthetic scenario is reported as Spider, BIRD, ExCyTIn, DiagChain, or SecRespond.

## ADR-008 — Resource measurements must preserve unknowns

**Date:** 2026-11-28  
**Status:** accepted

CPU process memory is measured with `psutil`. VRAM is `null` with an availability reason on hosts without a measurable GPU, never fabricated as zero. Token counts come from backend usage fields; fixture counts are labeled estimates and excluded from LM inference-efficiency claims.

## ADR-009 — No autonomous publication or system-level changes

**Date:** 2026-11-28  
**Status:** accepted

No Git initialization, staging, commit, remote configuration, push, paid service, credential use, public port binding, destructive deletion, or irreversible system change is authorized by routine engineering work.

## ADR-010 — Model-driven retrieval stays outside the controlled four arms

**Date:** 2026-11-28  
**Status:** accepted

The optional query loop lets a model propose bounded read-only SQL actions through the same scenario-isolated policy as deterministic retrieval. It is exposed separately and is not part of the four-arm reliability experiment, because model-selected evidence would change the observed evidence set and confound evidence-utilization comparisons. Tool results are sanitized before re-entering the prompt.

## ADR-011 — Full domain validation with a llama.cpp-safe wire schema

**Date:** 2026-11-28  
**Status:** accepted

Pydantic remains the canonical generation contract. The llama.cpp adapter inlines local schema references and omits string-length bounds that its grammar converter expands recursively. Structural constraints remain in the native grammar, and the complete Pydantic model validates the result afterward. This resolves a measured native grammar failure without weakening output validation.
