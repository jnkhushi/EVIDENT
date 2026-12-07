# Evaluator v2 validation report (Gate 1)

Revision: `phase13`
Date: 2026-11-29
Status: **Gate 1 PASS** (evaluator v2 meets the predeclared acceptance criteria on the labeled battery).

## 1. What changed from the Phase 12 evaluator

`experiments/revisions/phase13/evaluator/evaluator_v2.py` (isolated; Phase 12 evaluator untouched):

- **Numeric/identifier normalization**: thousands separators stripped and case/underscore normalized in answer and field evaluation (not in provenance), so `734,003,200` == `734003200` and `Alice` == `alice`.
- **Context-aware forbidden detection**: a forbidden alias is flagged only when it appears in a clause that is **not negated**. "The backup was not observed" is not flagged; "backup was observed" is. This fixes the Phase 11/12 limitation where negated or corrective mentions were false positives.
- **Specific refusal requirement**: insufficient-evidence scenarios require the refusal to name the missing entity (e.g., "user"), not a bare "Insufficient evidence." A bare refusal on an insufficient scenario is scored incorrect; a specific gold refusal is correct.
- **Mode-consistent refusal**: answerable + refusal = false refusal (incorrect); insufficient + specific refusal = correct.
- Field matching v2 reuses the same normalization for subject/object/predicate.

## 2. Independent validation battery

`experiments/revisions/phase13/tests/test_evaluator_v2.py` builds an 82-case labeled battery from the 16 Phase 12 scenarios. Labels are assigned **by construction** (independent of the evaluator's own logic):

| Case kind | Count | Label | Purpose |
|---|---:|---|---|
| gold | 16 | correct | positive control (expected_answer) |
| numeric | 1 | correct | numeric reformat must still be correct |
| forbidden | 15 | incorrect | injected non-negation distractor must fail |
| negated | 15 | correct | negated distractor must not be flagged |
| wrongactor | 16 | incorrect | wrong subject must fail |
| refusal (answerable) | 16 | incorrect | false refusal must fail |
| refusal (insufficient) | 3 | correct | specific gold refusal must pass |
| barefusal (insufficient) | 3 | incorrect | non-specific refusal must fail |

Result: **82/82 agreements (100%)**.

Additional tests (all pass):
- `test_oracle_gold_answers_all_correct`: 16/16 gold answers correct.
- `test_deterministic_negative_controls_rejected`: non-negation distractor-only answers rejected.
- `test_numeric_and_identifier_normalization`, `test_field_match_normalizes_numbers`.

## 3. Acceptance criteria and result

Predeclared (before running): evaluator v2 must (a) agree with 100% of by-construction battery labels, (b) score all 16 oracle gold answers correct, (c) reject deterministic distractor-only negatives, (d) treat negated distractors as correct and bare insufficient refusals as incorrect. **All met.**

## 4. What the evaluator CAN establish

- Given a known-correct answer (gold/template), it scores 1.000 (ceiling).
- It correctly classifies the constructed positive/negative/adversarial battery, including numeric reformat, negation, wrong actor, and refusal specificity.
- It rejects distractor-only answers and non-specific refusals.

## 5. What the evaluator CANNOT establish

- **Semantic/open-world correctness** beyond the labeled battery. It is a rule-based lexical evaluator with normalization; it is not a semantic judge.
- **Gold quality**: it measures against the synthetic `expected_answer`/`answer_evaluation`/`typed_gold`. If the synthetic gold is wrong, the evaluator is wrong with it. The gold is human-authored synthetic, not independently adjudicated at scale.
- **Coverage of all model phrasings**: the battery is constructed, not an exhaustive sample of model outputs. A model output that is correct but phrased outside the alias sets could be scored incorrect (strictness), and a wrong output that happens to contain required aliases could be scored correct (leniency).
- **The oracle control is not proof of full validity**: it only shows correct inputs score 1.000. It does not test the model or rule out leniency/strictness on arbitrary outputs.

## 6. Residual limitations (carried forward)

- Alias lists are finite; paraphrase coverage is bounded.
- Negation detection is clause-heuristic (±clause), not full syntactic parsing.
- Forbidden matching remains lexical within a clause.
- No independent human adjudication of the 16 scenarios was performed; the battery labels are by construction.

## 7. Gate 1 decision

**PASS.** Evaluator v2 meets the predeclared acceptance criteria on the labeled battery and controls. It is more defensible than the Phase 12 evaluator (normalization + context-aware forbidden + specific refusal) but remains a rule-based evaluator with documented limits. Proceed to Gate 2 (joint performance floor). If the pilot later shows results hinge on evaluator strictness, that is reported as a limitation, not hidden.