# Phase 12 control-character JSON extraction correction

Date: 2026-11-29

Status: applied after the corrected pilot (`phase12-pilot-20261128T204514Z-6e515d62`) and before the corrected-pilot rerun and full run.

## Preserved diagnostic evidence

The corrected pilot is retained at:

`experiments/revisions/phase12/results/corrected_pilot/runs/phase12-pilot-20261128T204514Z-6e515d62`

It completed 24 units with zero runner exceptions but reported two schema failures:

- `sec-lateral-admin` / `structured` / repeat 1
- `sec-lateral-admin` / `coverage` / repeat 1

Both failures are preserved with their raw outputs and error records in the run's `results.json` and `manifest.json`. They are not deleted, rescored, or hidden.

## Root cause

The two failures were a JSON-extraction defect, not a model schema violation.

The model emitted a semantically valid `LegacyOutput` wrapper whose `conclusion` string contained literal newline characters (a multi-line `1. ... 2. ... 3. ...` narrative). llama.cpp's JSON grammar permits raw control characters inside JSON strings, so the grammar-constrained generation accepted them. Python's default `json.loads` is strict and rejects literal control characters with `Invalid control character at`.

`extract_json_text` in `src/evident/inference/structured.py` then fell through to its recovery scan, which returns the first `{` that parses in isolation. That first parseable object was the first element of `claims` (a single claim with `claim_id`, `statement`, `evidence_ids`), not the top-level wrapper. The claim object was validated against the `LegacyOutput` schema, producing the misleading errors:

```
$: Additional properties are not allowed ('claim_id', 'evidence_ids', 'statement' were unexpected)
$: 'conclusion' is a required property
$: 'claims' is a required property
```

The raw output stored in the attempt record is the full wrapper, which is why the raw bytes and the validation errors appeared contradictory. This is the same class of measurement defect documented for capability attempt seven (schema argument replacement), where the artifact understated what the model actually produced.

## Correction

Minimal change in `src/evident/inference/structured.py`:

- `extract_json_text` now parses with `json.loads(..., strict=False)` and `json.JSONDecoder(strict=False)`, so literal control characters inside strings no longer force the sub-object recovery path.
- `StructuredGenerator.generate` now parses the extracted text with `json.loads(..., strict=False)` for the same reason.

No schema, validator rule, prompt, fact schema, dataset, gold annotation, arm, metric, contrast, threshold, seed, or decoding setting was changed. Schema validation still runs the full `Draft202012Validator` against the parsed object, so genuine schema violations (including a real `claims` type error) still fail. The correction only fixes which object is extracted and parsed; it does not relax validation.

## Regression tests

Added to `tests/unit/test_inference.py`:

- `test_extract_json_tolerates_literal_control_chars_in_strings`: a wrapper with a literal newline in `conclusion` is extracted whole and validates, with the nested claim preserved.
- `test_control_char_repair_does_not_mask_real_schema_violation`: a wrapper with a real `claims` type error still fails validation after the fix.

Verification after correction:

```text
13 passed (tests/unit/test_inference.py)
35 passed (experiments/revisions/phase12/tests/test_phase12_harness.py)
```

## Harness traceability

The production source hash for `src/evident/inference/structured.py` changes with this correction. The new corrected-pilot rerun and any subsequent full run record the live production source hashes in their manifests, so the extraction fix is traceable alongside harness and dataset hashes. The Phase 10/11 baselines and the original Phase 12 diagnostic and corrected-pilot runs remain read-only.

## Next gate

The corrected pilot is rerun under the unchanged protocol with a new unique run ID. The pilot must complete 24 units with zero runner exceptions and zero schema failures. Only then may the 192-unit full run proceed. Any remaining failure is reported as a negative feasibility result rather than tuned away.

## Corrected-pilot rerun outcome

The corrected pilot was rerun with the real 1.5B model under the unchanged frozen protocol (same dataset, gold, six arms, metrics, contrasts, model, seed, temperature, context size, thread count, and one pilot repeat). New unique run ID:

`phase12-pilot-20261129T130048Z-6e515d62`

Result: 24 units, zero runner exceptions, **zero schema failures**. The two previously failing `sec-lateral-admin` units (`structured` and `coverage`) are now schema-valid. The original `phase12-pilot-20261128T204514Z-6e515d62` run and the earlier diagnostic pilot remain preserved and unmodified. The pilot gate is satisfied; the 192-unit full run proceeds under the same frozen protocol.