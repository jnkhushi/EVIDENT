# Phase 11 protocol execution addendum

Assessed: 2026-11-29. This addendum records how the revised protocol was executed and where execution differed from the earlier plan. It does not replace or rewrite the preserved protocol.

## 1. Executed design

| Item | Executed value |
|---|---|
| Model | Qwen2.5-1.5B-Instruct Q4_K_M |
| Artifact bytes | 1,117,320,736 |
| Artifact SHA-256 | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| Backend | llama.cpp through llama-cpp-python 0.3.38 |
| Context | 2,048 tokens |
| CPU threads | 2 |
| GPU layers / VRAM | 0 / not measured |
| Dataset | `evident-phase11-controlled-v1`, 10 synthetic scenarios |
| Arms | baseline, structured, coverage, coverage_verification |
| Repeats | 2 |
| Planned units | 80 |
| Temperature | 0.2 |
| Maximum completion tokens | 384 |
| Maximum repairs | 1 |
| Bootstrap | 1,000 paired percentile resamples, seed 5,511 |
| Primary outcomes | answer correctness, task completion |
| Primary contrasts | coverage minus structured; coverage_verification minus coverage |

All four arms received the same scenario-authored SQL retrieval result, observed records, question, context limit, token limit, and paired seed for each scenario/repeat. Hidden expected answers, gold statements, support maps, and typed aliases were excluded from prompts and repair feedback. Retrieval and leakage audits were run before model evaluation.

## 2. Capability-gate plan versus execution

The preserved feasibility assessment planned capability probes at temperature 0.0 and 256 completion tokens. The executed development-only gate used temperature 0.2, 192 completion tokens, and seed 4,401. The lower token cap reduced probe cost; nonzero temperature avoided relying only on deterministic repetition. These are actual settings recorded in `results/capability_1_5b.json`, not silent changes to the earlier assessment.

The gate passed with three valid applicable probes and three correct cited probes out of four. The plain-text probe was semantically correct but used `[evidence_id: probe-1]`; the existing evidence parser recognizes `ev-...` IDs, so that probe was not counted as valid/cited. The failure remains preserved. Probe IDs were not benchmark scenarios and were not included in the 80-unit experiment.

## 3. Controls and evaluator boundary

Three non-agent controls were run through the same coverage, verification, and metric paths:

- Scenario-specific extractive deterministic baseline: answer correctness, completion, coverage, and typed attribution all reached 1.0 on the ten controlled scenarios.
- Oracle ceiling: the same 1.0 ceiling, validating evaluator upper-bound behavior rather than agent capability.
- Refusal-only control: answer correctness 0.0, false-refusal rate 0.8, and completion only on the two insufficiency scenarios.

The deterministic baseline is not a general language model and uses scenario-specific extraction rules. The oracle is not an agent result. Neither is pooled with the four model arms.

The typed evaluator remained unchanged during the model run. Post-run work refined only the audit labels for unmatched claims, distinguishing incomplete statements, duplicate-credit blocks, bundled statements, and potential full-match misses. No model result was rescored after seeing the outcomes.

## 4. Preservation and execution integrity

- The Phase 10 baseline inventory was copied into the revision and rechecked by live byte count and SHA-256.
- New experiment code, scenarios, traces, and reports were written under `experiments/revisions/phase11`, except the separately verified model artifact and the documented `.dc` Windows long-path compatibility working copy.
- The original real-model smoke test was not executed during final regression checks because it overwrites `experiments/results/llama_smoke.json`.
- Every unit wrote a checkpoint. Raw generations, usage, repair feedback, SQL steps, coverage, verification, resources, and errors were preserved.
- Partial analyses are explicitly labeled partial and are not pooled with final outcomes.
- The synthetic dataset is not an official DiagChain, ExCyTIn-Bench, Spider, BIRD, or other benchmark reproduction.

## 5. Protocol limitations retained

1. Ten synthetic scenarios and two repeats provide a controlled mechanism test, not broad external validity.
2. Fixed scenario-authored SQL tests retrieval execution, not autonomous SQL formulation or policy decisions by the model.
3. Rule-based typed matching is transparent and reproducible but is not human semantic judgment.
4. One-to-one claim matching deliberately prevents duplicate credit but can under-credit a statement that bundles multiple gold facts.
5. One repair maximum bounds cost but does not test longer repair policies.
6. CPU-only latency and RSS are host- and load-dependent; VRAM is not available.
7. The 1.5B model is the only model used in the four-arm run. No 3B or 7B result is implied.
8. Binary-outcome confidence intervals quantify paired resampling uncertainty only.

## 6. Requirements for a follow-up protocol

Before another mechanism comparison:

1. Pre-register a larger, independently authored scenario set and a blinded human-adjudication sample.
2. Establish a model or staged extraction workflow with nonzero conclusion correctness, not only schema-valid completion.
3. Separate evidence selection, claim extraction, citation assignment, and conclusion generation so failures can be localized.
4. Test autonomous SQL formulation and read-only policy behavior as a separate experiment.
5. Measure repair policies at more than one bounded budget, including no-change detection before another generation.
6. Report answer correctness and refusal behavior before citation-count metrics.
7. Treat any local-model DiagChain or ExCyTIn adaptation as a modified diagnostic unless the full official protocol is executed.
8. Reassess 3B only after measured memory headroom and explicit acceptance of the Qwen Research License; keep 7B deferred on this host.
