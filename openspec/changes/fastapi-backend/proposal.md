# Proposal

## Why

The RAG system currently exposes ingestion, inspection, search, grounded Q&A, and evaluation only through the CLI (`src/rag/cli.py`). To power a proper Next.js/React web UI (and future external integrations) without duplicating retrieval, citation verification, or ingestion logic, the core pipeline needs a typed HTTP REST API layer.

## What Changes

- Add `fastapi`, `uvicorn[standard]`, and `python-multipart` runtime dependencies to `pyproject.toml`.
- Add a FastAPI application factory and REST API (`src/rag/api.py`) under `/api/v1` exposing:
  - Health & readiness status (`GET /api/v1/health`) reporting OpenSearch, Docling Serve, SQLite, and redacted configuration state.
  - Corpus and document management (`GET /api/v1/corpora`, `GET /api/v1/documents`, `GET /api/v1/documents/{doc_id}/chunks`, `DELETE /api/v1/documents/{doc_id}`).
  - Local directory ingestion (`POST /api/v1/ingest/directory`) and browser multipart upload ingestion (`POST /api/v1/ingest/upload`) with filename sanitization and `max_bytes` enforcement.
  - Scoped kNN retrieval (`POST /api/v1/search`), grounded Q&A (`POST /api/v1/ask`), and benchmark evaluation (`POST /api/v1/eval`).
- Add helper functions in `src/rag/storage.py` and `src/rag/ingest.py` to list corpora/documents, delete a single document cleanly across OpenSearch + SQLite, and ingest uploaded files into a managed corpus folder.
- Add `ServerConfig` (`RAG_API_HOST`, `RAG_API_PORT`, `RAG_CORS_ORIGINS`, `RAG_UPLOAD_DIR`) in `src/rag/config.py`, document variables in `.env.example`, and add `rag serve` in `src/rag/cli.py`.
- **Out of scope:** Authentication/RBAC, multi-user tenancy, SSE token streaming, and the Next.js frontend app itself (covered in the subsequent `nextjs-web-ui` change).

## Capabilities

### New Capabilities

- `backend-api`: Expose typed HTTP endpoints for corpus/document management, file upload and directory ingestion, scoped vector search, grounded Q&A with verified citations, and benchmark evaluation, with strict error mapping and secret redaction.

### Modified Capabilities

None. No published specs exist under `openspec/specs/` yet.

## Impact

- **Dependencies (`pyproject.toml`):** Adds `fastapi>=0.115,<1`, `uvicorn[standard]>=0.32,<1`, `python-multipart>=0.0.12,<1`.
- **Code modules (`src/rag/`):** Adds `src/rag/api.py`, updates `config.py`, `storage.py`, `ingest.py`, and `cli.py` (`rag serve`).
- **Configuration & docs:** Updates `.env.example` and `README.md`.
- **Tests (`tests/`):** Adds `tests/test_api.py` covering every endpoint, upload size/filename validation, single-document deletion, CORS headers, and error/dependency status codes using FastAPI `TestClient` and existing fake store/embedder/LLM/Docling doubles.

## Approval and assumptions

- **Approved direction by the user on 2026-11-18 (chat):** Build a dedicated FastAPI backend (`fastapi-backend`) first, followed by a Next.js + React + TypeScript + Tailwind + shadcn/ui frontend (`nextjs-web-ui`), matching OpenRAG's architecture.
- **Assumptions:**
  - Single-operator local/trusted-network deployment for now (`127.0.0.1:8000` with CORS allowed for `http://localhost:3000` / `http://127.0.0.1:3000`); user authentication and ACLs remain out of scope until a dedicated auth change.
  - Implementation approval pending user review of this OpenSpec change before running `openspec-apply-change`.
