# Third-party notices

Status: **DRAFT — attribution is incomplete and has not been legally reviewed.**
This file is not legal advice and does not claim legal clearance for redistributing any
third-party material. It must be reviewed before any public release or public mirror of this
repository.

EVIDENT's own [`LICENSE`](LICENSE) (MIT, "Copyright (c) 2026 EVIDENT contributors") covers
EVIDENT-authored code, documentation and the synthetic dataset in `data/synthetic/`. It does
**not** cover the third-party material listed below, which keeps its own terms.

Each statement below is labelled:

- **Verified:** checked directly against files in this repository or inside the archive.
- **Claimed by upstream:** taken from DiagChain's own `LICENSE`, `NOTICE.md` or
  `docs/DATA_PROVENANCE_AND_REVIEW.md` inside the archive. EVIDENT has not independently
  confirmed these claims against the upstream sources.
- **Unresolved:** an open question that needs review.

## 1. DiagChain source archive

Path in the evidence repository: `experiments/revisions/phase11/reference/diagchain/source.zip`.
**This archive is not distributed in this public repository**, because the right to redistribute
its third-party data has not been established and it may contain third-party personal data
(items 4 and 5 below). It is available from its upstream source; see
[`docs/research/diagchain_reference.md`](docs/research/diagchain_reference.md) for the URL,
commit and SHA-256 needed to obtain and verify it. The statements below describe that archive.

**Verified**

- Size 11,376,423 bytes; SHA-256 `527944aa2ed40c5f529009095011c7baec10dc66396b7b8838d0935760927d3f`.
  This matches the hash recorded in
  `experiments/revisions/phase11/analysis/benchmark_reproducibility.json`, which records the source as
  <https://github.com/abrahaamm/DiagChain> at commit `60e04064f9b3cf59505ee159379cf851956b8394`,
  with the GitHub code-archive URL for that commit as the archive's source. EVIDENT has not
  re-downloaded the archive from upstream to re-confirm it.
- The archive contains exactly two licence or notice files: `LICENSE` and `NOTICE.md`.
- `LICENSE` is the MIT License text with the line "Copyright (c) 2026 DiagChain Authors".
- The archive contains no licence URLs for CC BY 4.0 or CDLA-Permissive-2.0, and no URLs for the
  SecRL, ExCyTIn-Bench (Hugging Face) or OTRF Security-Datasets sources. Those sources are
  identified only by name, DOI or revision hash.
- 553 files inside the archive contain strings shaped like IP addresses, and 12 contain strings
  shaped like email addresses.

**Claimed by upstream** (DiagChain `NOTICE.md` and `docs/DATA_PROVENANCE_AND_REVIEW.md`)

| Component | Upstream terms as stated by DiagChain | Upstream anchor as stated by DiagChain |
|---|---|---|
| Original DiagChain software | MIT | this archive |
| AutoLabel-derived benchmark material | CC BY 4.0 (per the Zenodo record) | Zenodo DOI `10.5281/zenodo.15540310` |
| ExCyTIn-Bench-derived data | CDLA-Permissive-2.0 | Hugging Face dataset revision `8bc9ce1f97f8a6880c815dfba76d88651ddb761a` |
| Related SecRL code | MIT | "SecRL repository" (no URL given) |
| Mordor / Security-Datasets APT29-derived material | MIT (repository `LICENSE`) | `OTRF/Security-Datasets` revision `d9d40ef123d2c87d5d3df28c96bcab4f0faccc87` |
| Compact MITRE ATT&CK technique cache | MITRE ATT&CK terms of use | <https://attack.mitre.org/resources/terms-of-use/> |

DiagChain also states the following:

- its MIT licence does not replace the terms of third-party data;
- the derived material is "sanitized";
- full upstream archives are not redistributed in the ZIP;
- the ATT&CK content is reproduced with MITRE's permission, under the notice
  "© 2026 The MITRE Corporation". In the archive this symbol is stored in a non-UTF-8 encoding.

**Unresolved**

1. CC BY 4.0 attribution for the AutoLabel-derived material is incomplete:
   - no names of the original creators;
   - no link to the licence;
   - no explicit statement of what was modified.
2. No CDLA-Permissive-2.0 licence text or link is provided for the ExCyTIn-Bench-derived data, and
   no dataset URL is given.
3. For the SecRL and Mordor/OTRF material, there are no upstream copyright lines, MIT licence
   texts or repository URLs. It is also **unknown** whether any SecRL source code is actually
   included, or only derived data and builder scripts.
4. Whether the IP-address-like and email-like strings inside the archive are real identifiers or
   sanitized or synthetic values has **not** been verified. A byte-level scan of every archive
   member on 2026-12-07 (a different method from the count above, so the numbers differ) found
   email-like strings in 99 members. Almost all use Microsoft's fictitious demo domains
   (`alpineskihouse.co`, `*.onmicrosoft.com` demo tenants, `m365dpoc.com`) or Exchange
   message-identifier hosts. A handful use other domains, including three distinct addresses
   on `microsoft.com`, at least one of which has a person-name shape. It is not known whether
   these belong to real people. The archive also contains Windows user-profile paths
   (`c:\users\…`) with 39 distinct user names (see `docs/production/phase0_baseline_report.md`).
   Treat the archive as possibly containing third-party personal data until this is resolved.
5. Whether this archive may be redistributed in a public repository, and with which notices, has
   **not** been legally reviewed.

## 2. EVIDENT files derived from DiagChain

**Verified**

- `experiments/revisions/phase11/results/diagchain_smoke/` holds 4 files with outputs of
  DiagChain's heuristic, non-LLM smoke check. `experiments/revisions/phase11/analysis/benchmark_reproducibility.md`
  records them as the output of DiagChain's `python-demo` plus its evaluator. They contain the
  MITRE ATT&CK technique ID `T1059` and its technique name.
- `experiments/revisions/phase11/analysis/diagchain_execution_inventory.json` records file paths
  and hashes from the extracted package.

- **Upstream terms, re-checked on 2026-12-07** directly at the pinned upstream commit
  `60e04064` (`LICENSE` and `NOTICE.md` fetched from GitHub):
  - `LICENSE` is the MIT License, "Copyright (c) 2026 DiagChain Authors";
  - `NOTICE.md` matches the table in §1, including the MITRE ATT&CK notice.
- **What the derived files contain**, inspected on 2026-12-07:

  | File | Content |
  |---|---|
  | `smoke_prediction.json`, `smoke_metrics.csv` | Numeric metrics; DiagChain metric and field names; one MITRE ATT&CK technique (`T1059`, "Command and Scripting Interpreter", tactic "Execution"). |
| `smoke_metrics.json` | The same, plus **one fragment of DiagChain's human-reviewed reference (gold) annotation** for the demo incident, in its `ceaf_matches` entry: step ID `G02`, step title "Confirm execution context", tactic "Execution", technique `T1059.006`. It also lists evidence identifiers. *(Added 2026-12-08; earlier versions of this table omitted it.)* |
  | `smoke_trace.json` | Run configuration, evidence identifiers (`E0029` …), and one task sentence from DiagChain's demo data ("A web application incident contains repeated admin activity …"). |
  | `diagchain_execution_inventory.json` | File names, byte counts and SHA-256 values of the extracted package. |
  | `experiments/revisions/phase11/scripts/run_diagchain_verify.py` | EVIDENT-authored wrapper that runs DiagChain's verifier from a local extraction. It contains no DiagChain code. |

  None of these files contains an IP address, e-mail address or user path.
- **MITRE ATT&CK terms of use**, read on 2026-12-07 at
  <https://attack.mitre.org/resources/legal-and-branding/terms-of-use/>, grant a royalty-free
  licence to use ATT&CK, provided copies reproduce MITRE's copyright designation and the licence.
  The notice that applies to the ATT&CK content above:

  > © 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of
  > The MITRE Corporation.
  >
  > The MITRE Corporation (MITRE) hereby grants you a non-exclusive, royalty-free license to use
  > ATT&CK® for research, development, and commercial purposes. Any copy you make for such purposes
  > is authorized provided that you reproduce MITRE's copyright designation and this license in
  > any such copy.

  MITRE ATT&CK and ATT&CK are registered trademarks of The MITRE Corporation. EVIDENT is not
  affiliated with or endorsed by MITRE.
- **DiagChain notice** for the DiagChain-generated outputs above: the DiagChain software that
  produced them is "Copyright (c) 2026 DiagChain Authors" and MIT-licensed. The full licence text
  is in the upstream `LICENSE` at the pinned commit.

- **Where the smoke run's data came from**, checked in the archive and the outputs on
  2026-12-07:
  - The task sentence in `smoke_trace.json` is a fixed template hard-coded in DiagChain's
    MIT-licensed `build_reconstruction_benchmark.py`. It is DiagChain-authored, not upstream
    dataset text.
  - The evidence identifiers are labels that DiagChain reassigns ("IDs are reassigned after
    chronological mixing").
  - The outputs name the demo incident `python-demo`, with `source_dataset: AutoLabel`.
    DiagChain's provenance document gives AutoLabel as Zenodo DOI `10.5281/zenodo.15540310`,
    under CC BY 4.0.
  - The outputs reproduce no AutoLabel log content: no observation-card text, log lines,
    addresses or user names.
  - **Correction (2026-12-08):** `smoke_metrics.json` does reproduce one reference-label fragment
    (`G02`, "Confirm execution context", Execution, `T1059.006`). In the archive, it comes from
    DiagChain's ground-truth file `data/ground_truth/python-demo.gt.json`
    (`ground_truth_status: human_reviewed_reference`). The wording comes from a fixed template in
    DiagChain's MIT-licensed `generate_autolabel_attack_chain.py`. DiagChain's `NOTICE.md`
    classifies "AutoLabel-derived benchmark material" as carrying CC BY 4.0 terms, and its MIT
    licence "does not replace" those terms. The demo incident is described upstream as "a
    synthetic FastAPI service".
- **AutoLabel attribution**, given as a precaution:
  - *AutoLabel: Automated Fine-Grained Log Labeling for Cyber Attack Dataset Generation [Code &
    Documentation & Docker Images]*, by Peng, Yihao and Yiming, Wu (creators as listed on the
    record), version v1, published 2025-05-29 on Zenodo, DOI
    [10.5281/zenodo.15540310](https://doi.org/10.5281/zenodo.15540310), licensed under
    [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Title, creators, version, date and
    licence (`cc-by-4.0`) were read from the Zenodo record's public metadata on 2026-12-08.
  - **Changes made:** DiagChain derived a benchmark incident (`python-demo`) and a reference
    annotation from AutoLabel material. EVIDENT's files contain metrics computed over DiagChain's
    derived version, plus the single reference-label fragment described above. No AutoLabel file
    is redistributed here.

**Unresolved (questions for legal review)**

1. Do these outputs need CC BY 4.0 attribution? They hold metadata (`source_dataset`,
   identifiers), computed metrics, and one reference-label fragment that DiagChain classifies as
   AutoLabel-derived. If they do, is the attribution above (title, creators, DOI, licence link,
   and a statement of changes) sufficient?
2. Is the MIT notice and the MITRE ATT&CK notice in this section sufficient for redistributing
   these outputs publicly?

Until these are answered, no legal clearance is claimed for the DiagChain-derived files.

## 3. Material that is not redistributed

- **Python dependencies** are installed by `uv` from `pyproject.toml` / `uv.lock`. They are
  not vendored into this repository and keep their own licences.
- **Model weights** (GGUF) are not stored in the repository (`models/` is gitignored).
  `scripts/download_model.py` downloads `qwen2.5-0.5b-instruct-q4_k_m.gguf` from the Hugging Face
  repository `Qwen/Qwen2.5-0.5B-Instruct-GGUF`; the weights are governed by that repository's terms,
  which EVIDENT does not restate here.

## Before any public release or mirror

- Section 1: the archive is excluded from this public repository and referred to by URL, commit
  and SHA-256 instead. The open questions in section 2 (EVIDENT files derived from DiagChain)
  still need review.
- Have the final wording of this file reviewed.
- This repository remains **NOT SECURITY-CLEARED** and **NOT PRODUCTION-APPROVED**. See the README.
