# Corpus and ingestion

Baseline implemented for local plain-text (`.md`, `.markdown`, `.txt`), `docling-serve` rich documents (`.pdf`, Office, `.csv`, `.html`, `.adoc`, optional images), and single-operator Google Drive OAuth folder ingestion (`gdrive://<folder_id>` with recursive subfolders, Google Docs/Sheets/Slides export, and stable `external_id` tracking in SQLite `SCHEMA_VERSION = 4`); see [openspec/specs/](../../openspec/specs/) (`multi-format-ingestion`, `document-chunking`, `opensearch-chunk-embedding`) and [openspec/changes/google-drive-ingestion/](../../openspec/changes/google-drive-ingestion/). Webhooks, multi-user ACL sync, and automated retention purging remain `UNDECIDED`.

## Source records and lineage

For each source, record its owner, canonical location, permissions to collect, store, process, and cite it, data classification, and how access can be revoked. Record an identifiable version, effective time, and where the permissions came from. Define how a retrieved record maps to its source ID, source version, chunk ID, and location in the source. Record parser version, chunking configuration, and model and index versions where applicable.

## Lifecycle to specify

| Event | What to specify and verify |
| --- | --- |
| Add or reingest | Permitted sources and identifiers. Verify that replaying a version follows the approved deduplication rules. |
| Update content or ACLs | Which version is served, when the change takes effect, and checks for stale content and revoked access. |
| Delete a source | When access ends and when purging occurs under the policy. Check indexes, caches, snapshots, copies, and citation resolvers. |
| Reindex and recover | Pre-cutover checks, behavior on partial failure, and rollback under the current access and deletion policy. |
| Invalid or untrusted input | Size and format limits, error reporting, isolation, and conditions for safe replay where applicable. |

See the [ingestion rule](../../rules/rag-ingestion.md) and [threat model](../security/threat-model.md).
