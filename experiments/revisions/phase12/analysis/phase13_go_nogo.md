# Phase 13 GO/NO-GO recommendation

Date: 2026-11-29
Status: PROPOSAL — awaits explicit user approval. No Phase 13 implementation has begun.

## Recommendation: CONDITIONAL GO for a small adaptive-verification pilot

Approve a **narrow** Phase 13 pilot (not a full run, not a new always-on feature), gated on evaluator v2 and the joint completion+correctness floor.

### GO (with conditions)
- **Direction**: adaptive verification (conditional checks + prose fallback) vs always-on vs none, under evaluator v2.
- **Model**: 1.5B floor stress test; optional single 3B capability-gate + 24-unit pilot only if RAM/storage recheck passes.
- **Conditions**:
  1. Evaluator v2 frozen and independently adjudicated on a subset before any model run.
  2. A structured baseline must first produce some units both completed and answer-correct.
  3. No token-cap/threshold changes to force a pass; failed pilot reported as negative feasibility.

### NO-GO
- Another always-on reliability feature (Phase 12 showed this is dominated).
- Larger-model scaling (8B) or GPU work (hardware infeasible).
- Model routing/escalation (no feasible escalation tier).
- Official-benchmark reproduction (no Docker/GPU).
- Claiming security clearance (diskcache PYSEC-2026-2447 unresolved).

## Rationale (one paragraph)

Phase 12's reproducible negative result, confirmed by independent recomputation, shows the typed always-on pipeline was dominated by structured prose and amplified a weak model into refusal. The audit localized the bottleneck to model capability amplified by schema complexity and a no-fallback architecture, with evaluator quality a residual confound. Adaptive verification with a prose fallback targets that amplifier directly and is the only candidate that is novel enough, feasible on this host, measurable, and aligned with the evidence. It must be gated on evaluator v2 so the result is not confounded by lexical scoring.

## Security status (unchanged)

**NOT SECURITY-CLEARED** — `diskcache 5.6.3` / PYSEC-2026-2447, no fixed release. Do not claim clearance.

## Awaiting

Explicit approval of the proposed direction (adaptive verification + evaluator v2). Until then, Phase 12 results remain frozen and no Phase 13 code is written.