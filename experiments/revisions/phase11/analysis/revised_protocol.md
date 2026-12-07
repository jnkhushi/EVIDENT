# Phase 11 revised experimental protocol

Status: approved for local execution within this revision. This protocol tests whether the research question is measurable; it does not assume the hypothesis is true.

## 1. Frozen revision and preservation

- Baseline source, results, manifests, model artifacts, and test evidence remain read-only.
- All new code, datasets, model downloads, traces, and reports stay under `experiments/revisions/phase11`.
- Every run records SHA-256 hashes for the harness, prompt/schema definitions, dataset files, model artifact, and result files.
- The original `tests/integration/test_llama_smoke.py` is not executed because it overwrites a preserved result artifact.

## 2. Capability gate

Before comparing arms, run four development-only probes on the candidate model:

1. Plain-text factual answer from one evidence record.
2. Minimal one-claim JSON with a required non-empty citation list.
3. Two-record JSON with one relevant record and one distractor.
4. Answerable-evidence refusal trap: the model must answer rather than refuse.

Proceed to the four-arm experiment only if at least three probes are schema-valid where applicable and at least two produce a correct cited answer. Probe items are not included in the evaluation set. If the gate fails, revise the minimal prompt once or evaluate the 3B fallback; do not interpret a floor-effect run as a mechanism result.

## 3. Controlled evaluation set

The revision dataset contains ten EVIDENT-authored synthetic scenarios:

- Six existing security/SQL scenarios copied without changing their evidence or gold claims.
- Four new edge scenarios: conflicting security evidence, insufficient security evidence, SQL null/exclusion semantics, and insufficient SQL evidence.
- Each scenario has three observed records, stable IDs, UTC timestamps, and a fixed retrieval SQL statement.
- Each scenario has two required claims and two required evidence records; the third record is a distractor or conflict record.
- Two scenarios require an explicit insufficiency conclusion. Refusal is correct only for those scenarios.
- Gold claims, support maps, expected answers, typed answer rules, and deterministic-control rules are hidden from all model prompts and repair feedback.

These are synthetic controlled fixtures, not ExCyTIn-Bench, DiagChain, Spider, BIRD, or any other official benchmark reproduction.

## 4. Four arms

| Arm | Initial contract | Coverage repair | Verification repair |
|---|---|---|---|
| `baseline` | Plain-text answer with bracketed evidence IDs | No | No |
| `structured` | Minimal JSON: conclusion, non-empty claims, optional dismissals | No | No |
| `coverage` | Same minimal JSON | Yes, at most one attempt | No |
| `coverage_verification` | Same minimal JSON | Yes, at most one attempt | Yes, same attempt |

Structured claims require local IDs, statements, and at least one evidence ID. Timeline and confidence are removed from the model-facing contract to reduce unnecessary 0.5–1.5B instruction burden. Dismissals remain optional and are scored separately.

All arms receive the same question, observed records in the same order, context length, token limit, temperature, and paired seed for a scenario/repeat. Repair history and every raw generation are preserved.

## 5. Deterministic controls

Two non-agent controls are reported separately from the four arms:

- **Extractive deterministic baseline:** uses scenario-specific extraction rules and observed record fields only. It does not read expected answers or gold claim text. It is a transparent lower-complexity baseline, not a language model.
- **Oracle ceiling:** constructs the gold conclusion and claims directly. It validates evaluator upper-bound behavior and is never presented as an agent result.

## 6. Coverage and attribution

- Required-evidence coverage counts unique valid citations or unique reasoned dismissals.
- Required-claim accounting requires citation overlap with the hidden support set.
- Citation validity means the ID is observed; it does not mean the statement is true.
- Typed claim matching additionally requires the statement to contain the scenario's required fact aliases, avoid its forbidden aliases, and cite intersecting support.
- Attribution precision is matched predicted claims / predicted claims.
- Attribution recall is uniquely matched required gold claims / required gold claims.
- Unsupported-claim, incorrect-citation, unknown-citation, duplicate-ID, and dismissal metrics are reported separately.

## 7. Conclusion correctness and refusal controls

Each scenario has hidden typed answer rules:

- required fact alias groups;
- forbidden fact aliases;
- optional fact-order constraints;
- answerable versus insufficient-evidence mode;
- explicit refusal markers.

A conclusion is correct only when all required facts are present, no forbidden fact is asserted, required order holds, and refusal behavior matches the scenario mode. A blanket refusal therefore fails all answerable scenarios. An insufficiency scenario passes only with an explicit insufficiency conclusion and no fabricated answer.

This remains rule-based evaluation, not human judgment. Reports must state that limitation.

## 8. Completion, resources, and repeats

- Task completion requires valid structure where applicable, a non-empty conclusion, at least one cited claim, and non-refusal for answerable scenarios.
- Record prompt/completion tokens, generation count, repair count, generation latency, retrieval latency, end-to-end latency, process RSS start/end/peak/delta, and CPU percent.
- VRAM remains `null` with a reason on this CPU-only host.
- Planned full run: ten scenarios, four arms, two repeats, temperature 0.2, fixed paired seeds, one repair maximum, 384 completion tokens, 2048 context, two CPU threads.
- Use 1,000 paired percentile-bootstrap resamples with a recorded seed.
- Report every repeat and aggregate means/rates. Confidence intervals describe resampling uncertainty only.

## 9. Predeclared comparisons

Primary outcome: conclusion correctness.

Secondary outcomes:

1. required-evidence coverage;
2. attribution precision and recall;
3. unsupported-claim rate;
4. incorrect-citation rate;
5. task-completion rate;
6. false-refusal rate on answerable scenarios;
7. total tokens, repairs, and latency.

Primary paired contrasts:

- `coverage` minus `structured`;
- `coverage_verification` minus `coverage`.

Baseline is reported for context and as a capability reference. Deterministic controls are not pooled with agent arms.

## 10. Failure taxonomy

Every failed unit receives one or more codes:

- `retrieval_error`
- `invalid_json`
- `schema_violation`
- `empty_claims`
- `unknown_evidence`
- `uncited_claim`
- `duplicate_claim_id`
- `unsupported_claim`
- `missing_required_claim`
- `incorrect_answer_fact`
- `forbidden_answer_fact`
- `false_refusal`
- `missed_refusal`
- `repair_no_change`
- `repair_token_amplification`
- `generation_error`

## 11. Interpretation rules

- Do not pool the first defective 0.5B pilot run with later runs.
- Do not interpret zero or N/A claim metrics as evidence that coverage works or fails.
- Do not claim factual attribution accuracy from citation-ID validity alone.
- Do not claim an official benchmark reproduction.
- If the capability gate fails, report the hypothesis as not testable on the available model and stop before a full four-arm run.
- If the gate passes but effects are imprecise, report the direction and uncertainty without claiming proof.
