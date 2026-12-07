# Phase 12 pre-full correction addendum

Date: 2026-11-29

Status: applied after the diagnostic pilot and before the corrected capability gate, pilot, and full run.

## Preserved diagnostic evidence

The original pilot is retained at:

`experiments/revisions/phase12/results/runs/phase12-pilot-20261128T195015Z-6e515d62`

It completed 24 units with zero runner exceptions, but one typed extraction was truncated at 512 completion tokens and failed schema validation. Under the frozen protocol this blocks progression to the full run.

Measured diagnostic outcomes:

- Typed validation and constrained conclusion each refused all four pilot scenarios.
- Each had a 0.75 false-refusal rate and 0.00 conclusion correctness.
- No typed-validation fact was accepted; all six extracted facts in that arm were rejected.
- Typed extraction had 0.00 atomic precision and recall in this four-scenario sample.
- One schema-invalid unit occurred in `sec-lateral-admin / typed_extraction`.
- Models copied instructional labels into provenance quotes; those quotes were correctly rejected.

The 12 rejected diagnostic facts produced 20 issue records: six absent provenance quotes, six duplicate signatures, four predicate/event incompatibilities, two fact-type/event incompatibilities, and two relevance failures. The sole schema-invalid raw output was a truncated top-level object; the parser salvaged an inner bare fact and therefore reported missing root `facts` plus unexpected fact fields. All eight validation/constrained conclusions were the visible no-usable-facts fallback.

These results are negative and remain visible. The diagnostic pilot is not pooled with any corrected run and is not treated as evidence that the typed pipeline works.

Preservation anchors:

| Artifact | SHA-256 |
|---|---|
| Diagnostic pilot manifest | `e308125891051d8bd7ee3d0268472c4db3bb58b82ce7dc242ef534e1f98d75d0` |
| Diagnostic pilot results | `12443b787f014ac45e59cd5e7c11da0d27cd9397fc03988dc8378e5b8c385105` |
| Diagnostic pilot audit JSON | `ebcd9b9e5743af829855dac39f163a0f0b2ce8aacc9ee3a1c3e457faeca9f22a` |
| Diagnostic pilot audit Markdown | `b65f5a68b7cc218e289e790d1f938c3f38fc83fcab395082fe26d86c2bc54b16` |
| Frozen experiment config | `6e515d6246dc62b03e85fb109edcadafc9d08a4b4b2fd641dcecf67af8ef49eb` |
| Frozen dataset manifest | `db56dceb9ddbde086140fee193f4ca5b4da9f159e97028b8938717e3f4292516` |

The dataset, gold annotations, six arms, primary metrics, contrasts, model, seed, temperature, context size, thread count, and repeat count were not changed. The diagnostic audit verifies every preserved result file against its original manifest; its live-harness comparison is expected to be false because the corrections below were applied afterward.

## Corrections

### Generation contract and prompt

- Require one top-level `{"facts":[...]}` object with no surrounding text.
- Limit typed extraction to at most three relevant facts in both the prompt and JSON schema. The dataset has at most two gold facts per scenario; three leaves limited headroom without encouraging the observed five-fact truncation.
- Provide exact observed scalar-value examples for provenance.
- Constrain the request-schema provenance quote to an enum of exact scalar values derived only from observed record content and timestamps. The enum excludes question/requirement text and hidden gold; the evidence-only validator still checks that the selected value occurs in each cited record.
- Explicitly prohibit copying `event=`, `timestamp=`, `fact_type=`, `evidence_id=`, bullet labels, or requirement lines into provenance quotes.
- Preserve all raw generations and schema errors.

### Evidence-only validator

- Reject duplicate `fact_id` values while retaining every extracted fact and decision.
- Reject duplicate evidence references within a fact.
- Require at least one provenance quote for every cited evidence ID.
- Require provenance quotes to be exact substrings of observed record serializations; punctuation, case, and numeric commas are not normalized for provenance.
- Ground subject/object, actor identity, event type, authentication result, membership roles, and timestamps against predicate-supporting records rather than allowing distractor records to launder a claim.
- Check every predicate-supporting timestamp rather than only the first.
- Use conservative inflection stemming for `affecting/affected`, `groups/group`, `joined/join`, `tasks/task`, and `successfully/success`, while preserving double-`s` endings such as `success`.
- Include observed record-content terms in lexical relevance so an explicit missing-user session record is not discarded as irrelevant.
- Keep accepted, rejected, and uncertain stores separate and never silently discard rejected facts.

### Evaluator and analysis

- Match subject, predicate, and object independently with separate one-to-one assignments. A correct field receives credit even when the other fields or evidence link are wrong.
- Normalize thousands commas only in answer and field evaluation, not in provenance validation.
- Replace repeat-level bootstrap resampling with scenario-clustered paired differences: average repeats within scenario, resample scenario differences, and report both scenario-pair and repeat-pair counts.
- Remove two unused evaluator helpers.
- Make the experiment CLI return nonzero when any unit is schema-invalid, even if no runner exception occurred.
- Inventory every production Python source file in new run manifests and verify those live hashes in the run auditor, so the request-schema enforcement fix is traceable alongside harness and dataset hashes.
- Keep every capability attempt in one development-only log and make the latest corrected gate status explicit without deleting the earlier historical pass or failures.

### Controls and tests

- Oracle controls now provide provenance for every cited evidence ID and use a short exact observed event value rather than a potentially truncated whole-record quote.
- Expanded the Phase 12 regression suite from 21 to 35 tests.
- Added coverage for wrapper/shape limits, observed-value provenance enums, duplicate IDs, duplicate evidence links, provenance completeness and exactness, distractor actor/type laundering, multiple timestamps, oracle inflections and session relevance, independent field metrics, numeric commas, successful inflection support, and scenario-clustered bootstrap.
- Verified the dynamic provenance enum against all 48 observed dataset records: zero enum values were absent from the corresponding accepted provenance serializations.

Verification after correction:

```text
35 passed in 1.92s
All checks passed (Ruff)
25 files already formatted
```

## Preserved post-correction capability evidence

Attempt six is preserved at `experiments/revisions/phase12/results/prompt_v3/capability_1_5b.json` with SHA-256 `077275d2b573731c765dd9b87f8a8a5ef32d93b8126d3a6fb5650f26552939a3`. It used the wrapper, three-fact cap, and observed-value examples. All four probes were schema-valid, but all four copied requirement or example text into provenance and were rejected; the membership probe also omitted `probe-ivan`, and the missing-user probe selected the wrong relation. The unchanged gate therefore failed with `valid=4 exact=0`. No pilot was started from that artifact.

The load artifact is `experiments/revisions/phase12/results/prompt_v3/backend_load_capability.json` with SHA-256 `e38110d051f0e564c08ede6684e088d3134384c71b6b3af0e19ca4bf5d365715`. It measured a 7.385-second load and 1052.027 MiB peak RSS on the CPU-only host.

Attempt seven is preserved at `experiments/revisions/phase12/results/prompt_v4/capability_1_5b.json` with SHA-256 `1cdb676c185756decbe91b2af4db185c0d10083a141974f61c3e7c3ea753354d`. It again failed the unchanged gate with `valid=4 exact=0`. Inspection of the raw bytes exposed a measurement defect: every quote was outside the requested observed-value enum, yet the artifact reported `schema_valid=true`. `StructuredGenerator.generate` was replacing `request.json_schema` with the default Pydantic schema whenever its explicit `schema` argument was absent. The dynamic enum therefore never reached the backend or post-generation validator. This attempt is retained but is not treated as a valid test of enum enforcement.

The production fix in `src/evident/inference/structured.py` now selects `schema or request.json_schema or model_type.model_json_schema()`. A regression test supplies an answer outside a request-level enum and requires `schema_valid=false`. The Phase 12 scripted backend was updated to emit an allowed observed scalar rather than an out-of-enum serialization fragment. No prompt, fact schema, validator rule, dataset, gold annotation, or gate threshold changed in this enforcement correction.

Attempt seven's load artifact is `experiments/revisions/phase12/results/prompt_v4/backend_load_capability.json` with SHA-256 `6a564cc60d6ba094644328b9aabc9fad32dc15e35697e73000d697e1ea715bfa`.

Attempt eight is preserved at `experiments/revisions/phase12/results/prompt_v4_enforced/capability_1_5b.json` with SHA-256 `dd6e15381bee4dc4ff5ac1cc1b53e3f79d4792a6c3c59e0606e9ab2b36d4c1dc`. The enum was now enforced: all emitted quote values were allowed. The gate still failed with `valid=4 exact=0` because the enum included `record.timestamp.isoformat()` (`+00:00`) while the observed record serialization used `Z`; the timestamp quote was correctly rejected as absent. A deterministic replay of the frozen facts with only that quote replaced by the observed `Z` value accepted the authentication and revision facts, confirming the serialization mismatch rather than a semantic validator failure.

Attempt nine derives timestamp prompt examples and provenance enum values from `record.model_dump(mode="json")["timestamp"]`, matching the validator's record serialization. A regression test now requires every enum value for the fixture record to occur in an accepted provenance serialization. No fact schema, validator rule, dataset, gold annotation, or gate threshold changed. Attempt nine is preserved at `experiments/revisions/phase12/results/prompt_v5/capability_1_5b.json` with SHA-256 `51eb5d9094609aa08b6c32c065b6828c34f9a54f4f126af482790c16c581a0f0`. It passed the unchanged gate with `valid=4 exact=2`: the authentication and revision facts were exact accepted facts; the membership fact omitted its target identity, and the missing-user fact was accepted by the lexical validator but did not match the exact expected relation. Code inspection then found that `visible_records` still serialized timestamps as `+00:00` while the schema, examples, and validator used observed `Z`. Attempt ten changes only that visible serialization to the same `model_dump(mode="json")` timestamp and adds a regression assertion that the visible JSON, enum, and provenance serialization agree.

Attempt ten reran the unchanged gate under this canonical observed representation and passed with `valid=4 exact=2`. It is preserved at `experiments/revisions/phase12/results/prompt_v6/capability_1_5b.json` with SHA-256 `6156dcb8191810d7bad4eea39d31b26ad1cab57a528279c8f62e54bdc29899f6`. Authentication and revision were exact accepted facts; membership still omitted its target identity, and the missing-user probe emitted three duplicate process-start facts instead of the expected missing-user relation. Its load artifact is `experiments/revisions/phase12/results/prompt_v6/backend_load_capability.json` with SHA-256 `486d926d265b09f43524d6fb168f22a4ac4c6dc1389f5923175a0b52b518b869`; it measured a 9.459-second load and 1118.855 MiB peak RSS on the CPU-only host. Attempts six through ten are development diagnostics, not benchmark scores.

## Harness traceability

| File | Diagnostic hash | Corrected hash |
|---|---|---|
| `src/evident/inference/structured.py` | NOT VERIFIED | `6a1068a7b26410a2685e8b9b1be7620cfc6e6b5fc1dd89c8a4ec4bb2c9ac9bf4` |
| `harness/agent.py` | `e38fc9417672f5d2c6ba8e9bd225eba75ec31bce399ba67fb7451000c81dbb8b` | `35f808212dbab474cabbee145dcb1f4f071046fd727c1c6ff026ee8ff52c9981` |
| `harness/experiment.py` | NOT VERIFIED | `b82089125c1840fd2959c83f964e1c9357a0b29a242dc15bed82b7b1c2b2ba58` |
| `harness/capability.py` | NOT VERIFIED | `44d1e3c179d5d0f1c38465a35ebd7cd1a555e923830f2e1af80911f47e2fb0d5` |
| `harness/analysis.py` | `9567ef1bce1e26119bb660eef2345a711fb2a73b61d789a2ae61679420343a64` | `24f99402abfb7cdb4a6e268a05e3f3b25a621499c348bc22d8a45a8358c9a399` |
| `harness/contracts.py` | `3351995765cbb100130366136b56d3e71120253360d14b400dc8d77a44d5e109` | `1d5cf9f3198aee5c2f02a61f86fb3d46619f46025de4420f168ee56c690e5514` |
| `harness/controls.py` | `387b17a4dcfe8d2b85f15cd9260879528d5026d9dade755fabaaef574b10ac5a` | `9c4a7e08446d3ec18742f38c76b9b65f7397e88bf25e0a2ea5e0ffdaa741fa16` |
| `harness/evaluator.py` | `ae0a4c75bc30b31adf875daa7feb206f3ca797be07314522649f428c6be5a20c` | `dd993cbc5781da4980fe29b215680889c0d6d45698d8aac82b6b74d740ccf10a` |
| `harness/validator.py` | `20eb45048788381ce5d0f3c1b1be573f94576a055689501d777976c438b0a497` | `949081ba0c3774eff1ad2054a374e25e41ee10c01008e4a54d24619b58530f7e` |
| `scripts/run_phase12.py` | `ce106f6dfb7ee82eb909eafae4b37147e10b761831df5f312b709a30f1c53c55` | `3f568016e349f942d129ff33cd7f064947bfd37c4090235250cb0e50c3794446` |
| `scripts/analyze_capability_attempts.py` | NOT VERIFIED | `25b66be9c6114e1029b7f4cf1f013e5b0f9c57a697b88a544c61fbcb82215d30` |
| `scripts/analyze_phase12_run.py` | NOT VERIFIED | `9eef69d6d3c156f501d74244b864549f3884f6e1b748d0f77698fd010d00d62b` |

Each new run manifest records the live harness, script, and production-source hashes present at completion.

## Residual limitations

- The validator is lexical and rule-based, not a complete semantic reasoner.
- Provenance exactness is necessary but does not prove that a quoted value supports the entire relationship.
- Answer evaluation still uses lexical aliases, context-insensitive forbidden substrings, and lexical refusal markers.
- The canonical `p12-sec-duplicate-task` object `duplicate ingestion` contains `ingestion`, which is not explicit in the observed evidence. The corrected oracle control therefore still rejects that one canonical fact for `object_not_grounded`. The gold and dataset were not edited to force a pass; this remains an annotation/runtime-vocabulary limitation.
- Capability probes are development-only and excluded from benchmark results.
- The corrected pilot and full run evaluate the corrected pipeline, not the original diagnostic prompt. They are not independent replication of the discarded diagnostic configuration.
- All scenarios remain synthetic controlled fixtures. No official benchmark reproduction or broad generalization claim is made.

## Next gate

Attempt ten was the final pre-pilot capability rerun under the corrected measurement contract and passed the unchanged gate. No further prompt, fact-schema, validator, dataset, or threshold tuning will be used to force a pass; a failed pilot will be reported as a negative feasibility result.
The corrected 24-unit stratified pilot must complete without schema or resource failure. Only then may the 192-unit full run proceed. Any failed pilot or negative result will be preserved and reported rather than tuned away.
