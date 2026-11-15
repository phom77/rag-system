# Design

## Context

`feat/local-markdown-chunking` established deterministic discovery, normalization, splitting (`RecursiveCharacterTextSplitter`), and SQLite persistence (`SCHEMA_VERSION = 1`). This change moves passage storage and vector embeddings to a local Docker OpenSearch service while keeping SQLite as the transactional metadata and run-audit store.

## Goals / Non-Goals

**Goals:**
- Host OpenSearch locally via `docker-compose.yml` over HTTPS with password auth configured from `.env`.
- Support 2560-dimensional embeddings from `qwen3-embedding:4b-q8_0` (and other OpenAI-compatible models) using OpenSearch's `faiss` HNSW `knn_vector` engine (`space_type: cosinesimil`).
- Follow OpenRAG's per-model dynamic vector field convention (`chunk_embedding_<normalized_model_name>`) so switching models does not silently mix incompatible vectors.
- Preserve atomic per-file revision switching and idempotency across SQLite and OpenSearch.

**Non-Goals:**
- Implementing retrieval/ranking queries, RAG answer generation, OpenSearch OIDC/DLS multi-tenancy, or non-Markdown parsers.

## Decisions

### 1. Docker OpenSearch topology (Option A)
- Use `opensearchproject/opensearch:3.8.0` (single-node) in `docker-compose.yml` with `OPENSEARCH_INITIAL_ADMIN_PASSWORD=${OPENSEARCH_PASSWORD}` and built-in demo HTTPS on port `9200` (and optional `opensearch-dashboards` under `profiles: ["tools"]`).
- *Alternative rejected:* `langflowai/openrag-opensearch` with JVector/OIDC/DLS (`Option B`), which adds custom UBI image and security-admin complexity not needed for a single-operator local RAG store.
- *Why `faiss` over `lucene`:* `qwen3-embedding:4b-q8_0` produces 2560-dimensional vectors, which exceed Lucene HNSW's dimension cap, whereas OpenSearch `faiss` supports `cosinesimil` and high dimensions natively.

### 2. Hybrid persistence boundary (SQLite v2 + OpenSearch)
- **SQLite (`data/rag.sqlite3`, `SCHEMA_VERSION = 2`)** retains `corpora`, `documents` (with new column `current_embedding_model`), `revisions`, `chunk_configs`, `runs`, and `run_files`. The `chunks` table is removed.
- When opening an existing v1 database, `_ensure_schema` migrates v1 → v2 atomically by adding `current_embedding_model`, resetting `current_revision_id`, `current_config_id`, and `current_embedding_model` to `NULL` on `documents` (so the next `ingest` indexes those files into OpenSearch), dropping `chunks`, and setting `PRAGMA user_version = 2`. Unknown versions remain refused with `SchemaError`.
- **OpenSearch (`rag_chunks` index by default)** stores one document per chunk (`_id = chunk_id`), containing:
  - Lineage & location: `chunk_id`, `corpus_id`, `doc_id`, `source_path`, `revision_id`, `config_id`, `ordinal`, `text`, `start_char`, `end_char`, `start_line`, `end_line`, `heading_path`, `is_current`, `indexed_at`.
  - Embedding metadata: `embedding_model`, `embedding_dim`, and dynamic field `chunk_embedding_<normalized_model>` (`knn_vector`, `dimension`, `faiss` HNSW `cosinesimil`, `ef_construction=100`, `m=16`).

### 3. Per-file ordering & failure isolation
For each file whose `(revision_id, config_id, embedding_model)` differs from `documents`:
1. Split normalized text into passages (`split_markdown`).
2. Unless `--no-embed` is passed, embed all passage texts in batches (`batch_size <= 256` default `64`) via `POST /v1/embeddings` and validate vector count and uniform dimensionality.
3. Ensure the OpenSearch index and dynamic `chunk_embedding_<model>` mapping exist (fail fast if an existing mapping has a conflicting type or dimension).
4. Bulk-index the new revision's chunks (`_id = chunk_id`, `is_current = True`). If bulk indexing fails partway, delete any chunks created for that `(doc_id, revision_id, config_id)` when it was not already the active revision, leaving previous state intact.
5. Mark any older chunks of `doc_id` (matching `doc_id` where `revision_id != current` or `config_id != current`) as `is_current = False`.
6. Commit the updated `documents`, `revisions`, and `chunk_configs` rows in SQLite.
If any step fails, the exception is caught per file, recorded as `failed` in `RunReport`, and previous SQLite + OpenSearch state for that file remains intact.

### 4. Configuration & secrets
- Load `.env` via `python-dotenv` (`load_dotenv(override=False)`) so shell environment variables still take precedence.
- Store `OPENSEARCH_PASSWORD` and `RAG_EMBEDDING_API_KEY` only in `.env` (git-ignored) and never print or log secrets.

## Risks / Trade-offs

- [Self-signed HTTPS cert in default `opensearchproject/opensearch` container] → Default `OPENSEARCH_VERIFY_SSL=false` for local dev with an option `OPENSEARCH_CA_CERTS` for verified TLS; warn clearly in `.env.example`.
- [Crash between OpenSearch update and SQLite commit] → OpenSearch receives new chunks first and SQLite commits last, so a subsequent rerun re-checks SQLite, sees the revision was not committed, and idempotently overwrites `_id = chunk_id` without creating duplicates.
- [Switching embedding models on an existing index] → OpenSearch adds a separate `chunk_embedding_<new_model>` field; SQLite detects `current_embedding_model != target_model` and re-embeds documents under the new model.

## Migration Plan

Existing `data/rag.sqlite3` v1 files upgrade automatically to v2 (resetting active pointers so documents are re-ingested into OpenSearch). Deleting the Docker volume `opensearch-data` and `data/rag.sqlite3` cleanly resets local state.
