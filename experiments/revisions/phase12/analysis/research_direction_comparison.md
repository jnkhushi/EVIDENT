# Phase 13 research direction comparison

Date: 2026-11-29
Purpose: compare candidate next directions against the Phase 12 evidence and the audited hardware (7.74 GiB RAM, i3-1125G4 4C/8T, Intel UHD, no CUDA, D: 59.5 GiB free). Do not select a direction that merely sounds impressive.

## Candidate directions

### A. Improve atomic fact extraction and extraction calibration
- **What**: better prompts/decomposition, deterministic extractors for numeric/ID facts, confidence calibration, length control.
- **Novelty**: low–moderate (typed extraction is established; calibration for small local agents is less studied).
- **Literature overlap**: high with DiagChain/evidence-chain work and general structured-extraction literature.
- **Technical depth**: moderate.
- **Feasibility (this host)**: high (CPU 1.5B, no new hardware).
- **Compute**: low–moderate.
- **Measurability**: high (atomic P/R already instrumented).
- **Portfolio value**: moderate.
- **Evidence fit**: Phase 12 shows the model cannot extract at all; calibration alone will not create capability. Necessary but insufficient.

### B. Improve small-model tool-use and structured reasoning
- **What**: tool-call formatting, constrained decoding, self-correction loops for SQL/tool use.
- **Novelty**: low (heavily studied).
- **Overlap**: very high (Toolformer-style, function-calling literature).
- **Depth**: moderate.
- **Feasibility**: high.
- **Compute**: moderate.
- **Measurability**: high.
- **Portfolio value**: moderate but crowded.
- **Evidence fit**: tangential; Phase 12 retrieval already succeeds (fixed SQL), so tool-use is not the observed bottleneck.

### C. Adaptive verification that activates only on uncertainty/conflict
- **What**: run the deterministic verifier/support check only when the model signals uncertainty or when evidence conflicts (e.g., conflicting timestamps, distractor presence, low confidence); otherwise accept prose; always keep a prose fallback.
- **Novelty**: moderate (selective/adaptive verification is under-explored for small local agents vs always-on).
- **Overlap**: moderate; most reliability work is always-on.
- **Depth**: moderate–high (decision policy + cost/quality trade-off).
- **Feasibility**: high (reuses Phase 12 harness + verifier).
- **Compute**: low (fewer verification passes).
- **Measurability**: high (compare none / always-on / adaptive on correctness, unsupported, cost).
- **Portfolio value**: high (clean cost–reliability story).
- **Evidence fit**: **strong** — directly addresses the observed amplifier (weak extraction → refusal) by adding a fallback and making verification conditional.

### D. Model routing, escalation, and inference-efficiency trade-offs
- **What**: route easy cases to the small model, escalate hard cases to a larger model or more compute; measure quality/cost frontier.
- **Novelty**: moderate–high.
- **Overlap**: moderate (routing literature exists but mostly at scale).
- **Depth**: high.
- **Feasibility**: **low** on this host (no GPU; 8B infeasible; 3B marginal; escalation target weak).
- **Compute**: high.
- **Measurability**: moderate (needs a second model tier).
- **Portfolio value**: high if feasible.
- **Evidence fit**: weak here; hardware cannot support a meaningful escalation tier.

### E. Evaluator v2 / semantic verification (prerequisite)
- **What**: numeric/identifier normalization, context-aware forbidden matching, versioned adjudicated set.
- **Novelty**: low as a contribution, but **necessary** to make any A/C result trustworthy.
- **Feasibility**: high.
- **Evidence fit**: Phase 12 audit flags evaluator validity as an unquantified confound; without v2, A/C results remain partly attributable to the evaluator.

## Scoring summary (1–5, higher better; feasibility weighted for this host)

| Direction | Novelty | Depth | Feasibility | Measurability | Portfolio | Evidence fit | Overall |
|---|---:|---:|---:|---:|---:|---:|---:|
| A extraction+calibration | 3 | 3 | 5 | 5 | 3 | 2 | 3.2 |
| B tool-use/reasoning | 2 | 3 | 5 | 4 | 3 | 1 | 2.8 |
| C adaptive verification | 4 | 4 | 5 | 5 | 5 | 5 | **4.6** |
| D routing/escalation | 4 | 5 | 1 | 3 | 5 | 1 | 2.8 |
| E evaluator v2 (prereq) | 2 | 3 | 5 | 5 | 3 | 5 | 3.6 |

## Recommendation

Pursue **C (adaptive verification with graceful prose fallback)** as the primary Phase 13 question, **gated on E (evaluator v2)** as a prerequisite so the result is not confounded. A (extraction length/calibration) is a secondary sub-component, not the headline. D is rejected for this host (no escalation tier). B is rejected as too crowded and not the observed bottleneck.

This choice follows the evidence: the dominant failure was weak typed extraction amplified by always-on rejection with no fallback, not a retrieval/tool-use or routing problem.