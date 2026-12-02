# opensearch-chunk-embedding Specification

## Purpose
Store normalized Markdown chunks and their dense vector embeddings in a Docker-hosted OpenSearch instance over HTTPS while preserving SQLite metadata lineage and per-file idempotency.

## Requirements

### Requirement: Docker OpenSearch hosting with HTTPS and env secrets
The repository SHALL define a single-node OpenSearch service in `docker-compose.yml` configured with HTTPS and password authentication read from `.env`, and SHALL provide `.env.example` without committing secrets.

#### Scenario: Docker Compose starts OpenSearch with env password
- **WHEN** the operator configures `.env` from `.env.example` and starts the Compose stack
- **THEN** OpenSearch listens over HTTPS on port `9200` and rejects unauthenticated requests while accepting the configured admin credentials

### Requirement: Dynamic OpenSearch chunk and vector mapping
The system SHALL ensure the target OpenSearch chunk index exists with `index.knn` enabled, structured chunk lineage fields, and a per-model `knn_vector` field (`chunk_embedding_<normalized_model>`) configured with `faiss` HNSW (`space_type: cosinesimil`) matching the embedding dimension.

#### Scenario: Index and vector field are created for a 2560-dim model
- **WHEN** chunks are indexed for model `qwen3-embedding:4b-q8_0` with 2560-dimensional vectors
- **THEN** the index mapping contains `chunk_embedding_qwen3_embedding_4b_q8_0` as a `knn_vector` of dimension `2560` using `faiss`

#### Scenario: Dimension mismatch is rejected
- **WHEN** an embedding field already exists in OpenSearch with a different vector dimension
- **THEN** indexing fails explicitly before corrupting stored passages

### Requirement: OpenAI-compatible chunk embedding
The system SHALL call an OpenAI-compatible `/v1/embeddings` endpoint in bounded batches using runtime configuration from environment variables or CLI flags, and SHALL validate returned vector counts and dimensions before writing chunks.

#### Scenario: Chunks are embedded in batches
- **WHEN** a document yields more passages than the configured batch size
- **THEN** the embedder sends consecutive batches, preserves passage order, and validates every vector dimension

#### Scenario: Missing or failing embedding endpoint fails cleanly
- **WHEN** embedding is enabled without `RAG_EMBEDDING_BASE_URL` or the remote endpoint returns an error
- **THEN** ingestion fails for the affected run or file without marking the new revision current and without leaking API credentials

### Requirement: Hybrid SQLite metadata and OpenSearch chunk lifecycle
The system SHALL store corpora, documents, revisions, chunk configurations, and run logs in SQLite (`SCHEMA_VERSION = 2`, without a `chunks` table) and store all chunk text, source locations, and embeddings in OpenSearch, keeping re-ingestion idempotent and marking replaced or removed passages non-current.

#### Scenario: Re-ingesting unchanged files skips embedding and indexing
- **WHEN** `rag ingest` runs twice with the same files, chunk config, and embedding model
- **THEN** the second run reports files as `unchanged` and makes no embedding calls or duplicate chunk writes

#### Scenario: Switching embedding model triggers re-embedding
- **WHEN** a previously ingested document is ingested again with a different embedding model (or after `--no-embed`)
- **THEN** the document is updated with embeddings from the active model and previous revisions' chunks are marked `is_current = false`

#### Scenario: Deleted source removes current chunks
- **WHEN** a previously ingested file is removed from disk and a full scan completes
- **THEN** SQLite marks the document `removed` and OpenSearch marks its chunks `is_current = false`

#### Scenario: Inspection reads current chunks from OpenSearch
- **WHEN** the operator runs `rag show <source_path>`
- **THEN** the command queries OpenSearch for current chunks of that document ordered by ordinal and prints their locations, heading paths, and text
