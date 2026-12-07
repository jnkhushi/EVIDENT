# Literature and primary-source review

Review date: 2026-11-28. This document separates reported source facts from EVIDENT design inferences. URLs identify primary papers, official repositories, official datasets, or upstream implementation documentation.

## 1. Evidence-centric cyber investigation

### ExCyTIn-Bench

Primary sources:

- Paper: https://arxiv.org/html/2507.14201v3
- Code: https://github.com/microsoft/SecRL
- Dataset card: https://huggingface.co/datasets/anandmudgerikar/excytin-bench

Reported facts:

- ExCyTIn-Bench contains 7,542 generated questions and a 589-question test split over eight incidents.
- Its environment is SQL/MySQL-based. Repository setup documentation describes roughly 10 GB for per-incident containers and 33 GB for the combined environment.
- The dataset card lists CDLA-Permissive-2.0.
- Question data and raw incident logs are distinct artifacts; obtaining questions does not imply obtaining the full environment.
- Evaluation includes answer correctness and intermediate-path reward, with turns and cost reported.

EVIDENT implication:

- The benchmark is relevant to tool-use reliability and evidence access, but full reproduction is not feasible on the audited host because Docker, the required databases, and sufficient resources are absent.
- EVIDENT may inspect public question/data structure, but generated local security scenarios must be labeled as EVIDENT fixtures, not ExCyTIn-Bench.

### DiagChain

Primary sources:

- Paper: https://arxiv.org/html/2608.03591v1
- Code: https://github.com/abrahaamm/DiagChain

Reported facts:

- MAIN-69 contains 69 scenarios, 849 reference steps, and 780 temporal edges.
- It is constructed from AutoLabel, ExCyTIn, and OTRF APT29 material.
- ECRAG couples retrieval with an evolving evidence-linked chain.
- Reported metrics include Retrieval Step Coverage, Grouping F1, Ordering Accuracy, Evidence Grounding F1, and Attribution Gap Rate.
- The paper identifies a failure pattern in which smaller models observe relevant evidence but omit it from final attribution.
- The released repository contains `evidence_centric_rag.py` with multi-query retrieval, reciprocal-rank fusion, temporal/graph expansion, MMR selection, evidence compaction, and prediction-evidence repair. The code exposes model-hidden incident fields and retains retrieval/evidence reasons.
- The repository states that original DiagChain code is MIT-licensed and derived/third-party data retain upstream terms.

EVIDENT implication:

- Generic “require evidence citations” is not a novel contribution. EVIDENT must test a specific, controlled mechanism: per-required-evidence citation-or-dismissal accounting, followed by deterministic verification, against a structured-output control.
- Retrieval quality and evidence utilization must be measured separately; otherwise improvements could be attributed to the wrong component.

### SecRespond

Primary sources:

- Paper: https://arxiv.org/html/2607.26791v1
- Repository assets: https://github.com/Alibaba-NLP/qqr/tree/main/data/secrespond
- Dataset: https://huggingface.co/datasets/Alibaba-NLP/SecRespond

Reported facts:

- SecRespond describes ten cyber ranges, four entry-point types, 21 ATT&CK techniques, and five operating systems.
- It defines 52 capability items and 280 checkpoints.
- Execution depends on forensic disk archives and an OpenCode-style agent/evaluator workflow.
- GitHub includes lightweight prompts/checklists; full disk archives are distributed through Hugging Face.
- The exact GitHub repository license still requires verification before code reuse.

EVIDENT implication:

- SecRespond is relevant to capability-oriented security evaluation, but full execution requires resources and infrastructure not present here.
- EVIDENT will not claim SecRespond compatibility or reproduce its checkpoints without downloading and verifying the actual assets.

## 2. Text-to-SQL benchmarks

### Spider

Primary sources:

- Project: https://yale-lily.github.io/spider
- Repository: https://github.com/taoyds/spider
- Official evaluator: https://github.com/taoyds/test-suite-sql-eval

Reported facts:

- Spider contains 10,181 questions, 5,693 unique SQL queries, 200 databases, and 138 domains.
- The dataset is CC BY-SA 4.0.
- Official execution matching is not identical to exact SQL-string equality.

EVIDENT implication:

- A small official subset can provide external validity for the SQL domain if its database files, evaluator, and license are preserved.
- Until that adapter is exercised, local SQL scenarios are EVIDENT-generated fixtures only.

### BIRD

Primary sources:

- Project: https://bird-bench.github.io/
- Mini-Dev repository: https://github.com/bird-bench/mini_dev
- Mini-Dev dataset: https://huggingface.co/datasets/birdsql/bird_mini_dev

Reported facts:

- Full BIRD contains 12,751 question-SQL pairs, 95 databases, and 33.4 GB.
- Mini-Dev contains 500 examples in SQLite, MySQL, and PostgreSQL forms.
- The data license is CC BY-SA 4.0.

EVIDENT implication:

- Full BIRD is too large for the current storage/research budget. Mini-Dev is a more plausible official subset, but it is not automatically a drop-in DuckDB benchmark and must not be silently converted and relabeled.

## 3. Small local models and structured generation

### Qwen2.5-0.5B-Instruct GGUF

Primary sources:

- Model card: https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF
- Technical report: https://arxiv.org/abs/2407.10671
- Qwen2.5 announcement: https://qwenlm.github.io/blog/qwen2.5/

Reported facts:

- The instruction model has 0.49B total parameters and 0.36B non-embedding parameters.
- The GGUF repository is Apache-2.0 and provides multiple quantizations.
- The Q4_K_M artifact is `qwen2.5-0.5b-instruct-q4_k_m.gguf`, 491,400,032 bytes according to the Hugging Face tree API.
- The upstream LFS SHA-256 is `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.
- The model card advertises structured-data/JSON improvements; this is not a guarantee of correct attribution.

Verification boundary:

- The size and SHA above are upstream metadata, not proof of a local download. Local byte size and SHA-256 must be checked after download and recorded separately.

### llama-cpp-python and llama.cpp

Primary sources:

- llama-cpp-python README: https://github.com/abetlen/llama-cpp-python
- llama.cpp repository: https://github.com/ggml-org/llama.cpp

Reported facts:

- llama-cpp-python exposes chat completion, JSON-object mode, and JSON-Schema response formats through `response_format`.
- A prebuilt CPU wheel index is documented at https://abetlen.github.io/llama-cpp-python/whl/cpu.
- Source installation requires a C/C++ toolchain on Windows.
- Schema-constrained decoding constrains output shape; it does not establish factual support, correct tool use, or a correct conclusion.

EVIDENT implication:

- Every backend response is post-validated against the same Pydantic contract, including schema-constrained backends.
- Coverage and verification operate on semantic references (evidence IDs), which syntax constraints alone cannot enforce.

### Tool calling

Primary sources:

- Qwen2.5 announcement: https://qwenlm.github.io/blog/qwen2.5/
- Qwen function-calling documentation: https://qwen.readthedocs.io/en/latest/framework/function_call.html
- Qwen-Agent repository: https://github.com/QwenLM/Qwen-Agent

Reported facts:

- Qwen2.5's chat template includes tool-calling support.
- Function calling requires model-specific templates/parsing and external execution of tools; generated calls are not proof that the tool ran or that its result was used.

EVIDENT implication:

- EVIDENT executes only policy-approved read-only SQL and records every tool step, row count, observed evidence ID, latency, and error.
- The main experiment uses fixed observed evidence to isolate utilization. A separate optional query-loop test measures retrieval/tool behavior without conflating the two.

## 4. Evaluation and reproducibility

Primary sources:

- Hypothesis documentation: https://hypothesis.readthedocs.io/
- DuckDB documentation: https://duckdb.org/docs/
- psutil documentation: https://psutil.readthedocs.io/
- Pydantic documentation: https://docs.pydantic.dev/

Design implications:

- Deterministic invariants are unit-tested; property-based tests target malformed/edge-case inputs.
- Manifests record code/config/data hashes, environment, seed, backend metadata, and timing.
- Confidence intervals summarize sampling uncertainty only; they do not correct prompt leakage, benchmark mismatch, or evaluator error.
- Memory is measured per process. VRAM is unavailable on this host and must remain `null`, not zero.

## 5. Source-fact versus inference summary

| Topic | Source fact | EVIDENT inference/decision |
|---|---|---|
| ExCyTIn-Bench | SQL/MySQL benchmark with substantial container requirements | Do not claim full local reproduction |
| DiagChain | Evidence-linked chains, retrieval/grounding metrics, smaller-model attribution gap | Treat coverage enforcement as prior art; test a narrower controlled mechanism |
| SecRespond | Cyber-range capability benchmark with disk images/checkpoints | Defer full execution; document resource blocker |
| Spider/BIRD | Official text-to-SQL datasets with distinct licenses/evaluators | Preserve attribution and evaluator semantics for any subset |
| Qwen2.5 GGUF | 0.49B instruct model, Apache-2.0, Q4_K_M artifact available | Candidate local model, pending local smoke/efficiency tests |
| JSON Schema | Constrains generated syntax | Always post-validate; syntax is not evidence support |
| Tool calling | Templates let a model propose calls | Execute policy-approved tools and record observed results |
