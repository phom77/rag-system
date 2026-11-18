# Design

## Context

See [proposal.md](proposal.md) for motivation and scope. All core domain workflows (`ingest_directory`, `retrieve_chunks`, `answer_question`, `evaluate_benchmark`) already live in library modules under `src/rag/`, separated from `argparse` CLI I/O.

## Goals / Non-Goals

**Goals:**
- Wrap existing domain functions cleanly behind FastAPI (`/api/v1/*`) with typed Pydantic request/response schemas and automatic OpenAPI docs (`/docs`).
- Support browser file uploads (`multipart/form-data`) safely alongside local directory ingestion.
- Keep SQLite connections per-request in synchronous FastAPI endpoints (executed on AnyIO's threadpool) so connections are never shared across threads.
- Enforce clear HTTP error mapping: `400`/`422` for validation/scope/benchmark errors, `404` for unknown document/corpus IDs, `413` for oversized uploads, and `503` for unreachable/failing OpenSearch, Embedding, LLM, or Docling dependencies.

**Non-Goals:**
- Async database/OpenSearch driver rewrite (`sqlite3` and `opensearch-py` sync clients inside `def` route handlers are simple, thread-isolated, and match existing tests).
- Authentication/RBAC or multi-tenant isolation (explicitly deferred; CORS defaults to local Next.js origins `http://localhost:3000` and `http://127.0.0.1:3000`).

## Decisions

### 1. Synchronous FastAPI route handlers (`def`, not `async def`)
- **Decision:** Define route handlers in `src/rag/api.py` as standard `def` functions using per-request `sqlite3.Connection` and dependency factories (`get_db_path`, `get_chunk_store`, `get_embedder`, `get_llm`, `get_docling_client`).
- **Rationale:** FastAPI automatically dispatches `def` routes into AnyIO's worker threadpool, avoiding event-loop blocking on `sqlite3`, `opensearch-py`, and `httpx.Client` while letting unit tests override dependencies cleanly via `app.dependency_overrides`.

### 2. Safe browser upload ingestion (`POST /api/v1/ingest/upload`)
- **Decision:** Save uploaded files into `<upload_dir>/<corpus_slug>/` (default `data/uploads/default`, or `--corpus-name` / `corpus_slug`), sanitizing each filename with `Path(upload.filename).name` (rejecting empty/dot names) and checking `is_supported_filename(..., include_images=...)` and `max_bytes` while streaming chunks from `UploadFile.file` before writing to disk. Then run `ingest_directory` (or targeted single-file ingestion inside that upload directory) so uploaded files share the exact same `corpus_id`, `doc_id`, `source_sha256`, and `rag show` / `rag search` / `rag ask` behavior!
- **Rationale:** Avoids maintaining two separate storage paths for CLI-ingested vs UI-uploaded documents; every uploaded document becomes a real file in a managed corpus and supports idempotent re-uploads and deletion.
- **Alternative considered:** Ingesting uploaded bytes purely in memory without writing to disk. Rejected because `corpora.root_path`, `documents`, and `ingest_directory` deletion detection assume a directory-backed corpus.

### 3. Single-document deletion (`DELETE /api/v1/documents/{doc_id}`)
- **Decision:** Add `storage.get_document_by_id` / `storage.list_corpora` / `storage.list_documents` in `src/rag/storage.py`. On `DELETE /api/v1/documents/{doc_id}`: verify document exists and is `active` (`404` otherwise), mark chunks non-current in OpenSearch via `chunk_store.mark_removed([doc_id])`, mark `removed` in SQLite via `storage.apply_removed(conn, [doc_id])`, and return `{doc_id, source_path, status: "removed"}`. (If the file lives inside `RAG_UPLOAD_DIR`, optionally unlink the uploaded copy on disk so re-ingesting the upload dir doesn't resurrect a deleted upload!)
- **Rationale:** Prevents deleted UI uploads from reappearing on the next upload batch in the same managed folder.

### 4. Error mapping & secret redaction
- **Decision:** Register FastAPI exception handlers (or explicit helper mapping) translating:
  - `ConfigError`, `QueryValidationError`, `RetrievalError`, `BenchmarkError`, `CorpusResolutionError`, `SchemaError`, `ValueError` → `400`
  - `LookupError` / missing document or corpus → `404`
  - `OpenSearchStoreError`, `EmbeddingError`, `LLMError`, `DoclingServiceUnavailableError`, `DoclingConversionError` → `503` (redacting any secrets; never returning stack traces).

## Risks / Trade-offs

- **[Risk] Large PDF upload blocks memory or disk** → **Mitigation:** Stream `UploadFile` in 64 KiB chunks and abort immediately once `bytes_read > max_bytes` (returning `413` or per-file `rejected`), deleting partial temp data.
- **[Risk] Next.js frontend and FastAPI run on different local ports (`3000` vs `8000`)** → **Mitigation:** Configure `CORSMiddleware` with `RAG_CORS_ORIGINS` (default `http://localhost:3000,http://127.0.0.1:3000`), and in Change 2 (`nextjs-web-ui`) we can also proxy `/api/*` via Next.js rewrites/route handlers.
