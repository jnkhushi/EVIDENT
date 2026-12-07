# Phase 11 model-feasibility addendum

Assessed after the completed run `20261128T174733Z-affdd55f`. This addendum supplements, and does not overwrite, `model_feasibility.md`.

## Plan versus actual capability settings

| Setting | Preserved plan | Actual execution |
|---|---:|---:|
| Model | Qwen2.5-1.5B-Instruct Q4_K_M | Same artifact |
| Backend | llama.cpp | llama.cpp 0.3.38 binding |
| Context | 2048 tokens | 2048 tokens |
| Threads | 2 | 2 |
| Capability temperature | 0.0 | 0.2 |
| Capability maximum completion | 256 tokens | 192 tokens |
| Capability seed | Not fixed in the feasibility note | 4401 |
| Experiment temperature | 0.2 | 0.2 |
| Experiment maximum completion | 384 tokens | 384 tokens |
| Experiment seed | 5511 | 5511 |

The capability-setting difference is a documented execution deviation. The preserved plan was not retroactively edited to match the run.

## Artifact verification

| Property | Observed |
|---|---:|
| File | `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` |
| Bytes | 1,117,320,736 |
| SHA-256 | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| License | Apache-2.0 |
| GPU layers | 0 |

The local byte count and SHA-256 match the upstream artifact metadata recorded before download.

## Load and smoke measurements

| Measurement | Observed |
|---|---:|
| Load time | 6.133 s |
| RSS before load | 34.441 MiB |
| RSS after load | 1015.660 MiB |
| RSS after generation | 1457.672 MiB |
| Smoke prompt/completion tokens | 100 / 45 |
| Smoke generation latency | 7.497 s |
| Smoke schema valid | Yes |

These are single smoke measurements, not performance guarantees. The higher post-generation RSS shows why a larger model cannot be selected from artifact size alone.

## Capability gate

The development-only gate passed with three valid applicable probes and three correct cited probes out of four. The three structured probes covered a minimal one-claim answer, a relevant-evidence-plus-distractor answer, and an answerable refusal trap.

The plain-text probe produced a semantically correct answer with `[evidence_id: probe-1]`, but the existing parser recognizes evidence references beginning with `ev-`; the probe ID therefore did not parse as a claim citation. This failure was preserved rather than rescored. The gate result depends on the three structured probes, not on that plain-text probe.

Passing these simple probes established enough local capability to avoid repeating the original 0.5B floor-effect experiment. It did not establish reliable multi-fact reasoning on the controlled scenarios.

## Full-run resource measurements

The 80-unit run took 2,857.102 seconds, approximately 47 minutes 37 seconds, on the CPU-only host.

| Arm | Mean total tokens | Mean end-to-end latency s | Mean output tokens/s | Mean peak RSS MiB | Maximum unit peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| baseline | 384.200 | 9.853 | 5.468 | 1088.235 | 1094.906 |
| structured | 472.400 | 27.878 | 4.589 | 1101.339 | 1163.664 |
| coverage | 735.450 | 39.780 | 4.769 | 1101.110 | 1153.473 |
| coverage_verification | 1248.700 | 65.025 | 4.837 | 1104.217 | 1154.492 |

Peak RSS stayed near 1.1 GiB on average during model units, despite the much larger standalone post-generation smoke RSS. Resource sampling is per process and can miss short-lived or externally attributed memory. VRAM was not measured because the host has no CUDA/VRAM telemetry.

Token limits were not observed to bind: no generation attempt reached 380 completion tokens. The largest completion counts were 100 for baseline, 226 for structured, 345 for coverage, and 300 for coverage plus verification. The largest repair prompt was 736 tokens, well below the 2048-token context. The negative result is therefore not explained by observed output or context truncation.

## 3B and 7B decisions after measurement

### Qwen2.5-3B-Instruct Q4_K_M

- Artifact size: 2,104,932,768 bytes.
- License: Qwen Research License, with non-commercial research/evaluation conditions.
- Decision: **not downloaded and not run**.
- Reason: the 1.5B model already demonstrated schema and citation capability, so the immediate bottleneck is factual task execution rather than basic format following. A 3B run would add substantial memory pressure and a separate license boundary without fixing the observed evaluator and repair defects.

A 3B capability probe remains a conditional follow-up only after memory headroom, license acceptance, and a revised extraction/conclusion protocol are established.

### Qwen2.5-7B-Instruct Q4_K_M

- Total split-artifact size: 4,683,073,632 bytes.
- License: Apache-2.0.
- Decision: **deferred; not downloaded and not run**.
- Reasons: little RAM headroom on a 7.745 GiB host, no measured GPU offload, and split-file support on the installed wheel remains **NOT VERIFIED**.

## Remaining feasibility boundaries

- No 3B or 7B local inference was performed.
- No GPU/VRAM measurement was possible.
- No unrelated process was terminated to improve memory conditions.
- Model-card benchmark scores were not used as evidence of EVIDENT task performance.
- The run demonstrates feasibility of the 1.5B Q4_K_M artifact on this host, not feasibility of the full official DiagChain or ExCyTIn model environments.
