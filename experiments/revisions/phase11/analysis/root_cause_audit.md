# Phase 11 negative-result root-cause audit

Audit date: 2026-11-28. Scope: all 24 units and all 48 raw generations in the three preserved 0.5B pilot runs, plus the separately preserved smoke artifact. The Phase 10 inventory remains unchanged.

## Executive finding

The pilot is a valid negative capability result, but not a valid test of the coverage hypothesis. Fixed SQL retrieval worked, and every structured response was schema-valid. The 0.5B model did not produce the requested factual-claim representation: natural-language baseline outputs copied evidence IDs, while structured outputs contained only a conclusion and sometimes timestamps. Coverage and verification then repeated the same output twice per unit, adding cost without changing behavior.

A separate evaluation defect inflated the first baseline run before the parser was corrected. The first run must not be pooled with the later two.

## Evidence inventory

| Item | Observed |
|---|---:|
| Preserved real-model runs | 3 |
| Scenario/arm units | 24 |
| Raw generations inspected | 48 |
| Unique raw strings | 4 |
| Initial generations | 24 |
| Repair generations | 24 |
| Repaired units | 12 |
| Repairs per repaired unit | 2 |
| Units with successful fixed SQL retrieval | 24/24 |
| Rows per SQL retrieval | 3 |
| Structured outputs schema-valid | 24/24 |
| Structured outputs with at least one claim | 0/24 |
| Structured outputs with a dismissal | 0/24 |
| Repaired units with changed raw output | 0/12 |

The four unique outputs were the two baseline evidence-ID lists and the two structured conclusion/timeline objects. Every initial response and repair for a given scenario/arm family was textually identical across all preserved runs.

## 1. Model limitations

### What the model appeared to understand

The credential response extracted several grounded details: Alice, source IP `192.0.2.10`, login time `2026-01-05T09:02:00+00:00`, and task name `UpdaterCheck` at `2026-01-05T09:07:00+00:00`. This is evidence of partial task and evidence comprehension.

The lateral-movement response was much weaker: `Lateral access and privilege expansion` plus the three evidence timestamps. It largely restated the question and did not identify the remote-service, administrator-group, or health-check relationships.

### What it did not do

- It did not decompose evidence into factual claims.
- It did not attach evidence IDs to statements.
- It did not produce reasoned dismissals.
- Baseline generation degenerated to copying the complete evidence-ID list.
- Repair did not induce a new behavior.

These are stable instruction-following/capability limitations under the tested prompt and deterministic decoding. Because all runs used temperature 0.0, they do not estimate stochastic variability.

## 2. Prompt, schema, and workflow defects

### The schema was not too syntactically demanding

All 24 structured generations validated. The problem was the opposite: `InvestigationOutput` required only a non-empty conclusion. Empty `claims`, `dismissals`, and `timeline` lists were valid, and confidence defaulted to 0.5. A response could therefore satisfy the schema while omitting the central research behavior.

### The single-shot task was too broad for the 0.5B model

One response was expected to perform evidence extraction, claim decomposition, citation assignment, temporal ordering, distractor dismissal, conclusion generation, and JSON serialization. The revised protocol should establish a minimal capable baseline before adding coverage enforcement, and should separate capability checks from reliability-mechanism checks.

### Repair was bounded but ineffective

The loop stopped after two repairs; it did not run indefinitely. However, every repaired unit emitted the same raw text on all three attempts.

Mean token use per unit was:

| Arm | Prompt tokens | Completion tokens | Total tokens | Generations |
|---|---:|---:|---:|---:|
| Structured | 457.5 | 132.5 | 590.0 | 1 |
| Coverage | 2017.5 | 395.5 | 2413.0 | 3 |
| Coverage + verification | approximately 2144 | 395.5 | approximately 2539.5 | 3 |

Coverage added approximately 1823 total tokens per unit over structured output. Verification feedback added approximately 126–128 tokens per unit over coverage. Latency also increased substantially, but host load makes cross-run latency comparisons noisy.

### SQL retrieval worked; autonomous tool use was not exercised

Every unit's fixed `scenario_sql` step returned the expected three controlled evidence records without error. This supports the deterministic retrieval path only. The main agent receives scenario-authored SQL; it does not ask the model to formulate SQL. Query-loop reliability, policy rejection of unsafe SQL, and retrieval adaptation remain **NOT VERIFIED**.

## 3. Coverage-specific failure modes

Coverage cannot account for claims that do not exist. All coverage and verification outputs had zero claims and zero dismissals, so coverage was correctly zero.

The dismissal pathway was never exercised. The pilot therefore says nothing about whether reasoned dismissals are genuine, whether required evidence can be dismissed to game the metric, or whether coverage improves conclusion correctness.

## 4. Evaluation defects and boundaries

### First-run baseline false positive

The first run (`20261128T163318Z-8bf0a98f`) scored both baseline units as coverage 1.0, claim accounting 1.0, attribution 1.0, and task completion 1.0. Its parser converted evidence-only text into a claim whose statement was the same evidence-ID list.

The parser was corrected at approximately 16:41 UTC, between the first and second run manifests. The identical raw baseline outputs in the later runs correctly produced zero claims, zero coverage, and zero task completion. The first run is not comparable and must be excluded from pooled conclusions.

### Lexical answer matching is incomplete

The credential scenario required the exact terms `alice` and `scheduled task`. The model mentioned Alice and `UpdaterCheck` but said the task “was scheduled to be created.” It was marked incorrect because the contiguous phrase `scheduled task` was absent. That is a strict lexical result, not a complete semantic judgment.

The inverse error is also possible: required terms can appear in a false or negated conclusion. The revised evaluator needs explicit typed answer facts, aliases, ordering constraints, and refusal/insufficiency checks.

### Citation and attribution labels overstate what is measured

- `citation_precision` currently means known observed ID, not factual support.
- `attribution_accuracy` gives claim-level credit for any overlap with any gold support ID.
- A false statement can therefore receive attribution credit if it cites a relevant record.
- `N/A` attribution when no claims exist is correct, not a scoring failure.

The revised protocol must distinguish citation validity, claim-to-evidence linkage, and statement-level factual correctness.

### Smoke-test mutation

`tests/integration/test_llama_smoke.py` writes `experiments/results/llama_smoke.json` whenever the real-model test executes. This changed a preserved artifact and explains a smoke-latency discrepancy. All Phase 11 model smoke outputs must be isolated under `experiments/revisions/phase11`.

## 5. Direct answers

1. **Why did all configurations fail?** The 0.5B model did not generate factual claim objects; coverage and verification could not repair an absent representation.
2. **Did the model understand the task?** Partially. It extracted several credential facts but did not reliably perform claim decomposition or citation.
3. **Was the prompt appropriate?** No. The response combined too many sub-tasks for this model.
4. **Was the schema too demanding?** Not syntactically. All structured outputs validated; the schema was too permissive about empty claims.
5. **Did SQL work?** Yes for fixed controlled retrieval, 24/24 units. Autonomous model-proposed SQL was not tested.
6. **Did the evaluator score correctly?** Not completely. The first baseline was inflated by a parser defect, and lexical/attribution semantics have limitations. Later zero structured scores agree with the raw outputs.
7. **Did coverage add failures?** It added token/latency amplification and ineffective repetition, not the initial absence of claims.
8. **Did repair loop?** No. It stopped at two repairs, but all 12 repaired units repeated identical output.

## 6. Research conclusion supported by the pilot

The hypothesis is **not tested meaningfully** by this pilot. A zero-capability baseline creates a floor effect: coverage cannot improve evidence utilization or conclusion correctness when no claims are generated. The pilot establishes a model/prompt capability failure and several evaluator defects; it does not establish that coverage enforcement is ineffective.

## 7. Required corrections before comparison

1. Freeze code, prompts, schema, dataset, decoding settings, and evaluator version per run.
2. Establish a model that completes a meaningful fraction of simple tasks without coverage.
3. Use a minimal, staged structured contract and capability probes.
4. Prevent empty claims, unsupported refusals, and citation-only text from counting as task completion.
5. Add typed answer-fact evaluation and refusal/insufficiency checks.
6. Separate retrieval success, claim generation, citation validity, factual support, conclusion correctness, and task completion.
7. Add an oracle ceiling and a non-agent deterministic baseline, clearly labeled as evaluator controls rather than agent results.
8. Record every raw generation and repair feedback in an immutable revision-local artifact.
9. Keep synthetic scenarios distinct from official benchmark reproductions.

## 8. NOT VERIFIED

- Autonomous model-proposed SQL correctness and policy behavior.
- Stochastic variability across random seeds or nonzero temperature.
- Statement-level factual correctness of generated claims, because no claims were generated.
- Dismissal quality or dismissal gaming.
- Any beneficial or harmful effect of coverage/verification on conclusion correctness.
- Official benchmark reproduction.
