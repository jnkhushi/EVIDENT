# Joint performance floor (Gate 2, pre-registered)

Revision: `phase13`
Date: 2026-11-29
Status: **FROZEN before the pilot runs.** These thresholds are not adjusted after seeing results.

## 1. Why a joint floor

Phase 12 showed the failure mode of optimizing one axis: typed arms had non-trivial evidence attribution but collapsed completion (typed_validation 0.406, typed_constrained 0.188) and correctness (0.000–0.031). A mechanism that improves one metric while destroying another is not a contribution. The adaptive arm must clear a floor on **both** conclusion correctness and task completion, with ceilings on false refusal and unsupported conclusions.

## 2. Pre-registered thresholds (per-arm, over the pilot)

| Metric | Threshold | Direction | Rationale |
|---|---|---|---|
| Conclusion correctness | **≥ 0.20** | floor | Phase 12 best legacy (structured) = 0.219. 0.20 requires ~1 in 5 correct; below this the arm is no better than the floor the project already has. |
| Task completion | **≥ 0.60** | floor | Legacy structured/coverage = 0.812; typed collapsed to 0.19–0.41. 0.60 ensures the arm completes most tasks rather than refusing. |
| False refusal | **≤ 0.25** | ceiling | Legacy arms = 0.000; typed_constrained = 0.812. The adaptive arm must not refuse answerable cases excessively. |
| Unsupported conclusion rate | **≤ 0.70** | ceiling | Structured = 0.781. The arm should reduce unsupported conclusions below the legacy level. |

**Joint GO condition (all must hold simultaneously):** correctness ≥ 0.20 AND completion ≥ 0.60 AND false_refusal ≤ 0.25 AND unsupported ≤ 0.70. Failing any one is a NO-GO for that arm, reported as a negative result, not tuned away.

## 3. Refusal penalty and unsupported-claim measurement

- **Refusal penalty**: false refusal (refusing an answerable scenario) is counted explicitly and capped at 0.25. A missed refusal (failing to refuse an insufficient scenario) is reported separately. The adaptive arm may refuse only when the uncertainty/conflict trigger fires; unconditional refusal is a failure.
- **Unsupported-claim measurement**: `unsupported_conclusion_rate` = fraction of units whose conclusion is not correct (complement of correctness), plus a support-verifier check that the conclusion's named/numeric values appear in the cited/accepted evidence. Both are reported; the cap is on the correctness-complement rate.

## 4. Cost guardrails (reported, not gated)

Tokens, latency, and peak RSS are reported per arm. The adaptive arm must not exceed always-on verification cost by more than 25% (it should be cheaper by activating selectively); this is a reported guardrail, not a hard gate, because the primary contribution is correctness+completion.

## 5. What the floor does NOT claim

- It does not claim the adaptive arm will beat structured; it claims the arm is worth pursuing only if it clears a joint floor.
- It does not establish generalization; the pilot is synthetic and small.
- Thresholds are project-relative (anchored to Phase 12 legacy performance), not absolute SOTA.

## 6. Decision rule

- If the adaptive arm (with fallback) clears the joint floor → GO to a larger controlled experiment.
- If it fails any threshold → NO-GO; report which threshold failed and why; do not retune thresholds post hoc.