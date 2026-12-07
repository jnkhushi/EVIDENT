# Phase 13 proposed research question

Date: 2026-11-29
Status: PROPOSAL — not implemented; awaits explicit approval.

## Proposed question

> For a small local tool-using model, does **adaptive verification** — invoking deterministic evidence/support checks only when the model signals uncertainty or when observed evidence conflicts, with a graceful prose fallback instead of a hard refusal — improve the **cost-adjusted correctness** of evidence-grounded answers relative to always-on verification and to no verification, under a **v2 evaluator** that normalizes numeric/identifier formatting and uses context-aware forbidden matching?

## Why this question (evidence-driven)

Phase 12 established that always-on typed extraction + deterministic validation + constrained generation was dominated by structured prose and amplified a weak model into refusal (typed_constrained false refusal 0.812; typed_validation completion 0.406). The audit localized the bottleneck to model capability for typed extraction, amplified by schema complexity and a **no-fallback architecture**, with evaluator quality a residual confound. Adaptive verification directly targets the amplifier (add a fallback, make verification conditional) rather than adding another always-on feature.

## Explicit non-goals

- Not another always-on reliability feature.
- Not a larger-model scaling claim (hardware cannot support it).
- Not an official-benchmark reproduction.
- Not a positive effectiveness claim unless the data support it; a negative result is acceptable.

## Falsifiable hypotheses

- **H1 (cost)**: adaptive verification uses fewer tokens/latency than always-on verification at equal or better correctness.
- **H2 (correctness)**: adaptive verification does not reduce conclusion correctness versus always-on and beats no-verification on unsupported conclusions.
- **H3 (fallback)**: a prose fallback reduces false refusal on answerable cases relative to always-on typed refusal.
- **H4 (confound control)**: results hold under evaluator v2, so they are not an artifact of lexical scoring.

## Exit gate

Do not judge adaptive verification until (a) evaluator v2 is frozen and independently adjudicated on a subset, and (b) a structured baseline produces at least some units that are both completed and answer-correct. Phase 12 did not establish that joint floor.