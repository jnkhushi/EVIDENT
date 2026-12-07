# Phase 11 raw-output review

Run: `20261128T174733Z-affdd55f`  
Review type: analytical inspection of preserved outputs, not blinded human annotation and not post-hoc rescoring

## Review coverage

| Generation class | Count | Review treatment |
|---|---:|---|
| Initial generations | 80 | All final outputs inspected by arm and scenario |
| Repair generations | 27 | All inspected |
| Exact no-change repairs | 12 | Hash-identical to already inspected initial outputs |
| Changed repair pairs | 15 | Initial and repaired outputs compared directly |
| Total generations | 107 | Fully accounted for |
| Unique raw output strings | 69 | Inventoried with SHA-256 in `raw_output_inventory.json` |

The 80 final outputs comprise 20 baseline, 20 structured, 20 coverage, and 20 coverage-plus-verification units. Reviewing all changed initial/final pairs plus all hash-identical no-change repairs accounts for every preserved generation.

## Baseline findings

All 20 baseline outputs contained zero parsed claims and therefore zero task completions. Six conclusions were answer-correct under the typed rule evaluator:

- `sec-conflicting-auth`: both repeats.
- `sql-null-exclusion`: both repeats.
- `sql-join-duplicates`: both repeats.

Representative correct baseline content included the successful source IP `192.0.2.77`, the NOT IN/NULL exclusion with order 2 returned, and the join explanation containing 143 duplicate order IDs, 38 customers, and 5,100 rows.

The remaining baseline outputs omitted required specifics or introduced false facts. Because baseline prose did not produce parsed `ev-...` claim references, answer correctness and task completion diverged by design.

## Structured-output findings

All 20 structured units were schema-valid and all 20 met task completion, but all 20 were answer-incorrect. Representative errors included:

- `sec-lateral-admin`: named Bob rather than `svc-temp`, or denied privilege expansion despite the administrator record.
- `sql-policy-fallback`: confused the vacuum distractor with read-only policy enforcement and confused denied DROP behavior with SELECT behavior.
- `sql-insufficient-index`: invented a `day` index as the cause of the slow query.
- `sec-insufficient-user`: invented `host-e` as the launching user.
- `sec-staging-transfer`: omitted Carol and/or the exact 734003200-byte value.
- `sql-scan-stats`: omitted the tenant-index and 45-day statistics facts.
- `sql-join-duplicates`: put required numbers in a claim but omitted them from the conclusion.
- `sec-conflicting-auth`: omitted the required source IP from the conclusion.
- `sql-null-exclusion`: described the non-NULL order without explicitly identifying order 2.

These are substantive task-content failures, not schema failures. No generation approached the 384-token output cap.

## Coverage findings

Coverage repairs were attempted in 7 of 20 units. Four repairs were exact raw-output duplicates; all seven repairs increased token use. Changed repairs usually edited citations or wording rather than adding the missing task facts.

Examples:

- `sql-policy-fallback`: a repair changed the vacuum claim citation but preserved the false vacuum explanation.
- `sec-credential-task`: a repair removed a false “There is no evidence...” sentence but still omitted the scheduled-task claim.

Coverage therefore changed evidence accounting without reliably changing the conclusion.

## Coverage-plus-verification findings

All 20 units were repaired. Eight repairs were exact raw-output duplicates, and all 20 increased token use. Changed repairs sometimes introduced new grounding errors:

- `sql-insufficient-index` used malformed IDs such as `ev-sql-5_query` and `ev-sql-5_table` instead of hyphenated observed IDs.
- One repeat produced seven repetitive reporting-db/events claims without correcting the fabricated index conclusion.
- `sec-lateral-admin` retained the false Bob/Administrators interpretation.
- `sql-policy-fallback` retained the false vacuum explanation.
- `sec-staging-transfer` retained omission of the exact byte count.

One `sec-credential-task` repeat matched both required gold claims yet remained answer-incorrect because the conclusion added backup content and asserted there was no login or persistence activity after backup completion. This is direct evidence that claim accounting and conclusion correctness are different outcomes.

## Evaluator limitations observed during review

The review found no `potential_uncredited_full_match` attribution candidate. It found 70 supported-but-incomplete-or-mismatched candidates and one duplicate-gold-credit block. These labels are not automatic evaluator defects or passes.

Concrete strictness limitations include:

- `734,003,200` was not normalized to `734003200`.
- Forbidden-fact matching could flag irrelevant or dismissed distractor text.
- “The named user ... is not explicitly identified” was semantically an insufficiency statement but lacked an accepted refusal marker.
- One-to-one matching intentionally prevents duplicate credit, while bundled multi-fact statements can be difficult to credit.

No score was changed after this review. Any evaluator revision requires a new version and a complete rerun.

## Root-cause adjudication

| Layer | Evidence-supported conclusion |
|---|---|
| Model/task content | The 1.5B model often omits exact actors, values, orderings, and event relationships; it confuses distractors and fabricates on insufficient-evidence cases |
| Prompt/schema | The minimal schema enables completion, but combined prompt/contract changes reduce answer correctness relative to plain text; schema validity is not task understanding |
| Retrieval/SQL | Fixed scenario SQL works in 80/80 units; autonomous SQL is untested |
| Coverage | Slightly increases accounting but does not ensure relevant factual support |
| Verification/repair | Generic feedback and one bounded repair do not correct factual errors and can add malformed IDs, repetition, tokens, and latency |
| Evaluator | Major original defects were corrected and controls reach ceiling; residual lexical/normalization limitations remain |

The preserved raw outputs support a narrow negative result. They do not support a universal claim about coverage, larger models, or official benchmarks.
