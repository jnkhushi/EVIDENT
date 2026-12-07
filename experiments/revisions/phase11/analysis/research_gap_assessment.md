# Phase 11 research-gap assessment

## Current evidence boundary

Phase 11 provides a controlled negative result for one 1.5B quantized model, one prompt family, one deterministic verifier, one repair policy, and ten synthetic scenarios with two repeats each. It is stronger than the preserved 0.5B pilot because a capability gate passed, controls reached the evaluator ceiling, all 80 units completed execution, and every raw generation was preserved.

It is not an official benchmark reproduction and does not establish external validity.

## Gap register

| Area | What Phase 11 establishes | Remaining gap | Required next evidence |
|---|---|---|---|
| External validity | Four-arm behavior on controlled synthetic security/SQL cases | Ten authored scenarios may not represent real investigations | Larger scenario suite, real or officially licensed corpora, independent annotation |
| Model capability | 1.5B can produce schema-valid cited outputs and pass simple probes | Frequent actor/event confusion, omission, distractor contamination, and fabrication | Stronger model or decomposed extraction protocol; capability probes matched to actual task difficulty |
| Prompt and schema | Minimal contract raises completion from 0.000 to 0.800 | Baseline and structured arms change both prompt and output contract; all structured answer correctness is 0.000 | Factorial prompt/schema ablation; conclusion generation separated from claim extraction |
| Retrieval | Fixed scenario SQL succeeds 80/80 with recall 1.000 and precision 0.667 | No model-proposed SQL, embedding retrieval, large corpus, or retrieval failure conditions | Retrieval-only benchmark and autonomous-query evaluation |
| Evidence utilization | Coverage rises from 0.750 to 0.800/0.850 | Attribution P/R remain low; citing evidence does not ensure factual support | Typed extraction, semantic support checks, human adjudication sample |
| Conclusion correctness | No structured arm answers correctly; six baseline answers are correct but unclaimed | Claim extraction and conclusion synthesis are not aligned | Generate conclusions only from accepted claims; verify every conclusion fact against claims/evidence |
| Deterministic verification | Controls reach 1.000 and no potential full-match attribution false negatives were found | Lexical aliases, numeric formatting, forbidden-term context, and refusal markers remain strict | Normalization, context-aware contradiction handling, adjudicated evaluator revision |
| Repair | All 27 repairs increase token use; 12 are exact no-change outputs | Generic feedback does not identify a reliable corrective action and can introduce malformed IDs | Issue-specific repair, no-change stopping, citation-format constraints, correction-success metric |
| Statistical inference | Twenty paired units per contrast; primary observed differences are zero | Degenerate zero-width intervals, small discrete sample, no power analysis, many secondary metrics | Predeclared primary endpoint, sample-size planning, more repeats/scenarios, multiplicity control |
| Run variability | Same unit seed and paired scenario/repeat keys across arms | One run and one temperature setting; prompt length can alter sampling trajectories | Multiple independent runs and temperature/seed sensitivity analysis |
| Benchmark reproducibility | DiagChain package, official aggregate tables, Figure 4, auxiliary artifacts, and heuristic smoke reproduce | Full official model reruns require a very different GPU host; ExCyTIn needs Docker and judge/agent services | Access to compatible hardware/services, or explicitly labeled modified diagnostics |
| Resources | 1.5B Q4_K_M runs at about 1.1 GiB mean peak RSS | 3B/7B and GPU behavior unmeasured; host memory pressure remains | Memory-safe capability tests and license review before larger downloads |
| Dependency security | Full `pip-audit` executed and failure preserved | Transitive `diskcache 5.6.3` is affected by PYSEC-2026-2447; OSV lists no fixed version | Track upstream fix, avoid disk-cache use, restrict cache write access, and rerun audit after a safe dependency update |
| Human evaluation | Rule-based typed evaluator and analytical raw-output review | No blinded independent human annotation or inter-annotator agreement | Double-reviewed sample, adjudication ledger, agreement statistics |

## Evaluator-specific gaps

The revision corrected the original empty-claim schema problem, lexical answer-term shortcut, and any-support attribution shortcut. Deterministic and oracle controls both reach 1.000, and refusal gaming is penalized. The final raw audit found zero `potential_uncredited_full_match` attribution candidates and one duplicate-credit block.

Remaining limitations are real but should not be used for post-hoc rescoring:

- Numeric matching does not normalize comma-formatted values such as `734,003,200`.
- Forbidden-fact matching can penalize irrelevant or explicitly dismissed distractor mentions.
- A semantically reasonable insufficiency statement can fail if it lacks a listed refusal marker.
- One-to-one claim matching intentionally blocks duplicate credit but can under-credit bundled statements.
- Typed aliases are still lexical and do not establish general semantic equivalence.

A follow-up evaluator revision must be versioned, tested against a frozen adjudication set, and rerun across all arms. It must not be tuned only to make the enhanced arms pass.

## Retrieval and workflow gaps

Every scenario used a fixed, scenario-specific SQL query that returned three observed records. This isolates utilization from retrieval, which is useful for the current question, but it leaves the agent's ability to formulate SQL untested. Retrieval precision of 0.667 reflects one deliberate distractor per scenario; it is not a real-corpus retrieval score.

The repair workflow has a hard maximum of one attempt and feedback that identifies missing evidence, schema errors, or verification issue codes without revealing gold answers. That protects against leakage but gives the model limited guidance. Raw outputs show that repairs often edit citations or prose while preserving the underlying factual mistake.

## Statistical interpretation gap

The predeclared primary contrasts compare coverage with structured output and coverage plus verification with coverage. All observed answer-correctness and completion differences are zero. Bootstrap intervals of `[0, 0]` result from resampling constant paired differences and must not be interpreted as proof of equivalence.

Coverage differences of 0.050 have intervals that include zero. Cost differences are positive with intervals above zero. The unsupported-claim increase under verification is a possible harm signal, but sparse events and secondary exploratory comparisons limit its strength.

## Minimum evidence for a meaningful follow-up

1. Freeze and independently review a larger typed scenario set before model execution.
2. Separate evidence-to-fact extraction from conclusion synthesis.
3. Require conclusion facts to be traceable to accepted claims and observed evidence.
4. Version and validate evaluator normalization without using run outcomes as tuning labels.
5. Add issue-specific repair and stop when a repair is textually unchanged.
6. Run prompt/schema ablations and more than one independent model run.
7. Measure autonomous retrieval separately from fixed retrieval.
8. Use a stronger model only after a memory/license check and a task-matched capability gate.
9. Predeclare primary endpoints and sample-size rationale.
10. Label every synthetic, modified, partial, and official reproduction class explicitly.

## Claims that remain supportable

- The original 0.5B pilot did not meaningfully test the coverage hypothesis.
- The 1.5B model can complete the structured contract on answerable cases.
- Coverage enforcement slightly increases evidence accounting in this sample.
- Coverage and verification did not improve answer correctness in this sample.
- Repairs substantially increased tokens and latency without correcting conclusions.
- The research hypothesis is not supported by this run.

## Claims that remain unsupported

- Evidence coverage is universally ineffective.
- Coverage can never improve a more capable system.
- The enhanced arms are equivalent to the structured arm in the population.
- The evaluator is free of all defects.
- The controlled experiment reproduces DiagChain or ExCyTIn.
- The hypothesis is proven or broadly refuted.
