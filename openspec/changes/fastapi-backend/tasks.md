# Tasks

Implement against [backend-api spec](specs/backend-api/spec.md) and [design](design.md). Pause and return to the user if implementation requires changing SQLite schema version or adding authentication/RBAC.

## 1. Dependencies, server config & storage helpers

- [x] 1.1 Add `fastapi>=0.115,<1`, `uvicorn[standard]>=0.32,<1`, and `python-multipart>=0.0.12,<1` to `pyproject.toml`, install into `.venv`, add `ServerConfig` (`RAG_API_HOST`, `RAG_API_PORT`, `RAG_CORS_ORIGINS`, `RAG_UPLOAD_DIR`) to `src/rag/config.py`, and document variables in `.env.example`. Verify with unit tests in `tests/test_config.py`.
- [x] 1.2 Add `list_corpora`, `list_documents` (with `corpus_id`, pagination `limit`/`offset`, and `total` count), and `resolve_corpus_by_id` helpers in `src/rag/storage.py`. Verify with unit tests in `tests/test_storage.py`.

## 2. FastAPI app: health, corpora, documents & ingestion endpoints

- [x] 2.1 Implement FastAPI app factory (`create_app`) with CORS middleware, exception mapping (`400`/`404`/`503`), `GET /api/v1/health`, `GET /api/v1/corpora`, `GET /api/v1/documents`, `GET /api/v1/documents/{doc_id}/chunks`, and `DELETE /api/v1/documents/{doc_id}` in `src/rag/api.py`. Verify with FastAPI `TestClient` tests in `tests/test_api.py`.
- [x] 2.2 Implement `POST /api/v1/ingest/directory` and `POST /api/v1/ingest/upload` (filename sanitization, `max_bytes` streaming enforcement, managed upload directory, clean disk removal on delete of managed uploads) in `src/rag/api.py`. Verify with `TestClient` tests in `tests/test_api.py` covering valid upload, path-traversal filename sanitization, oversized rejection, and unsupported extension handling.

## 3. Search, Q&A, evaluation endpoints & `rag serve` CLI

- [x] 3.1 Implement `POST /api/v1/search`, `POST /api/v1/ask`, and `POST /api/v1/eval` in `src/rag/api.py` returning typed Pydantic schemas and distinguishing `no_answer` (`200`) from validation (`400`) and dependency failures (`503`). Verify with `TestClient` tests in `tests/test_api.py`.
- [x] 3.2 Wire `rag serve` (`--host`, `--port`, `--db`, `--cors-origins`, `--upload-dir`) in `src/rag/cli.py`, update `README.md`, and run `.venv/bin/pytest -v`, `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`, and `openspec validate fastapi-backend --strict`.

### Verification results (2026-11-18)

- `.venv/bin/pytest -v`: `96 passed, 1 skipped in 1.28s` (`PASS`).
- `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`: `97 passed in 5.75s` (`PASS`, including live Docker OpenSearch `3.8.0` integration test).
- `.venv/bin/rag --help`: prints `{ingest,show,search,ask,chat,eval,serve}` (`PASS`).
- `openspec validate fastapi-backend --strict`: `Change 'fastapi-backend' is valid` (`PASS`).

## Workflow follow-up

- Proceed to OpenSpec Change 2 (`nextjs-web-ui`) to build the official Next.js + React + TypeScript + Tailwind + shadcn/ui frontend against this `/api/v1` contract.
