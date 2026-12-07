# Phase 12 independent audit

Auditor: independent re-derivation from raw artifacts (not the harness aggregator).
Run audited: `phase12-full-20261129T131939Z-6e515d62`
Date: 2026-11-29
Scope: verify that every major reported Phase 12 result is supported by the raw data; do not modify Phase 12 results.

## 1. What was independently reproduced

A fresh script re-loaded `results.json` and recomputed per-arm means, denominators, repeat consistency, and the scenario-clustered paired bootstrap (2,000 resamples, seed 6612) without using `harness.analysis`. Results matched the harness audit exactly:

- total_units 192, runner_failures 0, schema_failures 3.
- Per-arm means (denominator 32 for every arm, no missing metrics): baseline correct 0.125, structured 0.219, coverage 0.188, typed_extraction 0.031, typed_validation 0.031, typed_constrained 0.000.
- Unsupported: 0.875 / 0.781 / 0.812 / 0.969 / 0.969 / 1.000.
- Completed: 0.250 / 0.812 / 0.812 / 0.781 / 0.406 / 0.188.
- Tokens: 387.1 / 479.4 / 884.2 / 1301.2 / 1167.6 / 1199.6; latency 9.3 / 27.2 / 42.6 / 41.0 / 41.0 / 40.6.
- Paired contrasts reproduced: typed_validation−structured conclusion −0.1875 CI [−0.3750, −0.0312]; typed_constrained−typed_validation −0.0312 CI [−0.0938, 0.0000]; unsupported +0.1875 CI [0.0312, 0.3750]; task_completed −0.4062 CI [−0.7188, −0.0625]; total_tokens +688.25 CI [627.19, 751.00].

No discrepancy was found between the reported numbers and the raw data.

## 2. Denominators, missing and duplicate units

- 192 distinct (scenario, arm, repeat) keys; 0 duplicate keys; 16 scenarios × 6 arms × 2 repeats all present.
- Every unit has a metrics object (denominator 32 per arm). No unit was silently dropped.
- The 3 schema-failed units retain metrics (schema_valid=false, conclusion_correct=false) and are **included** in the means, not excluded. This is the correct conservative treatment; it slightly depresses typed-arm means rather than inflating them.

## 3. Schema-failure treatment

All 3 are `sec-staging-transfer` repeat 2 typed arms. Raw inspection: completion_tokens=512 (the frozen cap), 1299-char output ending mid-`provenance`. This is a genuine truncation, correctly counted as a schema failure. The cap was not raised and the units were not rescored. The reported errors (`'facts' is a required property`) describe the truncated shape; they are not a distinct model mistake and the report says so.

## 4. Confidence intervals and paired vs independent

- Intervals are scenario-clustered paired bootstrap (average repeats within scenario, resample the 16 scenario differences), which is the correct unit of analysis for a repeated scenario design. My independent implementation reproduced the bounds.
- The primary conclusion-correctness contrast excludes 0 but only marginally (upper bound −0.031). With 16 scenario pairs the interval is wide; the result is "likely worse," not "definitively worse by a large margin."
- Zero-width intervals are correctly flagged degenerate and not interpreted as equivalence.
- No predeclared contrast compares structured vs baseline, so "structured is strongest" is **descriptive**, not statistically established. The 0.219 vs 0.125 gap is within the noise implied by the other intervals.

## 5. Repeat consistency

Conclusion correctness per repeat: baseline 0.188/0.062, structured 0.188/0.250, coverage 0.188/0.188, typed_extraction 0.000/0.062, typed_validation 0.000/0.062, typed_constrained 0.000/0.000. Typed arms are at the floor in both repeats; legacy arms vary but stay low. The qualitative conclusion (typed arms do not beat legacy) is robust across repeats; the exact legacy ordering is not.

## 6. Do the conclusions overstate the evidence?

Mostly no. The final report explicitly labels the result a "narrow negative result," states it is not proof typed extraction can never help, and lists NOT VERIFIED boundaries. Two qualifications are needed:

1. **"Bottleneck is model capability, not evaluator quality" is too strong as written.** The controls (Section 7) do not test the model and do not rule out evaluator leniency or strictness on model outputs. The claim should read: "the dominant observed bottleneck is model capability, with evaluator quality a residual, unquantified confound; schema complexity and a no-fallback architecture amplify the model weakness."
2. **"Structured strongest" is descriptive, not inferential** (no CI, small n). It should not be stated as a statistically established ranking.

## 7. What the controls establish and do not establish

- `deterministic_control` renders a template conclusion from observed records (no model, no facts). correct=1.000 shows the answer evaluator accepts the known-correct template. It does **not** exercise extraction, validation, or the model.
- `oracle_control` builds facts directly from hidden `typed_gold`, runs them through the **real validator**, and uses the gold answer. correct=1.000 and atomic recall 1.000 (31 accepted, 1 rejected) show the validator accepts gold facts and the answer evaluator accepts the gold answer.
- Therefore the controls establish an **evaluator ceiling**: given correct inputs, the pipeline scores 1.000. They do **not** establish that the evaluator correctly rejects all wrong model outputs (leniency) or accepts all valid paraphrases (strictness), nor do they test the model at all. A lenient evaluator would also pass the controls. Evaluator validity for arbitrary model outputs remains only partially verified.

## 8. Verdict

The reported metrics, denominators, CIs, and schema-failure handling are accurate and reproducible. The negative result is supported. The single overstatement is the unqualified "model not evaluator" bottleneck claim; with the Section 6–7 qualifications the conclusions are defensible. No Phase 12 result was modified during this audit.