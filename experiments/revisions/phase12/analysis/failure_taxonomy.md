# Phase 12 failure taxonomy

Run: `phase12-full-20261129T131939Z-6e515d62`
Synthetic controlled experiment; not an official benchmark.

Counts are over all 192 units. A unit may carry multiple codes. The machine-readable source is `audit_phase12-full-20261129T131939Z-6e515d62.json` (`failures` block); this document interprets it.

## 1. Metric failure codes

| Code | Count | Meaning |
|---|---:|---|
| incorrect_answer_fact | 156 | Required answer fact missing or wrong |
| incomplete_atomic_facts | 93 | Extracted facts did not cover all gold facts |
| task_not_completed | 88 | No completed, mode-correct answer |
| false_refusal | 44 | Refused an answerable scenario |
| forbidden_answer_fact | 38 | Distractor/forbidden fact asserted |
| temporal_order_error | 32 | Required ordering violated |
| facts_rejected | 39 | At least one extracted fact rejected by validator |
| missed_refusal | 26 | Failed to refuse an insufficient-evidence scenario |
| conclusion_support_violation | 13 | Constrained conclusion not supported by accepted facts |
| schema_violation | 3 | Output failed schema validation (truncation) |

The dominant failures are content failures (incorrect/missing answer facts, incomplete atomic facts), not syntax failures. Only 3 units failed schema validation.

## 2. Validation issue codes (typed arms)

| Code | typed_validation | typed_constrained | Meaning |
|---|---:|---:|---|
| predicate_event_incompatible | 10 | 10 | Predicate not allowed for the cited event type |
| duplicate_fact | 6 | 6 | Duplicate fact signature |
| event_type_unsupported | 5 | 5 | fact_type not supported for the event |
| actor_identity_mismatch | 3 | 2 | Subject is not the actor in the cited record |
| subject_not_grounded | 3 | 3 | Subject absent from cited values |
| object_not_grounded | 2 | 3 | Object absent from cited values |
| provenance_not_cited | 2 | 0 | Cited evidence lacks a provenance quote |
| timestamp_mismatch | 1 | 1 | Cited timestamp differs from record |

Rejected facts are retained and inspectable; they are never silently dropped. The validator is lexical and rule-based, so these codes identify observed layers, not automatic proof of root cause.

## 3. Support issues (typed_constrained)

| Issue | Count |
|---|---:|
| unsupported_conclusions | 13 |
| ungrounded_value_issues | 33 |
| unknown_fact_ids | 1 |
| nonaccepted_fact_ids | 0 |

Constrained conclusions frequently named values not present in the accepted facts (33 ungrounded value issues across 13 unsupported conclusions), or cited an unknown fact id once. The support verifier caught these and downgraded them to visible insufficient-evidence conclusions rather than counting them as correct.

## 4. Schema failures (3, retained)

All three are `sec-staging-transfer` repeat 2 in `typed_extraction`, `typed_validation`, and `typed_constrained`. The shared seeded extraction hit the frozen 512-token cap and was truncated mid-fact (completion_tokens=512, output ends inside a `provenance` array). The recovery parser surfaced the first complete sub-object, so the reported errors (`'facts' is a required property`, fact fields unexpected) describe the truncated shape rather than a distinct model mistake. The truncation is a genuine budget/capability limitation; the cap was not raised to force a pass.

## 5. Runner failures

None. All 192 units executed without exception.

## 6. Interpretation

The unresolved model failure modes are:

1. **Multi-fact extraction**: the model omits required facts and produces incomplete atomic sets (93 incomplete, 156 incorrect-answer).
2. **Actor/target separation**: subject/actor swaps and ungrounded subjects/objects (actor_identity_mismatch, subject/object_not_grounded).
3. **Distractor rejection**: forbidden facts asserted (38) and distractor records laundered into claims.
4. **Exact value/timestamp copying**: timestamp mismatches and numeric/identifier drift.
5. **Conclusion synthesis**: conclusions introduce facts absent from accepted facts (33 ungrounded values) or refuse answerable cases (44 false refusals).
6. **Generation length**: one 512-token truncation removed a scenario's typed extraction.

These are capability and task-complexity limits of the 1.5B model under the frozen contract, not evaluator defects: the deterministic and oracle controls reach 1.000 on the same evaluator.