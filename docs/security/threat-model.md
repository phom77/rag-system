# Security threat model

Use this template during discovery. Assets, actors, flows, and deployment boundaries — TBD. ACLs, tenant isolation, storage, retention, and data recipients — UNDECIDED.

## Inventory and trust boundaries

Identify source corpora, derived content, indexes, caches, requests, credentials, citations, logs, and backups where present. Record who controls each component, applicable permissions, purpose, data crossing each boundary, and processing and storage locations. Check the boundaries from source to ingestion, principal to retrieval, evidence to model, citation to source, and application to telemetry or vendors where applicable.

| Threat to consider | Evidence for applicable controls |
| --- | --- |
| Retrieval beyond scope or across tenants | Tests for denial before retrieval, cache isolation, and authorization when resolving citations. |
| ACL change or source deletion | Verify that revoked content cannot be accessed through old links, indexes, caches, or restores. |
| Prompt injection or data poisoning in documents | Use authorized fixtures to verify that source text cannot change instructions, tool permissions, or data export policy. Check provenance and how invalid sources are handled. |
| Sensitive data crosses a trust boundary | Review data flows, vendor payloads, logs, and traces against allowlists, retention and deletion policy, and permission to send the data. |
| Ingestion of untrusted sources | Verify allowed sources and formats, processing limits, and isolation on failure. |
| Misleading answers or citations | Check evidence, citation resolution, and no-answer behavior using versioned data. |

For each applicable threat, record triggering conditions, affected assets, controls, checks, owners, and residual risk. Risk ratings and acceptance — TBD. [Security rule](../../rules/security-privacy.md)
