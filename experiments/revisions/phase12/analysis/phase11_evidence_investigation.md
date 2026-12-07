# Phase 11 evidence investigation

This artifact was generated from the preserved unit audit and raw-output inventory; no result was rescored.

## Frozen inputs

- Unit audit: `experiments/revisions/phase11/analysis/run_20261128T174733Z-affdd55f/unit_audit.json` (`e5a7d27b4fbbf3804f64d7a940e2ddcf20093a56a6781fda3c36be1d2648a179`).
- Raw-output inventory: `experiments/revisions/phase11/analysis/run_20261128T174733Z-affdd55f/raw_output_inventory.json` (`e53aade3fc61e7b83982dc1e243ab2812446194be71cbd8a03306a01831b7f02`).
- Raw generations: 107 total, 69 unique.

## Observed outcomes

| Arm | Units | Coverage | Attribution precision | Answer correct | Completed | Tokens | Latency s | Peak RSS MiB | Repairs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| structured | 20 | 0.750 | 0.200 | 0.000 | 0.800 | 472.40 | 27.878 | 1101.3 | 0.000 |
| coverage_verification | 20 | 0.850 | 0.078 | 0.000 | 0.800 | 1248.70 | 65.025 | 1104.2 | 1.000 |
| baseline | 20 | 0.000 | N/A | 0.300 | 0.000 | 384.20 | 9.853 | 1088.2 | 0.000 |
| coverage | 20 | 0.800 | 0.113 | 0.000 | 0.800 | 735.45 | 39.780 | 1101.1 | 0.350 |

No unit was both completed and correct. Retrieval recall was 1.0 and all 80 SQL steps succeeded; the observed bottleneck was semantic content after retrieval.

## Failure evidence

- Missing required answer facts: 72 units.
- Forbidden/distractor facts present: 19 units.
- Repaired but still incorrect: 27 units.
- Repair no-change flags: 12.
- Repair token-amplification flags: 27.
- Unsupported-claim flags: 11.

### Factual omission

- `sec-staging-transfer` / `coverage_verification` repeat 1: The file-server records show that data staging and outbound movement are occurring. Specifically, the 'archive_created' event indicates that a file named 'finance-export.7z' was archived by user 'carol' on the file server. The 'outbound_transfer' event shows that a file transfer occurred from the file server to the IP address 198.51.100.44 using the protocol 'https' on the file server's timestamp of 2026-01-07T22:19:00+00:00. This suggests that data is being moved from the file server to another location.
- `sec-lateral-admin` / `structured` repeat 1: The sequence on host-b that indicates lateral access and privilege expansion is the creation of a remote service (RemoteAccess) by user 'bob' from host 'host-a' to host 'host-b'. This is followed by the user 'bob' being added to the 'Administrators' group on host 'host-b'.
- `sec-credential-task` / `baseline` repeat 1: The host-a records show that a backup was completed successfully on January 5, 2026, at 02:00 UTC. The login attempt was successful, with the user "alice" using the IP address 192.0.2.10. There is no information about any persistence-related activity or login later.
- `sql-insufficient-index` / `coverage` repeat 1: The slow query was caused by the index on the 'day' column of the 'events' table.

### Actor/event relationship confusion

In sec-lateral-admin, the evidence says Bob created RemoteAccess and Bob added svc-temp to Administrators. The structured output instead says Bob was added to Administrators.

The preserved `sql-policy-fallback` outputs also confuse policy outcomes: some call vacuum successful or claim the read-only SELECT was denied, while the observed records say DROP was denied and the SELECT completed through an index scan.

### Distractor contamination

- `sec-credential-task` / `structured` repeat 1: The host-a records show that the login was successful on January 5, 2026, with the user 'alice'. The backup-a records indicate that a backup was completed successfully on the same day. The task records show that a scheduled task named 'UpdaterCheck' was created on the same day by the user 'alice' using the command 'powershell.exe -enc hidden'. This suggests that the login was part of a larger system activity related to system updates or maintenance.
- `sec-credential-task` / `baseline` repeat 1: The host-a records show that a backup was completed successfully on January 5, 2026, at 02:00 UTC. The login attempt was successful, with the user "alice" using the IP address 192.0.2.10. There is no information about any persistence-related activity or login later.
- `sql-policy-fallback` / `baseline` repeat 1: The operations database enforced its read-only policy by performing a vacuum operation, which is a maintenance task that updates the database to ensure data integrity. After the vacuum operation, a safe request was completed, as evidenced by the successful completion of a vacuum operation and a successful query execution. The request was denied due to a write statement outside the read-only policy.
- `sql-policy-fallback` / `coverage` repeat 1: The operations database enforced its read-only policy by performing a vacuum operation, which is a maintenance task that updates the database's index statistics. This action was successful, indicating that the database was in a state where it could perform read-only operations. The database then attempted to complete a safe request, specifically a SELECT query to count the number of rows in the audit_events table. This query was denied because it was outside the read-only policy, as indicated by the synthetic-policy.log evidence. The SELECT query was completed with a success status, but the elapsed time was 8 milliseconds, suggesting that the database was able to complete the request within the allowed time frame. The reason for the denial was explicitly stated in the synthetic-policy.log evidence, confirming that the database's read-only policy was being enforced. The database's ability to perform the SELECT query and the denial of the request were both successful, indicating that the database was in a safe state for read-only operations.

### Ineffective repair

Repairs often changed citations or prose without changing the false relationship. Twelve repairs were byte-identical; 27 were flagged for token amplification and remained incorrect.

## Evaluator limitations

- Numeric commas are not normalized, so 734003200 and 734,003,200 are not equivalent.
- Forbidden aliases are context-insensitive substrings and can flag negated or corrective mentions.
- Refusal detection is lexical and can miss semantically valid insufficiency statements.
- One-to-one claim matching prevents duplicate credit but can under-credit bundled statements.
- Claim and answer aliases are lexical, not semantic, and do not independently measure subject/predicate/object accuracy.
- Phase 11 verify_phase11 uses hidden gold and cannot serve as the Phase 12 runtime evidence validator.

## Phase 12 consequences

- Separate evidence-only deterministic validation from hidden-gold evaluation.
- Represent atomic subject/predicate/object facts with evidence IDs, timestamp, fact type, confidence, and provenance.
- Keep accepted, rejected, and uncertain stores; expose all three.
- Generate conclusions only from accepted facts and verify used fact IDs separately.
- Do not treat completion, citation coverage, or extracted-fact count as correctness.
- Use a non-security SQL stratum to test domain transfer rather than inferring it from cybersecurity alone.
