# Phase 11 benchmark reproducibility assessment

## Bottom line

The current host can genuinely execute **DiagChain's official offline artifact checks and non-LLM smoke tests**, and those checks have now been run successfully. It cannot genuinely reproduce DiagChain's full official model experiments. Full official ExCyTIn-Bench/SecRL/ACESEvals evaluation is currently blocked by the absence of Docker and the lack of a verified permissible judge/agent endpoint.

No full official model-benchmark reproduction is claimed for either benchmark.

## Reproducibility classes

| Class | What it establishes | What it does not establish |
|---|---|---|
| Official frozen-artifact verification | Package hashes, data contracts, review records, scope, and included-result completeness | That model calls were rerun |
| Official result-artifact reproduction | Paper-facing tables/figures recomputed from frozen outputs | That the underlying agent/model experiment was rerun |
| Official non-LLM smoke | Official code and demo data execute on this host | Official LLM benchmark performance |
| Modified local-model diagnostic | Behavior of a changed local model/hardware/protocol | Official benchmark reproduction |
| Full official model-benchmark reproduction | Official models, prompts, retrieval, evaluator, and protocol rerun | Nothing weaker may be substituted silently |

## Host constraints

- Windows 11, CPU-only, 8 logical/4 physical CPUs.
- 7.745 GiB RAM; no CUDA or VRAM.
- Approximately 61.307 GiB free disk at the model-feasibility assessment.
- `docker` executable: not available.
- `wsl.exe`: present, but no Docker client or daemon is available.
- Paid APIs, cloud GPU credits, public exposure, and irreversible system changes remain excluded.

These constraints come from `experiments/revisions/phase11/analysis/model_feasibility.json` and live executable checks.

## DiagChain: executed official checks

Pinned commit: `60e04064f9b3cf59505ee159379cf851956b8394`.

The compressed source archive is 11,376,423 bytes with SHA-256 `527944aa2ed40c5f529009095011c7baec10dc66396b7b8838d0935760927d3f`. The official manifest declares 1,657 files and 75,816,052 bytes excluding the manifest itself.

| Official check | Classification | Result | Preserved evidence |
|---|---|---|---|
| `verify_package.py` | Frozen-artifact verification | PASS: 1,657 manifest files; 69 MAIN-69 cases; RQ1/RQ3/RQ4 and auxiliary completeness checks passed | `analysis/diagchain_verify_package.log` |
| `reproduce_tables.py` | Result-artifact reproduction | PASS: RQ1-RQ4 tables regenerated and cross-checked | `analysis/diagchain_reproduce_tables.log`, `.dc/pkg/reproduced_tables/` |
| `reproduce_auxiliary_c0_c1.py` | Result-artifact reproduction | PASS: 150 combined rows, 5 models, 20 bootstrap rows; non-fatal pandas fragmentation warnings | `analysis/diagchain_reproduce_auxiliary.log` |
| `reproduce_figure4.py` | Result-artifact reproduction | PASS: official PNG and PDF regenerated | `analysis/diagchain_reproduce_figure4.log`, `.dc/pkg/reproduced_figures/` |
| Official unit suite | Non-LLM smoke | PASS: 37 tests in 0.353 s | `analysis/diagchain_unittest.log` |
| Heuristic `python-demo` plus evaluator | Non-LLM smoke | PASS: valid schema, 0 model calls, 0.13 s | `results/diagchain_smoke/`, `analysis/diagchain_smoke_*.log` |

The heuristic demo used `--planner heuristic --retrieval-kernel NAIVE --max-turns 2 --top-k-per-query 6`. It made zero model and controller calls. Its low task metrics are expected properties of a deliberately tiny non-LLM smoke and must not be reported as official LLM performance.

### Windows compatibility

The official package contains paths longer than Windows' normal 260-character limit. Initial verifier attempts therefore produced path-related false failures. The final successful run used `experiments/revisions/phase11/scripts/run_diagchain_verify.py`, which applies extended-length paths to filesystem calls while leaving the official verifier logic and package files unchanged. Failed attempts are preserved rather than hidden.

A temporary drive mapping was also tested and removed. No persistent mapping remains. The project lockfile was not modified; Figure 4 and smoke dependencies were installed through isolated `uv run` environments.

## DiagChain: what is not reproduced

The official environment reported approximately:

- Ubuntu 22.04.2 LTS.
- Dual Intel Xeon Gold 6430 CPUs, 128 logical CPUs.
- 503.5 GiB RAM.
- Eight NVIDIA RTX 4090 GPUs with 24 GiB each.
- CUDA 13.0, Ollama 0.20.6, Python 3.13.5.
- Ollama context 40,960 and output budget 16,384 for the reported local-model configurations.

Official configurations include Qwen-3-32B and Llama4-17B-Scout through Ollama, plus hosted DeepSeek-V4-Pro, GLM-5.2, GLM-5.2-Thinking, and GPT-5.5. Official counts include 414 RQ1 model-case runs, 36 RQ3 runs, 288 RQ4 runs, and 150 auxiliary C0/C1 runs.

Those full model reruns are **not feasible on this CPU-only 7.745 GiB host** under the current exclusions. A future run with EVIDENT's local 1.5B model would be a modified diagnostic, not an official RQ1-RQ4 reproduction. No such modified run was performed.

## ExCyTIn-Bench: current status

Sources reviewed:

- SecRL paper: <https://arxiv.org/abs/2507.14201>.
- SecRL repository: <https://github.com/microsoft/SecRL>, pinned at `a1b234f7a846133f08b7b5e1614c5c63b96f3b5c`.
- Dataset: <https://huggingface.co/datasets/anandmudgerikar/excytin-bench>.
- Recommended ACESEvals harness: <https://github.com/microsoft/ACESEvals>, pinned at `2c76fbdea415d6fa6a87bbad846686fefd6ee9bb`.

The dataset card confirms 7,542 generated questions, a 589-question legacy test split over eight incidents, 418 training rows, and separate raw logs. The official SecRL setup uses eight MySQL containers, approximately 10 GB for containers and approximately 33 GB for the combined database. Official evaluation uses temperature 0, at most 25 steps, and an LLM judge documented as GPT-4o in SecRL. ACESEvals still requires Docker Compose database services and an Azure OpenAI or compatible endpoint.

Current blockers:

1. No Docker executable or daemon.
2. Official SQL/log evaluation requires the database stack.
3. No paid API or service may be used.
4. A compatible local judge/agent endpoint has not been verified.

Public metadata and question-only inspection are feasible without Docker, but they are not benchmark reproduction. No ExCyTIn dataset download, official evaluation, or full model reproduction was run. Any future one-incident or local-judge adaptation must be labeled a modified diagnostic.

## Evidence integrity

`analysis/diagchain_execution_inventory.json` records live byte counts and SHA-256 hashes for 31 evidence files, including the source archive, official manifest, logs, reproduced tables/figures, and smoke outputs. Its SHA-256 is `a42c8a38fd0a804ba68dbe42966c85e5ef2c623a83be096c339b39d53d6b584f`.

Machine-readable classifications, exact commands, source URLs, licenses, blockers, and claim boundaries are in `analysis/benchmark_reproducibility.json`.

## Claim boundary

Permitted:

- The pinned DiagChain package passed official verification.
- Official frozen RQ1-RQ4 and auxiliary artifacts were reproduced.
- Official DiagChain unit and heuristic smoke tests executed successfully.
- Full official DiagChain model reruns are infeasible here.
- Full official ExCyTIn-Bench evaluation is currently blocked.

Not permitted:

- Claiming either full official model benchmark was reproduced.
- Treating frozen-artifact reproduction as rerunning model calls.
- Treating heuristic smoke metrics as official LLM performance.
- Describing a local-model substitution as the official protocol.
