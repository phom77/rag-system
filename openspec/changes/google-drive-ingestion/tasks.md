# Tasks: Google Drive Folder Ingestion (`google-drive-ingestion`)

## 1. Configuration, SQLite Schema v4 & URI Support (Checkpoint 2)

- [ ] 1.1 Add `GoogleDriveConfig` in `src/rag/config.py`, add `GOOGLE_OAUTH_*` / `GOOGLE_DRIVE_TIMEOUT` variables to `.env.example`, and wire `GOOGLE_OAUTH_TOKEN_PATH` in `docker-compose.yml`.
- [ ] 1.2 Upgrade `src/rag/storage.py` to `SCHEMA_VERSION = 4` (`external_id`, index-backed `source_path`, unique `(corpus_id, external_id)`), implement `_migrate_v3_to_v4`, add `normalize_root_key`, and update `store_revision` / `DocumentState` / `DocumentRecord`.
- [ ] 1.3 Widen `root_path: Path | str | None` across `retrieval.py`, `qa.py`, `evaluation.py`, `api.py`, and `cli.py` so `gdrive://<folder_id>` corpora resolve cleanly across search, Q&A, show, delete, and eval; verify with `tests/test_storage.py`.

## 2. Google OAuth 2.0 PKCE & Drive v3 Client (Checkpoint 3)

- [ ] 2.1 Implement `src/rag/gdrive.py` (`parse_folder_id`, `OAuthTokenStore` with `0o600` atomic write, `OAuthStateStore` with S256 PKCE + TTL, `GoogleOAuthClient`, `GoogleDriveClient` with BFS recursive subfolder traversal, cycle/shortcut handling, native Workspace export, streaming `max_bytes`, and bounded retries).
- [ ] 2.2 Add unit tests in `tests/test_gdrive.py` using `httpx.MockTransport` covering OAuth flow, token refresh/disconnect, recursive traversal, pagination, native export, duplicate names, and size/error handling.

## 3. Shared Ingest Core & CLI Commands (Checkpoint 4)

- [ ] 3.1 Refactor `src/rag/ingest.py` to extract `_ingest_document_bytes` and add `ingest_gdrive_folder` keyed by `gdrive:<file_id>` with rename updates, idempotent re-sync, and complete-only deletion.
- [ ] 3.2 Add `rag gdrive auth`, `rag gdrive status`, `rag gdrive disconnect`, and `rag gdrive ingest` subcommands in `src/rag/cli.py`.
- [ ] 3.3 Add `tests/test_gdrive_ingest.py` and CLI tests in `tests/test_cli.py`, and verify `ruff` and `pytest`.

## 4. FastAPI Backend Endpoints (Checkpoint 5)

- [ ] 4.1 Add Pydantic models, error handlers (`401`/`503`), and the 6 Google Drive endpoints (`/api/v1/connectors/gdrive/auth/{status,start,callback,disconnect}`, `/api/v1/connectors/gdrive/folders`, `/api/v1/ingest/gdrive`) plus `external_id` on `DocumentItem` in `src/rag/api.py`.
- [ ] 4.2 Add endpoint integration tests in `tests/test_api.py` and verify `ruff` and `pytest`.

## 5. Next.js Web UI, Docs & Final Verification (Checkpoint 6)

- [ ] 5.1 Add Google Drive types, API client functions, TanStack Query hooks/mutations, `GoogleDriveIngestCard` (OAuth connect/disconnect, folder browser modal, ingest options & outcome summary), and wire into `frontend/app/knowledge/page.tsx`.
- [ ] 5.2 Add MSW fixtures/handlers and Vitest component tests in `frontend/components/knowledge/knowledge.test.tsx`; verify `npm run lint`, `npm run typecheck`, and `npm test`.
- [ ] 5.3 Update `README.md`, `AGENTS.md`, `docs/rag/corpus-ingestion.md`, and `docs/security/threat-model.md`, mark tasks complete, run all verification gates, push branches, and open Pull Request.
