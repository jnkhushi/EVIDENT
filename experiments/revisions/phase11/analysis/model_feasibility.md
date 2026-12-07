# Phase 11 local-model feasibility assessment

Assessed: 2026-11-28. No stronger model had been downloaded before this resource and license assessment.

## Host constraints

| Resource | Measured |
|---|---:|
| Physical / logical CPUs | 4 / 8 |
| RAM total | 7.745 GiB |
| RAM available at assessment | 0.761 GiB |
| RAM used | 90.2% |
| Free space on D: | 61.307 GiB |
| VRAM | None |
| llama-cpp-python | 0.3.38 |

The largest observed memory consumer was the Windows memory-compression process, followed by Qoder and Chrome processes. No unrelated process was terminated. Disk space is sufficient; RAM headroom is the limiting factor.

## Candidate artifacts

All byte sizes and LFS hashes below are upstream metadata, not proof of a local download.

| Candidate | Q4_K_M bytes | Size | License | Decision |
|---|---:|---:|---|---|
| Qwen2.5-0.5B-Instruct | 491,400,032 | 0.458 GiB | Apache-2.0 | Preserve as negative pilot |
| Qwen2.5-1.5B-Instruct | 1,117,320,736 | 1.041 GiB | Apache-2.0 | First capability candidate |
| Qwen2.5-3B-Instruct | 2,104,932,768 | 1.960 GiB | Qwen Research License | Conditional fallback |
| Qwen2.5-7B-Instruct | 4,683,073,632 total | 4.361 GiB | Apache-2.0 | Defer |

### 1.5B candidate

- Repository: `Qwen/Qwen2.5-1.5B-Instruct-GGUF`
- File: `qwen2.5-1.5b-instruct-q4_k_m.gguf`
- Upstream LFS SHA-256: `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`
- Single GGUF file using the same `qwen2` architecture family as the working 0.5B artifact.
- Apache-2.0.
- Planned runtime: CPU only, 2 threads, 2048-token context, 256-token capability probes.

The artifact is larger than currently available RAM, so loading may page. Actual RSS, load success, and latency must be measured before proceeding to a larger model.

### 3B fallback

- Repository: `Qwen/Qwen2.5-3B-Instruct-GGUF`
- File: `qwen2.5-3b-instruct-q4_k_m.gguf`
- Upstream LFS SHA-256: `626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d`
- Single GGUF file.
- The Qwen Research License permits non-commercial research/evaluation use and imposes redistribution/attribution conditions.
- Approximately twice the 1.5B artifact size; not attempted while free RAM is below 1 GiB.

### 7B class

- Official Q4_K_M is split into two files totaling 4.361 GiB.
- Apache-2.0.
- Split-file support is plausible with upstream llama.cpp but **NOT VERIFIED** on the installed wheel.
- Artifact size alone leaves little room for KV cache, compute buffers, Python, and the operating system on a 7.745 GiB host. Current application memory use makes it infeasible.
- Defer unless memory is substantially freed and split-file loading is smoke-tested.

## Selection

Start with Qwen2.5-1.5B-Instruct Q4_K_M. It is the smallest meaningful capability increase, uses the already-proven architecture/backend path, and has a permissive license. Do not download 3B or 7B unless measured 1.5B capability or memory behavior justifies it.

## Verification boundary

- Upstream sizes and hashes are source metadata.
- Local byte size and SHA-256 must be checked after download.
- Model load, RSS, token throughput, structured-output behavior, and claim generation are not yet verified.
- No benchmark or model-card score is treated as evidence of EVIDENT task performance.
