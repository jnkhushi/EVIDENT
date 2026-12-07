# Phase 12 experimental protocol

Status: FROZEN BEFORE MODEL EXECUTION (2026-11-29).

## Question and boundary

Can typed atomic-fact extraction, evidence-only deterministic validation, and accepted-fact-only constrained generation improve factual correctness over structured citation enforcement in the local Qwen2.5-1.5B-Instruct Q4_K_M model?

This is a controlled synthetic experiment, not an official Spider, BIRD, or Data Intelligence Index reproduction. Ten scenarios preserve Phase 11 evidence and six new scenarios exercise actor/event swaps, duplicate events, ambiguity, multiple actors, and timestamp revisions. Eight scenarios are cybersecurity and eight are a non-security structured SQL transfer stratum using the same DuckDB retrieval and typed pipeline.

## Preserved inputs and leakage boundary

The Phase 11 revision, raw outputs, model, lockfile, and production implementation remain unchanged. Phase 12 reads verified copies of synthetic evidence values. Hidden typed gold, expected answers, answer aliases, forbidden terms, and deterministic/oracle rules live only in dataset metadata consumed by evaluation and controls. Prompts receive the question, three observed evidence records, and typed-extraction or accepted-fact context only. A live assertion scans the rendered prompt for gold leakage before every model unit.

## Arms

1. `baseline`: original plain-text response with inline evidence IDs.
2. `structured`: original JSON conclusion/claims/dismissals contract.
3. `coverage`: original structured output plus exactly one coverage repair.
4. `typed_extraction`: typed atomic facts followed by conclusion generation over all extracted facts; no deterministic filtering.
5. `typed_validation`: typed facts, deterministic evidence-only validation, conclusion generation over accepted facts only.
6. `typed_constrained`: typed validation plus a conclusion JSON contract containing explicit `used_fact_ids`, followed by accepted-fact support verification. A support failure produces a visible insufficient-evidence conclusion; it is never counted as a factual answer.

The first three arms reuse Phase 11 semantics. The last three use two model stages. More generated facts are not intrinsically rewarded. All extracted, accepted, rejected, and uncertain facts remain in the trace.

## Runtime validation

A fact is rejected if it has a duplicate ID/signature, unknown or cross-scenario evidence, a provenance quote absent from the cited record, a subject/object absent from the cited values, an actor/target swap, an event/predicate incompatibility, an event timestamp mismatch, an unsupported missing-data assertion, or no lexical relevance to the question. A valid fact with confidence below 0.65 or explicit uncertainty is uncertain. Other valid facts are accepted. Validation never reads gold metadata.

## Metrics

Primary: conclusion correctness and unsupported-conclusion rate. Unsupported conclusions include wrong required relationships, forbidden actor/event claims, and missed refusals; they are not merely uncited prose.

Extraction: one-to-one typed atomic precision/recall; subject precision/recall; predicate accuracy; object precision/recall. Attribution: evidence precision/recall and accepted-fact precision. Reliability: support-violation rate, rejected/uncertain counts, task completion, refusal accuracy, false refusal, and missed refusal. Cost: prompt/completion tokens, generation count/latency, retrieval latency, end-to-end latency, and peak RSS. Extraction metrics are computed on all extracted facts, not only accepted facts, so filtering cannot manufacture better extraction.

Answer evaluation uses Phase 11-compatible aliases with explicit canonical-answer acceptance and mode-specific refusal rules. Blanket refusal on answerable cases is a false refusal. Insufficient-evidence cases require refusal and forbid named invented actors. Hidden-gold verification remains an evaluator/oracle operation only.

## Controls, repeats, and inference

Deterministic controlled-template and hidden-gold oracle controls measure evaluator ceiling and deterministic workflow behavior; they are excluded from the six-arm model comparison. The planned full run has 16 scenarios x 6 arms x 2 repeats = 192 units. Scenario-arm units are shuffled with a recorded seed and run sequentially with one resident model. No concurrent model processes are permitted.

Paired scenario-level bootstrap confidence intervals use 2,000 resamples and the recorded seed. Metrics with no denominator are null, never silently converted to 1. Zero-variance paired intervals are reported as degenerate and not interpreted as evidence of certainty. Official-benchmark generalization is not claimed.

## Gates and stopping rules

Before the pilot, schema/validator unit tests, gold-leakage checks, deterministic/oracle controls, and dataset hashes must pass. A four-probe model capability gate requires at least three schema-valid typed extractions and at least one exact typed fact with valid provenance. A four-scenario stratified pilot then checks end-to-end execution and resources. The full two-repeat run proceeds only if the capability gate and pilot complete without resource or schema failure; otherwise the blockage/negative feasibility result is reported rather than fabricating benchmark results.

## Reproducibility

Configuration is stored in `experimental_config_phase12.json` and hashed into every run manifest. Dataset, harness, raw generations, checkpoint, results, retrieval audit, run plan, DuckDB evidence store, package versions, backend/model hashes, and reports are retained. Failed units remain in results. Scores are computed only after raw outputs are frozen.
