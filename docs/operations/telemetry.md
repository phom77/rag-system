# Telemetry

Telemetry backend, exporters, sampling, retention, and read permissions — UNDECIDED. SLOs — TBD. Each signal needs a purpose, owner, schema, and data policy before collection.

| Stage, if present | Candidate signals to confirm |
| --- | --- |
| Ingestion | Processing outcome, duration, freshness, and failures in ACL synchronization, deletion, or reindexing. |
| Retrieval | Latency, empty results, candidate counts at authorized boundaries, errors, and index version. |
| Generation and citations | Latency, abstentions, citation check results, provider errors, and usage units where applicable. |
| End-to-end pipeline | Safe correlation ID, status, latency, and error classes with controlled cardinality. |

Define allowed fields, redaction, destinations, storage locations, read access, retention, and deletion before integration. Collect raw queries, prompts, chunks, or answers only with specific approval. Check success and failure logs and traces for correlation across stages and disclosure outside the authorized scope. [Observability rule](../../rules/observability.md)
