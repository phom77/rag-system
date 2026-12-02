# Design: Google Drive Folder Ingestion (`google-drive-ingestion`)

## Context

- See [proposal.md](file:///home/dkhanh/Data/Projects/RAG/openspec/changes/google-drive-ingestion/proposal.md) for approved scope and exclusions.
- Existing ingestion ([src/rag/ingest.py](file:///home/dkhanh/Data/Projects/RAG/src/rag/ingest.py)) already processes raw `bytes` via `normalize_bytes` (for `.md`/`.txt`) and `DoclingServeClient.convert_bytes` (for `.pdf`, `.docx`, `.xlsx`, `.pptx`, HTML, and optional images), computing `source_sha256`, `revision_id`, chunks, and OpenSearch vectors.
- Existing repository constraints ([AGENTS.md](file:///home/dkhanh/Data/Projects/RAG/AGENTS.md), [rules/dependencies-skills.md](file:///home/dkhanh/Data/Projects/RAG/rules/dependencies-skills.md), [rules/security-privacy.md](file:///home/dkhanh/Data/Projects/RAG/rules/security-privacy.md)) govern single-operator scope, secret handling, untrusted corpus inputs, and dependency minimalism.

## Architecture Overview

```
Browser (/knowledge) / CLI (rag gdrive)
  │
  ├── OAuth PKCE (S256 + TTL state) ──► accounts.google.com / oauth2.googleapis.com
  │                                           │
  │                                           ▼
  │                                 data/gdrive_oauth_token.json (0o600)
  │
  └── Ingest folder_id_or_url ──► GoogleDriveClient (httpx -> drive/v3)
                                      │  1. Validate root folder metadata
                                      │  2. BFS subfolders + nextPageToken
                                      │  3. Stream download / native export (<= max_bytes)
                                      ▼
                                  _ingest_document_bytes (shared core)
                                      │  doc_id = hash("doc", corpus_id, "gdrive:" + file_id)
                                      │  plain-text fast path OR DoclingServeClient
                                      ▼
                                  SQLite (v4: external_id) + OpenSearch (is_current)
```

## Decisions

### 1. Direct `httpx` REST Integration vs. `google-api-python-client`
- **Decision**: Implement Google OAuth 2.0 and Google Drive API v3 calls directly with `httpx` (already a core dependency) in a dedicated `src/rag/gdrive.py` module.
- **Rationale**: Adds zero runtime packages, keeps timeouts/streaming/retry bounds explicit, avoids heavyweight discovery-doc dependencies, and enables fast deterministic unit tests with `httpx.MockTransport`.
- **Reversibility**: Encapsulated behind `GoogleOAuthClient` and `GoogleDriveClient` interfaces; swapping transport implementations later does not affect `ingest.py`, `api.py`, `cli.py`, or `frontend/`.

### 2. Google OAuth Flow, PKCE, and Token Persistence
- **Decision**: Use OAuth 2.0 Authorization Code flow with PKCE (`S256`), `access_type=offline`, `prompt=consent`, single scope `https://www.googleapis.com/auth/drive.readonly`, and an in-memory `OAuthStateStore` with 10-minute TTL and single-use consumption.
- **Token Boundary**: Store tokens in a standalone JSON file (`GOOGLE_OAUTH_TOKEN_PATH`, default `data/gdrive_oauth_token.json`) written atomically via temp file + `os.chmod(..., 0o600)` + `os.replace`, rather than inside `rag.sqlite3`.
- **Security**: `client_secret`, `access_token`, and `refresh_token` are marked `repr=False` and never returned in API payloads, logs, or error strings. When Google omits `refresh_token` during re-consent, preserve the previous non-empty `refresh_token` if present. `disconnect()` makes a best-effort call to `oauth2.googleapis.com/revoke` and removes the local token file.

### 3. Corpus & Document Identity (`gdrive://<folder_id>` and `external_id`)
- **Decision**: Represent each ingested Drive folder corpus by canonical `root_path = f"gdrive://{folder_id}"` and `corpus_id = ids.corpus_id(root_uri)`. Derive `doc_id = ids.doc_id(corpus_id, f"gdrive:{file_id}")` and persist `external_id = file_id` in SQLite schema `v4`.
- **Schema Migration (`v3 -> v4`)**:
  - Add nullable `external_id TEXT` column to `documents`.
  - Drop table-level `UNIQUE (corpus_id, source_path)` constraint because Google Drive permits two distinct files with the same name in the same folder and permits cyclic/swapped renames across sync runs.
  - Add non-unique index `idx_documents_corpus_source_path(corpus_id, source_path)` and unique index `idx_documents_corpus_external_id(corpus_id, external_id)`.
  - Migrate existing `v3` tables by setting `PRAGMA foreign_keys = OFF` outside `BEGIN IMMEDIATE`, rebuilding `documents`, renaming, recreating indexes, bumping `PRAGMA user_version = 4`, and restoring `PRAGMA foreign_keys = ON`.
- **Rollback**: Schema v4 preserves all existing `doc_id`, `revisions`, `runs`, and `run_files` rows; local corpora continue using `external_id = NULL` without behavioral changes.
- **Path Normalization**: Introduce `storage.normalize_root_key(root_path)` so `"gdrive://<id>"` (and any `Path("gdrive://<id>")` collapsed to `"gdrive:/<id>"`) normalizes cleanly without `Path.resolve()`.

### 4. Recursive Traversal, Native Export, and Collision Handling
- **Decision**: Traverse subfolders breadth-first (BFS) with a `visited_folders` set (cycle protection), `nextPageToken` pagination (`pageSize=1000`), and Shared Drive support (`supportsAllDrives=true`, `includeItemsFromAllDrives=true`).
- **Exclusions & Untrusted Inputs**:
  - Skip shortcuts (`application/vnd.google-apps.shortcut`) explicitly in `skipped`.
  - Sanitize Drive folder/file display names (replace `/` and `\`, strip control characters) so untrusted metadata cannot inject path traversal.
  - Disambiguate colliding relative `source_path` entries deterministically using ` [{file_id[:8]}]` before extension.
- **Native Export Map**:
  - `application/vnd.google-apps.document` -> `application/vnd.openxmlformats-officedocument.wordprocessingml.document` (`.docx`)
  - `application/vnd.google-apps.spreadsheet` -> `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` (`.xlsx`)
  - `application/vnd.google-apps.presentation` -> `application/vnd.openxmlformats-officedocument.presentationml.presentation` (`.pptx`)
  - `application/vnd.google-apps.drawing` -> `image/png` (`.png`, only when `include_images=True`)
- **Size Enforcement**: Check declared `size` metadata before downloading and stream chunks up to `max_bytes`; abort immediately with `RejectedInput` if exceeded.

### 5. Idempotency, Renames, Deletions, and Error Isolation
- **Decision**:
  - Shared `_ingest_document_bytes` checks `state.source_path == source_path` in addition to hash/revision/parser/config/embedding_model so a renamed or moved Drive file refreshes `source_path` in SQLite and OpenSearch chunks under the same `doc_id`.
  - Missing-file cleanup (`mark_removed` + `apply_removed`) runs only when `discovery.complete` is `True` (zero subfolder listing errors).
  - HTTP `401` triggers one automatic token refresh and retry; transient `429`/`5xx` on `GET` retries up to `max_retries` with bounded backoff; non-auth per-file failures isolate to `FileResult(..., "failed", ...)` without aborting valid files.

### 6. Web UI Integration (`/knowledge`)
- **Decision**: Add `GoogleDriveIngestCard` to `/knowledge` reading `?gdrive_auth=` query state in `useEffect` (replacing URL cleanly via `window.history.replaceState` to avoid App Router static `useSearchParams` Suspense constraints), exposing OAuth connect/disconnect, Folder ID/URL input, a breadcrumb-navigable Folder Browser modal, and ingest options matching `DirectoryIngestForm`.

## Risks & Mitigations

- **OAuth redirect mismatch in local vs containerized setup**: Make `GOOGLE_OAUTH_REDIRECT_URI` and `GOOGLE_OAUTH_FRONTEND_REDIRECT` explicit env vars with clear defaults (`http://localhost:3000/api/v1/connectors/gdrive/auth/callback` and `http://localhost:3000/knowledge`) proxied via Next.js `/api/v1/:path*` rewrites.
- **Google native export fails for very large Docs (>10MB Google export limit) or corrupt files**: Isolates to per-file `failed`/`rejected` status without failing the rest of the folder run.
- **SQLite foreign key lock/error during v3->v4 table rebuild**: Verified via dedicated v3->v4 migration tests with active documents and revisions in `tests/test_storage.py`.
