# Research gap and testable hypotheses

## Gap

DiagChain and related evidence-centric agents already use retrieval, evidence-linked chains, support repair, and grounding-oriented evaluation. Therefore “agents should cite evidence” is not an open research contribution. The narrower gap EVIDENT investigates is:

> In a small local tool-using LM, does explicit programmatic accounting for each required evidence item—citation or reasoned dismissal—improve evidence utilization and attribution beyond schema-constrained output, and does deterministic verification add reliability without unacceptable inference cost?

The gap is empirical, not assumed. Negative or null results are valid outcomes.

## Why a controlled local experiment

The audited host cannot run the full ExCyTIn-Bench or SecRespond environments. A controlled fixture suite can still isolate a mechanism: every arm receives identical evidence, the same question, the same decoding settings, and the same task. This improves internal validity while limiting external validity. Official-benchmark adapters, if exercised, are reported separately.

## Hypotheses

- **H1 — Utilization:** Coverage enforcement increases the fraction of required evidence IDs that are cited or explicitly dismissed compared with structured output alone.
- **H2 — Attribution:** Coverage enforcement reduces unsupported-claim and incorrect-citation rates.
- **H3 — Verification:** Adding deterministic verification reduces residual unknown IDs, malformed claim references, and temporal inconsistencies.
- **H4 — Task reliability:** Improvements in evidence handling do not reduce task completion or expected-answer correctness.
- **H5 — Efficiency:** Coverage/verification adds prompt, output, latency, or repair cost; the direction and magnitude are measured rather than assumed beneficial.
- **H6 — Generalization:** Any observed improvement on EVIDENT-generated fixtures is treated as a hypothesis for official benchmarks, not evidence that it generalizes.

## Threats to validity

1. **Prompt leakage:** Gold claim text, support mappings, expected answers, and required-evidence lists must never enter the initial model prompt. Predicted claims use local IDs and are mapped to gold claims only by evaluator-side support overlap. Automated tests compare rendered prompts against hidden catalog fields.
2. **Retrieval confounding:** Main arms receive identical pre-observed evidence. Query-loop behavior is a separate experiment.
3. **Evaluator circularity:** Generated scenarios have explicit support maps; deterministic checks measure citation mechanics, not open-world truth. Expected-answer checks are separately labeled rule-based.
4. **Selection bias:** Scenario families and difficulty strata are predefined and all selected scenarios are reported, including failures.
5. **Order/seed effects:** Evidence order, decoding seed, repeats, and scenario execution order are recorded. Randomized or balanced execution is used where feasible.
6. **Backend mismatch:** Fixture results validate the harness only. LM claims require actual llama.cpp/Ollama usage and measured token counts.
7. **Resource noise:** Host telemetry is recorded; single-host latency and memory results are not generalized to other systems.
8. **Repair contamination:** Repair prompts must not reveal gold support mappings or expected answers; they may reveal missing required evidence IDs and validation errors only.
9. **Citation gaming:** Repeated IDs, conclusion-only mentions, empty dismissals, and irrelevant distractors must not inflate coverage.
10. **Multiple comparisons:** Arm comparisons and confidence intervals are exploratory unless a larger preregistered evaluation is conducted.

## What would count as a negative result

- Coverage rises but attribution or task correctness does not improve.
- Verification removes invalid output but adds enough latency/tokens to erase practical value.
- Gains occur only on easy fixtures or vanish across seeds/scenario families.
- The small model cannot follow the schema or evidence-ID contract reliably enough for the mechanism to operate.

These outcomes will be reported without redefining success after seeing results.
