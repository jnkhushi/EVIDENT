# EVIDENT Phase 11 final report

Run: `20261128T174733Z-affdd55f`  
Report date: 2026-11-29  
Status: **completed controlled experiment; narrow negative result**

## 1. Executive conclusion

Phase 11 meaningfully improves on the original 0.5B pilot, but it does **not** support the claim that evidence-coverage enforcement improves conclusion correctness.

The 1.5B model passed a capability gate, produced schema-valid cited outputs, and completed all answerable scenarios under the structured contract. However:

- All three structured arms scored **0.000 answer correctness**.
- Coverage increased evidence accounting from 0.750 to 0.800, with a paired difference of 0.050 and 95% CI `[-0.125, 0.250]`.
- Coverage plus verification increased accounting to 0.850, with a paired difference of 0.050 and 95% CI `[-0.100, 0.200]`.
- Neither primary answer-correctness nor completion contrast showed any observed paired improvement.
- Verification introduced an unsupported-claim rate of 0.080 and substantial repair cost.
- No unit was both task-completed and answer-correct.
- The plain-text baseline produced six correct conclusions but zero parsed claims, so it did not meet task completion.

The supported conclusion is narrow: **for this 1.5B model, prompt, verifier, repair policy, and synthetic dataset, coverage and verification did not improve actual conclusion correctness.** The result does not prove that coverage can never help a stronger model or a better semantic verification system.

The next phase should establish correct evidence-to-fact extraction and conclusion synthesis before adding more reliability features.

## 2. Deliverable map

| Required output | Preserved artifact |
|---|---|
| Negative-result root-cause synthesis | This report; `root_cause_audit.md`; `raw_output_review.md` |
| Improved experimental protocol | `revised_protocol.md`; `protocol_addendum.md` |
| Updated model feasibility | `model_feasibility.md`; `model_feasibility_addendum.md` |
| Baseline versus enhanced comparison | `baseline_vs_enhanced.md` |
| Failure taxonomy | `run_20261128T174733Z-affdd55f/failure_taxonomy.md` and `.json` |
| Unit-level audit | `run_20261128T174733Z-affdd55f/unit_audit.json` |
| Every raw generation | `run_20261128T174733Z-affdd55f/raw_output_inventory.json` |
| Research-gap assessment | `research_gap_assessment.md` |
| Revised research conclusion and next phase | Sections 9–11 of this report |
| Official benchmark reproducibility | `benchmark_reproducibility.md` and `.json` |
| Final automated verification | `../artifacts/final_checks.json` and `../artifacts/final_inventory.json` |
| Failed dependency audit | `dependency_audit_addendum.md` |

Earlier evidence was preserved rather than overwritten. New synthesis documents reference the original pilot, the Phase 11 run, and the benchmark assessments.

## 3. Preservation and integrity

The Phase 10 baseline remained the preservation target throughout Phase 11:

- 110 inventoried files.
- 497,889,606 bytes.
- Baseline inventory SHA-256: `3a2dbc7b479e262fc2fde73dc8c38ec05191551a59cdbc9d99145a3ca04ea31e`.
- Original source, pilot results, manifests, model artifacts, tests, wheel, source distribution, and dashboard evidence were not overwritten.

The final verifier rechecks the baseline before and after regression tests, verifies the 1.5B model hash, and live-revalidates the Phase 11/DiagChain inventory. The authoritative automated status is `../artifacts/final_checks.json`; a missing or failed check must be treated as **NOT VERIFIED**, not as a pass.

No Git initialization, staging, commit, remote configuration, push, paid service, public exposure, Docker installation/start, or unrelated destructive action was performed.

Final automated outcome: baseline preservation passed before and after testing; Ruff, formatting, lockfile, and all 107 selected tests passed. The dependency audit **failed** because transitive `diskcache 5.6.3` is affected by PYSEC-2026-2447 and OSV lists no fixed version. The advisory and EVIDENT exposure boundary are documented in `dependency_audit_addendum.md`. The overall final inventory therefore records `verification_pass: false`; this report does not convert the failed audit into a pass.

## 4. What the original pilot established

The preserved 0.5B pilot contained three runs, 24 units, and 48 raw generations. Only four unique output strings appeared.

Measured findings:

- All 24 SQL retrieval steps succeeded and returned three rows.
- All structured outputs were schema-valid.
- Every structured output had zero claims and zero dismissals.
- Twelve units received two repairs each.
- No repaired unit changed its raw output.
- Mean tokens per unit were 590.0 for structured output, 2,413.0 for coverage, and about 2,539.5 for coverage plus verification.

The pilot therefore established a capability floor and several workflow/evaluator defects. It did not meaningfully test whether coverage improves conclusion correctness because the model never produced the claims required by the task.

## 5. Phase 11 experimental design

### Controlled dataset

- Ten synthetic security/SQL scenarios.
- Fifteen evidence records per domain file.
- Three observed records per scenario, including one distractor.
- Two typed required claims per scenario.
- Hidden answer facts, forbidden facts, claim aliases, support maps, and insufficiency metadata used only by the evaluator.
- Legacy lexical `required_answer_terms` removed from scenario metadata.
- No expected answer or gold claim text placed in model prompts or repair feedback.

### Model and gate

- Qwen2.5-1.5B-Instruct Q4_K_M, Apache-2.0.
- 1,117,320,736 bytes.
- SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`.
- CPU-only llama.cpp, two threads, 2048-token context.
- Capability gate passed: three valid applicable probes and three correct cited probes.

The plain-text capability probe was semantically correct but used a `probe-...` ID that the existing `ev-...` parser did not recognize. That probe failure was preserved; the gate passed on the three structured probes.

### Arms

1. **baseline** — plain-text answer with no parsed structured claims.
2. **structured** — minimal JSON contract requiring at least one cited claim.
3. **coverage** — structured output plus coverage check and at most one repair.
4. **coverage_verification** — structured output plus coverage, typed answer checks, deterministic verification, and at most one repair.

All arms received the same fixed SQL retrieval results for a scenario.

### Controls and statistics

- Deterministic extractive control: answer correctness 1.000, completion 1.000, coverage 1.000.
- Oracle ceiling: 1.000 on the same metrics.
- Refusal-only control: answer correctness 0.000, false refusal 0.800.
- Ten scenarios × two repeats × four arms = 80 units.
- Predeclared primary metrics: answer correctness and task completion.
- Predeclared primary contrasts: coverage versus structured; coverage plus verification versus coverage.
- 1,000 paired bootstrap resamples, seed 5511.

### Execution integrity

- 80/80 planned units observed and scored.
- Zero execution failures.
- Every unit wrote a checkpoint.
- Dataset, model, harness, run-order, retrieval, and result hashes preserved.
- 107 raw generations preserved, representing 69 unique output strings.
- All 80 final outputs and all 15 changed repair pairs reviewed; the remaining 12 repair outputs were exact hash-identical duplicates.
- No model result was rescored after inspection.

## 6. Final measured results

| Arm | Coverage | Attribution P | Attribution R | Unsupported | Incorrect citations | Completion | Answer correct | False refusal | Missed refusal | Total tokens | Latency s | Repairs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0.000 | N/A | 0.000 | N/A | N/A | 0.000 | 0.300 | 0.000 | 0.200 | 384.200 | 9.853 | 0.000 |
| structured | 0.750 | 0.200 | 0.125 | 0.000 | 0.117 | 0.800 | 0.000 | 0.000 | 0.200 | 472.400 | 27.878 | 0.000 |
| coverage | 0.800 | 0.113 | 0.075 | 0.000 | 0.104 | 0.800 | 0.000 | 0.000 | 0.200 | 735.450 | 39.780 | 0.350 |
| coverage_verification | 0.850 | 0.078 | 0.125 | 0.080 | 0.075 | 0.800 | 0.000 | 0.000 | 0.200 | 1248.700 | 65.025 | 1.000 |

Outcome crosstab:

- 26 units: not completed and answer-incorrect.
- 6 units: not completed and answer-correct.
- 48 units: completed and answer-incorrect.
- 0 units: completed and answer-correct.

All six correct answers came from baseline prose for `sec-conflicting-auth`, `sql-null-exclusion`, and `sql-join-duplicates`, both repeats. Those outputs contained no parsed claims.

### Paired primary contrasts

| Metric | Contrast | Mean difference | 95% CI |
|---|---|---:|---:|
| answer_correct | coverage − structured | 0.000 | [0.000, 0.000] |
| answer_correct | coverage_verification − coverage | 0.000 | [0.000, 0.000] |
| task_completed | coverage − structured | 0.000 | [0.000, 0.000] |
| task_completed | coverage_verification − coverage | 0.000 | [0.000, 0.000] |

These zero-width intervals arise because every observed paired difference was zero. They describe the sample and **do not prove equivalence**.

### Cost and harm signals

- Coverage versus structured: +263.050 total tokens, 95% CI `[123.350, 396.450]`; +11.903 s latency, 95% CI `[4.576, 19.605]`.
- Coverage plus verification versus coverage: +513.250 total tokens, 95% CI `[373.900, 660.650]`; +25.244 s latency, 95% CI `[17.755, 33.502]`.
- Coverage plus verification versus coverage: +0.080 unsupported-claim rate, 95% CI `[0.000, 0.198]`.
- Attribution precision did not improve; recall changes were small and uncertain.

### SQL and retrieval

- SQL steps: 80; failures: 0.
- Every query returned three rows.
- Retrieval recall: 1.000 in every arm.
- Retrieval precision: 0.667 in every arm because one record per scenario was a distractor.
- Mean SQL latency: 110.879 ms.

The fixed SQL workflow functioned. The experiment does not test autonomous model-proposed SQL.

### Repair behavior

| Arm | Repaired units | Exact no-change repairs | Token-amplified repairs | Mean total tokens |
|---|---:|---:|---:|---:|
| baseline | 0 | 0 | 0 | 384.2 |
| structured | 0 | 0 | 0 | 472.4 |
| coverage | 7 | 4 | 7 | 735.5 |
| coverage_verification | 20 | 8 | 20 | 1248.7 |

Phase 11 used a hard one-repair cap, so there was no unbounded repair loop. The observed defect is ineffective and costly repair, not runaway iteration.

## 7. Answers to the root-cause questions

### Why did the configurations fail?

“Failure” has two distinct meanings across phases:

- In the 0.5B pilot, structured task completion failed because claims and dismissals were empty.
- In Phase 11, structured completion succeeded on answerable cases, but conclusion correctness failed in every structured unit.

The dominant Phase 11 problem is therefore not JSON syntax or SQL execution. It is conversion of observed evidence into exact task facts and then into a correct conclusion.

### Did the model understand the task?

Partially. It understood the output contract, cited observed IDs, completed answerable scenarios, and passed simple capability probes. It did not reliably preserve exact actors, values, event ordering, or distinctions between relevant evidence and distractors. It also fabricated explanations when evidence was insufficient.

Schema-valid cited output is evidence of partial instruction following, not reliable task understanding.

### Was the prompt appropriate for a small model?

The minimal prompt was sufficient to elicit non-empty cited claims, unlike the original 0.5B prompt. It was not sufficient for reliable multi-fact extraction and conclusion synthesis. The plain-text baseline sometimes answered correctly, while the structured arms completed but answered incorrectly. Because the baseline and structured arms differ in both prompt and output contract, the run cannot attribute that difference to schema alone.

### Was the output schema too demanding?

Not as a validity barrier in this run:

- Every structured output was schema-valid.
- No generation approached the 384-token completion cap.
- The largest repair prompt was 736 tokens, below the 2048-token context.
- Empty claims were prevented by `minLength=1`.

The remaining burden is cognitive/task complexity, not observed syntax failure or truncation. A prompt/schema factorial ablation is still needed to isolate the correctness reduction.

### Did the SQL workflow function?

Yes for the tested path. Fixed scenario SQL succeeded in all 80 units and supplied the intended evidence. Retrieval utilization and attribution were poor despite successful retrieval. Autonomous SQL formulation remains untested.

### Did the evaluator score correctly?

The revision corrected major original defects:

- Empty claim arrays no longer validate under the minimal contract.
- Lexical `required_answer_terms` no longer determine answer correctness.
- Attribution requires typed statement matching and gold-supporting citation overlap.
- Deterministic and oracle controls reach 1.000.
- Refusal-only behavior is penalized.
- No potential full-match attribution false negative was found in the final audit.

Residual evaluator limitations remain: numeric comma formatting, context-insensitive forbidden terms, explicit refusal markers, lexical aliases, and one-to-one claim matching. These are reported limitations, not grounds for post-hoc rescoring.

### Did coverage introduce additional failure modes?

Yes. Coverage increased accounting slightly but did not improve attribution precision or answer correctness. Under verification, repairs introduced malformed IDs such as `ev-sql-5_query`, repetitive claims, and unsupported statements. Citation presence was repeatedly mistaken by the model for factual relevance.

### Did repair feedback cause loops or excessive token use?

The original 0.5B pilot showed two-repair loops with no raw-output change. Phase 11 bounded repair to one attempt, avoiding runaway loops, but all 27 repairs increased token use and 12 were exact no-change outputs. Generic feedback led to citation/prose edits rather than factual correction.

## 8. Root-cause separation

| Layer | Measured evidence | Reasoned interpretation |
|---|---|---|
| Model/task content | Exact facts omitted; wrong actors/events; distractor contamination; fabricated insufficiency explanations | The 1.5B model has limited reliable multi-fact extraction and synthesis capability |
| Prompt/schema | Structured completion 0.800; structured answer correctness 0.000; baseline answer correctness 0.300 | The combined structured prompt/contract improves formal completion but not correctness; causal component is not isolated |
| Retrieval/SQL | 80/80 successful queries, recall 1.000 | Retrieval is not the observed bottleneck for fixed queries |
| Coverage | Accounting 0.750 → 0.800 → 0.850; attribution remains low | Accounting evidence IDs is weaker than establishing factual support |
| Verification/repair | 27 token-amplified repairs, 12 no-change repairs, malformed IDs, unsupported claims | Generic deterministic feedback is not sufficient to correct semantic errors |
| Evaluator | Controls at ceiling, zero potential full-match attribution misses, residual lexical strictness | Major scoring defects were reduced, but the evaluator is not a general semantic judge |

Failure codes identify the observed layer, not automatic proof of root cause. Raw-output review was required for this separation.

## 9. Revised research conclusion

### Hypothesis status

**Not supported by this run.**

More precisely:

- **Coverage → evidence accounting:** small positive point estimates, but both primary coverage intervals include zero.
- **Coverage → conclusion correctness:** no observed improvement; all structured arms scored zero.
- **Deterministic verification → correctness:** no observed improvement; unsupported claims and cost increased.
- **Refusal → artificial reliability:** prevented by the insufficiency scenarios and refusal-only control.

The result should not be described as proof that evidence coverage is ineffective in general. The sample is small and synthetic, the model is modest, the verifier is lexical, and retrieval is fixed. It is also not merely inconclusive: within this executed design, the enhanced mechanisms failed to improve the actual target outcome and added measurable cost.

### Refined research question

A more testable question for the next phase is:

> Can a system first extract exact, evidence-supported typed facts and then generate conclusions only from those accepted facts, such that coverage enforcement improves correctness rather than merely increasing citations?

This separates the prerequisite content-generation problem from the reliability-accounting problem.

## 10. Official benchmark reproducibility

### DiagChain

Pinned source: commit `60e04064f9b3cf59505ee159379cf851956b8394`.

Completed:

- Official package verification passed for 1,657 manifest files.
- Official RQ1–RQ4 tables reproduced and cross-checked.
- Official Figure 4 reproduced.
- Official auxiliary C0/C1 artifacts and paired bootstrap reproduced.
- Official 37-test unit suite passed.
- Official heuristic `python-demo` smoke ran with zero model/controller calls.

Not completed:

- Full official model reruns. The published environment uses dual Xeon Gold 6430 CPUs, 503.5 GiB RAM, and eight RTX 4090 GPUs, unlike this CPU-only host.
- Modified local-model DiagChain diagnostics were not run.

The tiny heuristic smoke metrics are properties of that smoke configuration, not official LLM benchmark performance.

### ExCyTIn-Bench

Requirements and blockers were documented, but no official evaluation was run:

- Eight MySQL containers and large database volumes.
- Docker Compose.
- Azure OpenAI or a compatible judge/agent endpoint.
- Current host has no Docker client/daemon.
- No permissible paid endpoint was configured.

No ExCyTIn dataset or result is represented as an official reproduction.

## 11. Recommended next development phase

The next phase should **not** add another coverage feature. It should establish a joint completion-and-correctness baseline.

### Priority 1: Correct fact extraction

- Decompose each scenario into typed extraction slots such as actor, action, object, value, timestamp, and ordering.
- Use deterministic extractors for exact numeric/identifier facts where feasible.
- Require each extracted fact to cite the observed evidence span or record that contains it.
- Evaluate extraction separately from prose generation.

### Priority 2: Conclusion synthesis from accepted facts

- Generate the conclusion only from accepted claims.
- Prevent the conclusion from introducing facts absent from those claims.
- Add a deterministic check that every required conclusion fact is traceable to accepted evidence-backed claims.
- Treat claim coverage and conclusion correctness as separate endpoints.

### Priority 3: Evaluator v2

- Normalize numeric formatting and identifiers.
- Make forbidden-fact matching context-aware.
- Broaden insufficiency/refusal recognition without rewarding bare uncertainty.
- Version the evaluator and freeze an independently adjudicated scenario set.
- Rerun all arms under the new evaluator; do not rescore only favorable cases.

### Priority 4: Repair redesign

- Stop immediately on exact no-change output.
- Provide issue-specific feedback tied to the predicted statement and observed evidence.
- Constrain evidence-ID syntax deterministically.
- Measure whether repair changes the factual answer, not only schema or citations.
- Compare no repair, one targeted repair, and a bounded multi-step protocol.

### Priority 5: Stronger validation

- Expand the scenario set before the next confirmatory run.
- Add prompt/schema factorial ablations.
- Run multiple independent seeds/repeats and predeclare sample-size rationale.
- Test autonomous retrieval separately.
- Consider a 3B model only after memory and license checks and a task-matched capability gate.
- Attempt official benchmarks only when their actual hardware/service requirements are available.

### Exit gate before revisiting coverage

Do not judge the reliability mechanism again until a structured baseline produces at least some units that are **both completed and answer-correct**, with extraction and conclusion metrics reported separately. Phase 11 did not establish that joint baseline.

## 12. NOT VERIFIED boundaries

The following remain explicitly unverified:

- Qwen2.5-3B or 7B local inference.
- GPU offload, VRAM use, or GPU performance.
- Split-file 7B GGUF support on the installed wheel.
- Full official DiagChain model reruns.
- Modified local-model DiagChain diagnostics.
- Full official ExCyTIn evaluation.
- Autonomous model-proposed SQL.
- Real-corpus retrieval performance.
- Independent human annotation and inter-annotator agreement.
- External validity beyond the synthetic controlled set.
- General effectiveness or ineffectiveness of coverage across models and domains.
- A clean dependency audit: `diskcache 5.6.3` remains affected by PYSEC-2026-2447 with no fixed version listed.
- Any automated check not marked passed in `../artifacts/final_checks.json`.

## 13. Final disposition

Phase 11 preserved the original evidence, corrected the experimental floor, executed a complete repeated four-arm run, inspected every raw generation, reproduced the feasible portions of DiagChain, and documented why ExCyTIn was not feasible.

The central finding is negative but informative: **formal evidence accounting can improve without improving conclusion correctness, and generic verification repair can add cost and new grounding errors without fixing the answer.** The project should now fix fact extraction and conclusion grounding before expanding the reliability mechanism.
