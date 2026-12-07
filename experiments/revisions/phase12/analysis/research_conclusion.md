# Phase 12 research conclusion

Run: `phase12-full-20261129T131939Z-6e515d62`
Date: 2026-11-29

## 1. Hypothesis

Typed atomic-fact extraction, evidence-only deterministic validation, and accepted-fact-only constrained conclusion generation improve factual correctness over structured citation enforcement in a small local model (Qwen2.5-1.5B-Instruct Q4_K_M).

## 2. Status: NOT SUPPORTED

The frozen 16-scenario, six-arm, two-repeat experiment (192 units, zero runner failures, three retained truncation schema failures) did not support the hypothesis:

- Conclusion correctness: structured 0.219, coverage 0.188, baseline 0.125, typed_extraction 0.031, typed_validation 0.031, typed_constrained 0.000.
- Unsupported-conclusion rate: typed arms 0.969–1.000, structured 0.781, baseline 0.875.
- Task completion: structured/coverage 0.812, typed_extraction 0.781, typed_validation 0.406, typed_constrained 0.188, baseline 0.250.
- Atomic exact-fact precision: 0.000–0.032 across typed arms.
- Cost: typed arms ~1168–1301 tokens and ~40–41 s versus 387 tokens / 9.3 s (baseline) and 479 tokens / 27.2 s (structured).

The predeclared primary contrast typed_validation − structured on conclusion correctness was -0.188 (95% CI [-0.375, -0.031]), excluding zero in the wrong direction; task completion was -0.406 (CI [-0.719, -0.062]). The enhanced pipeline was dominated by the original structured arm.

## 3. What the result does and does not mean

It does **not** prove typed extraction can never help. The sample is synthetic, the model is a 1.5B quantized CPU model, the verifier is lexical, and extraction length was capped at 512 tokens (one truncation occurred). It does establish that, within this executed design, the typed mechanisms did not improve the actual target outcome and added substantial cost. This is a measured negative result, not an inconclusive one.

## 4. Why the typed pipeline underperformed

- The model rarely produced exactly-correct atomic facts (subject+predicate+object+type+timestamp+evidence all matching), so accepted-fact-only conclusions had little correct material to use.
- Deterministic validation rejected many facts and the constrained stage then refused answerable scenarios (false refusal 0.531–0.812), converting extraction weakness into visible refusal rather than correct answers.
- Citing the right evidence (evidence precision ~0.73) did not imply stating the right fact.
- Two model stages multiplied token/latency cost without a correctness gain.

## 5. Defensible contribution

- A rigorous, reproducible negative result with full raw-generation preservation and predeclared contrasts.
- A reusable typed-fact harness, evidence-only validator, evaluator with independent field metrics, scenario-clustered bootstrap, and deterministic/oracle controls (both at ceiling).
- A documented JSON-extraction measurement correction with regression tests, so the result is traceable and not an artifact of a parsing bug.

## 6. Recommended next research direction

Do not add another reliability feature. Establish a joint completion-and-correctness floor:

1. Bound extraction length and split multi-fact scenarios so a single generation cannot truncate; evaluate extraction separately from conclusion.
2. Add deterministic extractors for exact numeric/identifier facts; require each fact to cite the observed span.
3. Generate conclusions only from accepted facts and verify traceability; keep coverage and correctness as separate endpoints.
4. Build evaluator v2 (numeric/identifier normalization, context-aware forbidden matching, versioned adjudicated set); rerun all arms, never rescore only favorable cases.
5. Expand scenarios, add prompt/schema factorial ablations and multiple seeds, and gate any larger model on memory, license, and a task-matched capability check.

Exit gate: do not judge the reliability mechanism again until a structured baseline produces units that are both completed and answer-correct, with extraction and conclusion metrics reported separately. Phase 12 did not establish that joint floor.