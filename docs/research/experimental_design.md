# Experimental design

## Research question

Does programmatic evidence-coverage enforcement improve evidence utilization, attribution, task reliability, and inference efficiency in a small local tool-using language model?

## Four arms

| Arm | Generation contract | Coverage enforcement | Deterministic verification | Repair |
|---|---|---|---|---|
| `baseline` | Unconstrained natural-language investigation | No | No | No |
| `structured` | JSON Schema-constrained structured investigation | No | No | No |
| `coverage` | Structured investigation with explicit claims/dismissals | Yes, up to configured repair limit | Report only, not fed back | Coverage repair only |
| `coverage_verification` | Same structured contract | Yes | Yes; issues fed back | Coverage and verification repair |

“Original baseline” preserves a natural-language prompt and post-extracts a comparable output representation for scoring. The trace retains raw output and marks extraction failures. Structured arms use the same underlying question/evidence and decoding settings.

## Controlled inputs

Each scenario contains:

- a question and expected answer;
- observed evidence records with stable IDs, UTC timestamps, sources, and content;
- relevant and distractor evidence;
- a hidden gold claim catalog with supporting evidence IDs;
- required claim IDs and derived required evidence IDs;
- optional temporal-order constraints.

The prompt renderer receives only model-visible fields. Tests enforce that `expected_answer`, gold claim IDs/text/support maps, and required-evidence lists are absent from baseline, structured, and repair prompts.

## Evidence retrieval

Main experiment:

1. Load the scenario's controlled evidence set from DuckDB.
2. Give all four arms the same records in the same recorded order.
3. Do not let the model choose additional evidence in the main comparison.

Optional query-loop experiment:

1. Start with the question.
2. Permit a model-proposed read-only SELECT/WITH query.
3. Execute through the SQL policy, append observed records, and continue.
4. Report retrieval recall/precision separately from evidence utilization.

## Coverage definition

For each required claim:

- Predicted claim IDs are local labels (for example `M1`) and are never expected to match gold claim IDs.
- A gold required claim is accounted for when at least one unique predicted claim cites observed evidence that intersects its hidden support set.
- A required evidence item is covered when it is cited by a unique predicted claim or appears in a valid dismissal with a substantive reason.
- Duplicate references count once.
- Unknown IDs, conclusion-only mentions, empty lists, and claims without evidence do not count.
- Optional/distractor evidence is not required.
- `coverage = |covered required evidence| / |required evidence|`.
- `claim_accounting = |accounted required claims| / |required claims|`.

Dismissal is intentionally allowed because important evidence may be irrelevant to the specific question. Dismissal quality is flagged for review and reported separately; EVIDENT does not pretend a minimum string length proves a good reason.

## Deterministic verification

Checks include:

- JSON/Pydantic validity;
- known local claim-ID uniqueness and non-empty citations;
- known observed evidence IDs;
- non-empty citations for factual claims;
- claim-to-gold-support overlap;
- unsupported predicted claims;
- duplicate claim IDs and duplicate/conflicting dismissals;
- required claim presence;
- timestamp/timeline consistency when temporal constraints exist;
- dismissal of required evidence without replacement citation (allowed but reported);
- conclusion/expected-answer completion using scenario-specific rule metadata.

Verification produces typed issues with severity, claim/evidence references, and a pass/fail result. It never edits the model's conclusion silently.

## Metrics

### Evidence and attribution

- Retrieval precision: observed evidence that belongs to a gold support set / all observed evidence.
- Retrieval recall: observed evidence that belongs to a gold support set / all gold-supported evidence.
- Required-evidence coverage.
- Required-claim accounting.
- Citation precision: cited IDs that are valid known observed evidence / all cited IDs.
- Citation recall: required evidence cited / required evidence.
- Attribution accuracy: predicted claims with at least one gold-supporting citation / predicted factual claims.
- Unsupported-claim rate: factual claims with no valid citation / factual claims.
- Incorrect-citation rate: claims whose citations are known but disjoint from gold support / cited claims.
- Unknown-citation rate.
- Dismissal count and dismissal rate.

### Task quality

- Schema-valid rate.
- Verification pass rate.
- Task-completion rate (non-empty valid conclusion plus configured required output fields).
- Expected-answer correctness using explicit scenario rules; reported as rule-based, not human judgment.
- Temporal-order accuracy where applicable.

### Efficiency and resources

- Prompt tokens, completion tokens, total tokens from backend usage.
- Generation count and repair-attempt count.
- End-to-end latency, generation latency, retrieval latency, verification latency.
- Process RSS delta/peak via `psutil`.
- Throughput as completed scenarios per second and output tokens per second where token counts are real.
- VRAM: `null` plus reason on this CPU-only host.
- Fixture token values are labeled estimates and excluded from LM token-efficiency claims.

## Repeats and uncertainty

- Record a fixed decoding seed per run.
- Use configurable repeats (default planned: three for LM experiments if runtime permits).
- Report every repeat and aggregate mean/median.
- Use percentile bootstrap confidence intervals with a recorded seed and resample count.
- Report paired differences by scenario/repeat where possible.
- Do not interpret confidence intervals as correcting design bias.

## Reproducibility manifest

Each run records:

- run ID, UTC start/end, host/platform/Python information;
- package versions and backend/model metadata;
- config, dataset, and scenario SHA-256 hashes;
- model file byte size and SHA-256 when present;
- seed, temperature, context length, thread count, token limit;
- arm definition and repair limit;
- per-scenario traces, failures, metrics, and resource samples;
- command entry point and result-file hashes.

## Reporting rules

- Synthetic fixtures and official-benchmark subsets are separate result groups.
- No missing measurement is converted to zero.
- Failed runs remain in the result inventory.
- Figures/tables are generated from machine-readable results, never hand-entered.
- Any criterion not completed is marked NOT VERIFIED with the blocker.
