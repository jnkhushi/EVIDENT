# Phase 12 typed fact schema

Version: `phase12-v1`, frozen 2026-11-29.

## Atomic fact

| Field | Contract |
|---|---|
| `fact_id` | Unique `F1`-style identifier within one extraction |
| `subject` | Actor, entity, event, query, table, or record identity |
| `predicate` | Controlled relation vocabulary |
| `object` | Target, result, value, group, plan, or explicit unknown |
| `timestamp` | UTC ISO timestamp or null when time is not applicable |
| `evidence_ids` | One to five observed scenario-local IDs |
| `confidence` | Extractor confidence in [0,1] |
| `fact_type` | Controlled event/relation/metadata/gap type |
| `provenance` | Evidence ID plus a quote present in that record |
| `uncertainty` | Optional explicit unresolved interpretation |

One fact expresses one subject-predicate-object relation. Bundled statements are split. A missing value is represented explicitly with `reports_missing` and an unknown/null object; it is never inferred from silence. Actor and target are separate: "Grace added Ivan to Operators" has subject Grace and object Ivan to Operators.

## Stores and decisions

Every extracted fact receives exactly one terminal runtime decision:

- **accepted**: all deterministic evidence checks pass and confidence is at least 0.65 with no explicit uncertainty;
- **rejected**: at least one deterministic error; the fact and every issue remain inspectable;
- **uncertain**: checks pass but confidence is below 0.65 or uncertainty is explicit.

Rejected facts are never passed to a conclusion generator. Uncertain facts are also excluded. The original extraction is retained alongside all three stores.

## Conclusion contract

`typed_constrained` emits:

```json
{"conclusion":"...","used_fact_ids":["F1"],"mode":"answerable"}
```

`mode` is `answerable` or `insufficient`. Every used ID must exist and be accepted. At least one accepted fact is required, including for an insufficient-evidence conclusion; this prevents unsupported blanket refusal. The verifier checks that IDs are accepted and that named/numeric conclusion values occur in the used accepted facts. Hidden-gold correctness is measured separately and never supplied to this verifier.

## Predicate compatibility

Authentication events allow `authenticated` or `authentication_failed`; task/service/archive events allow `created`; membership events require actor subject and target/group object; transfer events require `transferred_to`; query records allow execution, plan, duration, row, or missing-plan predicates; duplicate checks require duplicate relationships; revision records preserve timestamp and supersession semantics; gap facts require explicit missing/null/unknown evidence.

## Evaluation schema

Hidden `typed_gold` facts have canonical subject/object aliases and evidence IDs. Matching is one-to-one by predicate and evidence overlap, followed by field comparison. Empty prediction or gold sets yield null ratios. Field metrics and evidence attribution are reported independently from whole-fact accuracy. Gold is prohibited in runtime validation and model context.

## API exposure

Production integration must expose extracted, accepted, rejected, uncertain facts, validation issues, provenance, conclusion support, and explicit unsupported conclusions. The schema is additive and preserves all original API response fields.
