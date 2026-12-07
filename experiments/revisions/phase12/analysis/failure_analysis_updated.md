# Phase 12 updated failure analysis

Run: `phase12-full-20261129T131939Z-6e515d62`
Date: 2026-11-29
Basis: raw-generation inspection plus the failure taxonomy in `audit_phase12-full-20261129T131939Z-6e515d62.json`. This supersedes the "model capability only" framing with an evidence-based multi-layer classification.

## 1. Evidence samples (verbatim-derived)

- **typed_validation, sec-conflicting-auth rep1**: 3 facts extracted, **all 3 rejected `duplicate_fact`** → "Insufficient evidence: no usable atomic facts were produced." The model repeated the same fact signature; the validator correctly rejected duplicates; the pipeline then refused.
- **typed_constrained, p12-sql-ambiguous-join rep1**: 1 fact accepted, but the constrained conclusion was rejected by the support verifier ("not fully supported by accepted facts") → false refusal. The model introduced values not present in the accepted fact.
- **structured, sql-join-duplicates rep1 (correct)**: prose copied observed values (143 duplicate order IDs, 38 customers, 820 ms, 5100 rows) and was scored correct with no typed schema.
- **typed_extraction, sql-scan-stats rep1**: `subject='analytics-db', predicate=has_size, object='events'` — wrong subject/predicate/object role assignment; the model does not reliably map the typed schema roles.

## 2. Failure classification (with evidence)

| Layer | Evidence | Verdict |
|---|---|---|
| Model capability | Wrong S/P/O roles; duplicate facts; omitted facts; ungrounded conclusion values; near-zero atomic precision | **Primary** |
| Schema design | 14 fact_types, 24 predicates, provenance exact-quote + timestamp contract; 1.5B model cannot fill it reliably | **Contributing** |
| System architecture | Two-stage typed pipeline has **no prose fallback**; weak extraction deterministically becomes refusal (typed_constrained 0.812 false refusal) | **Contributing (amplifier)** |
| Prompt design | Detailed extraction prompt still yields wrong roles/duplicates | Minor |
| Extraction limitations | Atomic precision 0.000–0.032; this is the model×schema interaction, not a separate cause | Symptom of model+schema |
| Evaluation limitations | Lexical evaluator; controls show ceiling not full validity; residual leniency/strictness unquantified | **Residual confound, not primary** |
| Dataset limitations | 16 synthetic scenarios, ≥2 gold facts; narrow | Limiting external validity |
| Context/token budget | 1 truncation at 512 tokens (3/192 units) | Minor |

## 3. Why structured beat typed

Structured asks for prose + cited claims, which the model can satisfy by copying observed values. Typed asks for normalized subject/predicate/object with exact provenance and timestamps, which the model cannot do reliably. The typed pipeline then removes the model's weak output (rejection) and refuses, whereas structured prose survives. The deficit is capability + schema demand + no fallback, not evaluator leniency.

## 4. Why typed validation reduced completion

Validation rejected duplicate/ungrounded facts (correct behavior), leaving no accepted facts, so the conclusion stage refused (completion 0.406). The rejection is correct; the completion drop is the architecture converting correct rejection into refusal without a fallback.

## 5. Why constrained conclusions increased false refusal

The support verifier requires every named/numeric value in the conclusion to appear in the used accepted facts. The 1.5B model routinely adds outside values, so support fails and the unit becomes a visible insufficient-evidence conclusion (false refusal 0.812). This is the verifier working as designed against a model that fabricates.

## 6. Why cost rose

Two model stages (extraction + conclusion) plus longer prompts and JSON contracts roughly triple tokens and quadruple latency versus baseline. No correctness gain offsets it.

## 7. Residual evaluator risk

The controls prove the evaluator accepts gold/template (ceiling) but not that it rejects every wrong output or accepts every valid paraphrase. Some model outputs scored wrong could be valid-but-differently-phrased (strictness), and some wrong outputs could slip through (leniency). This is a real but secondary confound; the raw samples show unambiguous model errors, so model capability remains the dominant layer.

## 8. Bottom line

The bottleneck is **model capability for typed extraction, amplified by schema complexity and a no-fallback architecture**, with evaluator quality a residual unquantified confound. This is a more defensible statement than "model not evaluator." It directly motivates the Phase 13 direction (adaptive verification with graceful fallback + evaluator v2).