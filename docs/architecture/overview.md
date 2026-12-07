# Architecture overview

## Execution path

1. A scenario loader verifies the synthetic dataset manifest and file SHA-256 values.
2. Evidence records are loaded into a run-local DuckDB database.
3. `ScenarioSQLTool` validates a read-only query, creates an isolated in-memory database containing only that scenario, and returns observed evidence IDs.
4. The prompt renderer exposes only evidence ID, timestamp, source, entity, and content. Gold claims, support mappings, required-evidence lists, and expected answers are excluded.
5. One of four agent arms generates an investigation. Structured arms receive the `InvestigationOutput` JSON Schema.
6. Coverage and deterministic verification run post hoc for every arm. Arms 3 and 4 may request bounded repairs; arm 4 also receives verification errors.
7. The evaluator writes raw generations, typed issues, usage, resource samples, metrics, paired bootstrap intervals, a Markdown report, and hashed manifests.

## Optional model-driven retrieval

`POST /investigate_query` runs a separate bounded query loop. The model proposes a read-only SQL action or a final action; every proposed query passes through `ScenarioSQLTool`, and at most three queries are allowed. Raw result rows never re-enter the prompt: the tool response includes query shape/counts plus canonical records re-rendered through the visible-evidence allowlist, so aliases cannot leak evidence metadata or gold labels. This loop is evaluated separately and is never inserted into the controlled four-arm comparison.

## llama.cpp schema boundary

Pydantic supplies the canonical contract for post-generation validation. For llama.cpp only, local `$ref` entries are inlined and string-length bounds are removed from the wire grammar because the native converter expands those bounds into recursive rules. Types, object properties, required fields, enums, array items, numeric bounds, and additional-property policy remain constrained. Invalid output is still rejected and preserved verbatim.

## Trust boundaries

- SQL is restricted to one SELECT/WITH statement, the `evidence` table and CTEs, row limits, and scenario-size limits.
- File, network, and administrative functions are denied.
- Every SQL execution uses a fresh scenario-isolated in-memory database.
- The API binds to `127.0.0.1` by default and has no authentication; it must not be publicly exposed without a security review.
- Model output is untrusted. It is schema-validated and deterministically checked, never silently corrected.

## Result interpretation

The built-in dataset is synthetic and tests the mechanism, not official benchmark performance. Retrieval precision/recall use observed IDs and hidden gold support sets; citation recall uses required evidence actually cited. Fixture-backend token counts are estimates. VRAM remains `null` on the CPU-only host. A missing or zero-denominator rate is reported as `N/A`, not zero.
