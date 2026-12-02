# Security threat model

Current scope covers a **single-operator local deployment** (`docker-compose.yml` binding ports to `127.0.0.1`). Multi-user ACLs, identity, tenant isolation, and production retention/purge SLAs remain `UNDECIDED` and out of scope until approved.

## Implemented controls and residual risks

- **Network & secrets:** Compose services bind to `127.0.0.1`; `.env`, `data/`, and benchmark PDFs/reports are git-ignored. *Residual risk:* local OpenSearch uses `OPENSEARCH_VERIFY_SSL=false` for self-signed dev TLS, and external OpenAI-compatible endpoints (e.g., ngrok proxies) transmit queries and retrieved passages off-host.
- **Ingestion boundaries:** Directory discovery ignores hidden files and refuses symlinks (`followlinks=False`). Browser uploads sanitize corpus slugs and filenames, reject unsupported extensions and path-traversal attempts, enforce `max_bytes`, and detect encrypted PDFs. Google Drive folder ingestion uses read-only OAuth (`drive.readonly`) with PKCE (`S256`) and single-use TTL `state`, stores tokens atomically outside SQLite at `data/gdrive_oauth_token.json` (`0600`, git-ignored, excluded from API responses and `repr()`), skips shortcuts, sanitizes Drive display names, and enforces `max_bytes` on streaming downloads/exports.
- **Prompt injection & citation integrity:** Retrieved chunks are wrapped in `<evidence>` blocks with `</evidence>` escaping and untrusted-data instructions; LLM outputs are parsed strictly as JSON and every citation is validated against the retrieved candidate set (withholding the answer on any invalid or missing citation).
- **Access control & deletion:** Corpus scoping uses `corpus_id` and `is_current=true` filters. Deleting a document marks `status='removed'` in SQLite, sets `is_current=false` in OpenSearch, and unlinks managed upload files, while historical `revisions` rows in SQLite are retained unless purged manually. *Residual risk:* no authentication, RBAC, or per-document ACLs exist yet.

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
