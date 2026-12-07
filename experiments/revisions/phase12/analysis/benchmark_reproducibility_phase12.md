# Phase 12 non-security benchmark reproducibility

**Report date:** 2026-11-29  
**Execution status:** No official benchmark or official subset has been run. No non-security model result has been measured yet.

## Objective and claim boundary

The transfer question is whether typed atomic fact extraction, deterministic evidence validation, and accepted-fact-only conclusions improve reasoning over **non-security structured SQL evidence**. This is different from text-to-SQL accuracy: SQL execution can be correct while an answer misstates actors, events, values, or provenance.

The current artifacts establish feasibility and a protocol. They do **not** establish generalization. The Phase 12 run must measure a controlled non-security SQL stratum before any transfer claim is made, and even a positive result must remain bounded to that stratum.

## Local constraints measured

| Resource | Observed |
|---|---|
| Platform | Windows 11, x64 |
| Logical CPUs | 8 |
| Total memory | 8,316,030,976 bytes |
| Available memory at check | 861,741,056 bytes |
| Total disk | 84,608,544,768 bytes |
| Free disk | 64,610,136,064 bytes |
| Docker | Unavailable: `docker version` exited 127 |
| Inference | CPU-only local Qwen2.5-1.5B-Instruct Q4_K_M |
| Paid APIs / public exposure | None |

The low available-memory reading means experiments must load one model at a time, avoid parallel model processes, and record peak RSS. It is not a reason to purchase compute or expose a local service.

## Candidate official benchmarks

### Spider 1.0

[Spider](https://yale-lily.github.io/spider) contains 10,181 questions, 5,693 unique complex SQL queries, 200 databases, and 138 domains. The dataset is distributed under CC BY-SA 4.0; the repository code is Apache-2.0. Evaluation includes SQL component matching, execution accuracy, and later official Test Suite Accuracy.

**Fit:** questions, SQL, schemas, and database contents provide non-security structured data. However, Spider does not natively supply EVIDENT-style evidence IDs, provenance quotes, typed fact stores, or conclusion-to-fact support labels. An adaptation would need a separately authored and reviewed evidence/provenance layer.

**Status:** not downloaded or executed. A small development subset is potentially feasible after license-preserving acquisition and preprocessing. The full download size was not independently verified. Any run would be labeled an **EVIDENT adaptation**, not an unchanged official EVIDENT benchmark.

### BIRD-SQL and Mini-Dev

[BIRD](https://bird-bench.github.io/) contains 12,751 question-SQL pairs, 95 databases, 37+ domains, and 33.4 GB of database contents. Its data license is CC BY-SA 4.0. Mini-Dev contains 500 examples across SQLite, MySQL, and PostgreSQL, with execution and efficiency-oriented metrics.

**Fit:** real-world database contents and external knowledge are relevant, but atomic fact and provenance annotations must still be constructed. SQL correctness alone does not measure EVIDENT's target metrics.

**Status:** full reproduction is not appropriate under current storage, engine, and evaluator constraints. Mini-Dev remains a possible future scoped source; no subset was executed.

### Data Intelligence Index v1.0 Muscle

[DII](https://livesqlbench.ai/data-intelligence-index/) contains 500 tasks from nine benchmarks: 200 public and 300 hidden. Its public set includes 36 BIRD Mini-Dev tasks. Code is MIT; each task retains its original benchmark license.

The official runner requires Docker on an x86 Linux machine, Python 3.12+, Harbor task images, model API configuration, and an OpenAI API key for simulated-user and Workspace-Bench judging tasks. The current environment has no Docker, and paid API use is excluded.

**Status:** not run. The full index also includes non-SQL categories outside this phase's hypothesis. The public Mini-Dev portion is relevant to future structured SQL transfer, but DII is not an atomic-fact/provenance benchmark.

## Selected Phase 12 transfer design

The immediate experiment will use a **controlled non-security SQL evidence transfer stratum**:

- Explicitly synthetic and reported separately from official benchmarks.
- Domain `sql`, with metadata identifying the non-security transfer stratum.
- DuckDB evidence rows retrieved by fixed, scenario-isolated, read-only SQL.
- The same atomic subject/predicate/object schema used for cybersecurity evidence.
- Evidence IDs, provenance quotes, timestamps where applicable, confidence/uncertainty, and fact type.
- Separate accepted, rejected, and uncertain stores.
- Conclusions generated only from accepted facts, with explicit used-fact IDs and final support verification.
- Hidden gold used only by the evaluator and oracle/deterministic controls.

Required cases: straightforward lookup, multiple actors/entities, conflicting timestamps or revisions, distractors, insufficient evidence, false relationships, duplicate events, and ambiguous aggregation/join semantics.

This design tests transfer of the **reasoning and validation mechanism** to non-security relational evidence. It does not test autonomous text-to-SQL generation, arbitrary schema transfer, or the full official benchmarks.

## Future official subset protocol

If an official subset is added later:

1. Acquire a small Spider development or BIRD Mini-Dev subset without paid services.
2. Preserve original files, licenses, URLs, checksums, split identifiers, and preprocessing scripts.
3. Freeze evidence-row selection and provenance mappings.
4. Author and independently review atomic-fact annotations; never expose them to runtime prompts.
5. Run the same six arms with fixed retrieval SQL to isolate reasoning from SQL generation.
6. Report official-source subset results separately from synthetic results.
7. Do not merge scores or claim official benchmark reproduction without the official evaluator and split.

## Verification status

- Official sources, scope, and execution requirements reviewed: **VERIFIED**.
- Docker unavailable: **VERIFIED**.
- Local resource capacity measured: **VERIFIED**.
- Official dataset downloaded: **NOT VERIFIED — not attempted**.
- Official benchmark or subset executed: **NOT VERIFIED — not run**.
- Synthetic non-security transfer stratum implemented and executed: **NOT VERIFIED — pending Phase 12 work**.

## Sources

- [Spider project](https://yale-lily.github.io/spider)
- [Spider repository](https://github.com/taoyds/spider)
- [Spider repository license](https://raw.githubusercontent.com/taoyds/spider/master/LICENSE)
- [BIRD project](https://bird-bench.github.io/)
- [BIRD Mini-Dev](https://github.com/bird-bench/mini_dev)
- [Data Intelligence Index](https://livesqlbench.ai/data-intelligence-index/)
- [DII repository](https://github.com/bird-bench/Data-Intelligence-Index)
- [DII setup and requirements](https://raw.githubusercontent.com/bird-bench/Data-Intelligence-Index/main/README.md)
- [DII code license](https://raw.githubusercontent.com/bird-bench/Data-Intelligence-Index/main/LICENSE)
- [DII dataset card](https://huggingface.co/datasets/birdsql/dii-v1-muscle/raw/main/README.md)
