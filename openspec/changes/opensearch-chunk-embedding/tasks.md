# Tasks

Implement against the [opensearch-chunk-embedding spec](specs/opensearch-chunk-embedding/spec.md) and [design](design.md). Use synthetic fixtures under `tests/fixtures/` and never commit real `.env` secrets.

## 1. Infrastructure & dependencies

- [ ] 1.1 Add `docker-compose.yml` (single-node `opensearchproject/opensearch`, HTTPS + `OPENSEARCH_INITIAL_ADMIN_PASSWORD` from `.env`, healthcheck, persistent volume) and `.env.example`.
- [ ] 1.2 Add `opensearch-py`, `httpx`, and `python-dotenv` to `pyproject.toml` and install into `.venv`.

## 2. Configuration & embedding client

- [ ] 2.1 Implement `src/rag/config.py` to load `OpenSearchConfig` and `EmbeddingConfig` from `.env` / environment variables without exposing secrets.
- [ ] 2.2 Implement `src/rag/embeddings.py` with `OpenAICompatibleEmbedder`, batching, dimension validation, and OpenRAG-style `normalize_model_name` / `embedding_field_name` helpers.

## 3. OpenSearch store & SQLite v2 metadata lifecycle

- [ ] 3.1 Implement `src/rag/opensearch_store.py` (`ensure_index`, `upsert_revision_chunks`, `mark_not_current`, `current_passages`, `count_current_passages`, `knn_search` helper) with `faiss` HNSW `cosinesimil` mapping and mismatch guards.
- [ ] 3.2 Update `src/rag/storage.py` to `SCHEMA_VERSION = 2` (remove `chunks` table, add `current_embedding_model` on `documents`, support v1 → v2 migration while refusing unknown schema versions).
- [ ] 3.3 Update `src/rag/ingest.py` and `src/rag/cli.py` to coordinate embedding + OpenSearch chunk persistence + SQLite metadata commits, including `--no-embed` and OpenSearch-backed `rag show`.

## 4. Verification & documentation

- [ ] 4.1 Update and expand unit tests (`tests/test_embeddings.py`, `tests/test_opensearch_store.py`, `tests/test_storage.py`, `tests/test_ingest.py`, `tests/test_cli.py`) using in-memory fakes for OpenSearch and embedding HTTP calls.
- [ ] 4.2 Add Docker OpenSearch integration test (`tests/test_opensearch_integration.py`, gated by `RAG_RUN_OPENSEARCH_IT=1`) and run it against the live Docker Compose OpenSearch container (`faiss` 2560-dim index, chunk upsert, `is_current` lifecycle, `knn` query, `rag ingest --no-embed` + `rag show`).
- [ ] 4.3 Update `README.md`, validate `openspec validate opensearch-chunk-embedding --strict`, and record verification results here.
