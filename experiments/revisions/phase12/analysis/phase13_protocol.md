# Phase 13 revised experimental protocol (proposal)

Date: 2026-11-29
Status: PROPOSAL — frozen only after approval. Do not begin implementation.

## 1. Question and boundary

Does adaptive verification (conditional deterministic checks + prose fallback) improve cost-adjusted correctness over always-on verification and no verification, under evaluator v2, for a small local model? Controlled synthetic experiment; not an official benchmark.

## 2. Arms (minimum)

1. `baseline` — prose answer with inline evidence IDs (reuse Phase 12 semantics).
2. `structured` — JSON conclusion/claims (reuse Phase 12 semantics).
3. `always_on_verification` — Phase 12 typed_validation/typed_constrained behavior (always verify, hard refusal on failure).
4. `adaptive_verification` — verify only when an uncertainty/conflict trigger fires; otherwise accept; **always keep a prose fallback** instead of a hard refusal.

Triggers (predeclared, deterministic): model confidence below threshold; explicit uncertainty flag; conflicting timestamps across cited records; presence of a known distractor record; missing required evidence. The trigger set is frozen before execution.

## 3. Evaluator v2 (prerequisite, frozen first)

- Normalize thousands separators and identifier formatting in answer and field evaluation (not in provenance).
- Context-aware forbidden-fact matching (negation/correction aware).
- Version the evaluator; independently adjudicate a subset of scenarios; freeze an adjudicated scenario set.
- Rerun all arms under v2; never rescore only favorable cases.

## 4. Dataset and controls

- Reuse the 16-scenario controlled set for continuity; add scenarios only if the joint floor is met.
- Deterministic and oracle controls at ceiling; report what they do and do not establish.
- Hidden gold never enters prompts; live leakage assertion before every unit.

## 5. Repetition and inference

- 2 repeats minimum; scenario-clustered paired bootstrap (2,000 resamples, recorded seed).
- Report zero-variance intervals as degenerate.
- Predeclare primary metrics: conclusion correctness and cost (tokens, latency); secondary: unsupported rate, false refusal, completion, atomic P/R.

## 6. Gates and stopping

- Evaluator v2 frozen and adjudicated before model runs.
- Capability gate unchanged in spirit; a failed pilot is reported as negative feasibility, not tuned away.
- Do not raise token caps or change thresholds to force a pass.

## 7. Reproducibility

- Record dataset/harness/script/source/model hashes in every run manifest; preserve all raw generations; unique run IDs; no overwrite of Phase 10–12 evidence.

## 8. Explicitly out of scope

Larger models, GPU, official benchmarks, routing/escalation, autonomous SQL, real-corpus retrieval.