# Tasks

Implement against the [opensearch-chunk-embedding spec](specs/opensearch-chunk-embedding/spec.md) and [design](design.md). Use synthetic fixtures under `tests/fixtures/` and never commit real `.env` secrets.

## 1. Infrastructure & dependencies

- [x] 1.1 Add `docker-compose.yml` (single-node `opensearchproject/opensearch`, HTTPS + `OPENSEARCH_INITIAL_ADMIN_PASSWORD` from `.env`, healthcheck, persistent volume) and `.env.example`.
- [x] 1.2 Add `opensearch-py`, `httpx`, and `python-dotenv` to `pyproject.toml` and install into `.venv`.

## 2. Configuration & embedding client

- [x] 2.1 Implement `src/rag/config.py` to load `OpenSearchConfig` and `EmbeddingConfig` from `.env` / environment variables without exposing secrets.
- [x] 2.2 Implement `src/rag/embeddings.py` with `OpenAICompatibleEmbedder`, batching, dimension validation, and OpenRAG-style `normalize_model_name` / `embedding_field_name` helpers.

## 3. OpenSearch store & SQLite v2 metadata lifecycle

- [x] 3.1 Implement `src/rag/opensearch_store.py` (`ensure_index`, `upsert_revision_chunks`, `mark_removed`, `current_passages`, `count_current_passages`, `knn_search` helper) with `faiss` HNSW `cosinesimil` mapping and mismatch guards.
- [x] 3.2 Update `src/rag/storage.py` to `SCHEMA_VERSION = 2` (remove `chunks` table, add `current_embedding_model` on `documents`, support v1 → v2 migration while refusing unknown schema versions).
- [x] 3.3 Update `src/rag/ingest.py` and `src/rag/cli.py` to coordinate embedding + OpenSearch chunk persistence + SQLite metadata commits, including `--no-embed` and OpenSearch-backed `rag show`.

## 4. Verification & documentation

- [x] 4.1 Update and expand unit tests (`tests/test_embeddings.py`, `tests/test_opensearch_store.py`, `tests/test_storage.py`, `tests/test_ingest.py`, `tests/test_cli.py`) using in-memory fakes for OpenSearch and embedding HTTP calls.
- [x] 4.2 Add Docker OpenSearch integration test (`tests/test_opensearch_integration.py`, gated by `RAG_RUN_OPENSEARCH_IT=1`) and run it against the live Docker Compose OpenSearch container (`faiss` 2560-dim index, chunk upsert, `is_current` lifecycle, `knn` query, `rag ingest --no-embed` + `rag show`).
- [x] 4.3 Update `README.md`, validate `openspec validate opensearch-chunk-embedding --strict`, and record verification results here.

### Verification results (2026-11-14)

- Environment: Python 3.13.18, `opensearch-py==3.2.0`, `httpx==0.28.1`, `python-dotenv==1.2.4`, `opensearchproject/opensearch:3.8.0` via Docker Compose (`rag-opensearch` on `https://127.0.0.1:9200`).
- `.venv/bin/pytest -v`: `42 passed, 1 skipped in 0.43s` (integration test skipped when `RAG_RUN_OPENSEARCH_IT` is unset).
- `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`: `43 passed in 4.15s` (`PASS`), verifying live HTTPS OpenSearch index creation (`chunk_embedding_qwen3_embedding_4b_q8_0`, `faiss` `cosinesimil`, 2560 dims), mismatch refusal, idempotent rerun, revision update, removal, and `knn_search`.
- Live HTTPS auth & CLI E2E check: unauthenticated `curl -sk https://localhost:9200` returned `401`; `.venv/bin/rag ingest tests/fixtures/sample_corpus --no-embed` + `.venv/bin/rag show huong-dan-van-hanh.md` ingested `new: 2`, `current passages: 4`, and read chunks back from OpenSearch (`PASS`).
- `openspec validate opensearch-chunk-embedding --strict`: `Change 'opensearch-chunk-embedding' is valid` (`PASS`).
- **Not yet run:** Live remote embedding API test against Kaggle/ngrok (`RAG_EMBEDDING_BASE_URL` / `RAG_EMBEDDING_API_KEY` left blank in `.env` for the operator to supply and test when the Kaggle notebook session is active).
