# Proposal

## Why

The repository already discovers, normalizes, and splits local Markdown documents into traceable passages, storing both metadata and chunks in SQLite. To support semantic retrieval while keeping a clear separation between operational metadata and searchable vector passages, chunks and their embeddings must move to an OpenSearch instance hosted in Docker, referencing the OpenSearch indexing conventions used in OpenRAG.

## What Changes

- Add a single-node Docker Compose setup for OpenSearch (`opensearchproject/opensearch`) with HTTPS enabled and password authentication configured via `.env` (git-ignored).
- Add an OpenAI-compatible embedding client (`POST /v1/embeddings`) configured via `.env` / CLI flags so every ingested chunk is embedded and validated against expected vector dimensions before publication.
- Move chunk storage and vector embeddings out of SQLite into OpenSearch (`rag_chunks` index by default) using a `faiss` HNSW `knn_vector` field named dynamically per model (`chunk_embedding_<normalized_model>`), inspired by OpenRAG.
- Keep SQLite (`data/rag.sqlite3`) for operational metadata (`corpora`, `documents`, `revisions`, `chunk_configs`, `runs`, `run_files`) with `SCHEMA_VERSION = 2`, removing the `chunks` table and tracking `current_embedding_model` on each active document.
- Update `rag ingest` and `rag show` to read/write current chunks from OpenSearch and support an explicit `--no-embed` flag for local chunk-only verification when the remote embedding endpoint is not yet configured.
- **Out of scope:** retrieval/search query CLI or API, LLM answer generation, multi-user ACLs/DLS, OIDC auth inside OpenSearch, and Docling parsing for non-Markdown files.

## Capabilities

### New Capabilities

- `opensearch-chunk-embedding`: Provision local Docker OpenSearch over HTTPS, embed normalized Markdown chunks via an OpenAI-compatible endpoint, and store/inspect current chunk documents and vectors in OpenSearch with SQLite metadata lineage.

### Modified Capabilities

None. No published specs exist in `openspec/specs/` yet; `local-markdown-chunking` remains unarchived.

## Impact

- New infrastructure files: `docker-compose.yml` and `.env.example` (real `.env` remains local and git-ignored).
- New runtime dependencies in `pyproject.toml`: `opensearch-py`, `httpx`, and `python-dotenv`.
- SQLite schema version advances from `1` to `2` (drops `chunks`, adds `current_embedding_model` on `documents`, and resets active revision pointers on upgrade from v1 so documents are re-indexed into OpenSearch on the next run).
- Unit tests use in-memory/mocked OpenSearch and embedder doubles; Docker OpenSearch integration tests run against the local Docker container when enabled.

## Approval and assumptions

- **Approved by the user on 2026-11-14 (chat):**
  - Use Option A: official `opensearchproject/opensearch` Docker image (single-node) with `faiss` HNSW for 2560-dim embeddings.
  - Enable HTTPS and password authentication on OpenSearch using `.env` (never committed to git).
  - Keep SQLite for non-chunk metadata/run tracking (`corpora`, `documents`, `revisions`, `chunk_configs`, `runs`, `run_files`) and move chunks and embeddings to OpenSearch.
  - Wire the OpenAI-compatible embedding client via `.env` so the operator can plug in the Kaggle/ngrok endpoint for live testing later.
- **Assumption:** Input corpora remain synthetic or operator-owned fixtures during development. Storing chunk text in the local Docker OpenSearch volume (`opensearch-data`) and sending chunk text to the operator-managed Kaggle embedding endpoint is authorized within that scope.
- **Implementation approval:** Granted by the user on 2026-11-14 ("apply các change").
