# Proposal: Google Drive Folder Ingestion (`google-drive-ingestion`)

## Why

Currently the RAG system only ingests documents from a local server filesystem path (`rag ingest`, `POST /api/v1/ingest/directory`) or browser file uploads (`POST /api/v1/ingest/upload`). Teams and single operators who organize PDFs, Markdown notes, Office files, and Google Workspace documents inside Google Drive folders must manually export and copy files locally before indexing, losing folder structure, native document updates, and rename stability.

Inspired conceptually by cloud-storage connector patterns (such as OpenRAG's OAuth + folder listing + content export + task ingestion separation, without copying OpenRAG code), adding a native Google Drive folder ingestion capability enables end-to-end indexing of an entire Drive folder hierarchy directly from CLI, FastAPI, and Web UI.

## Approved Decisions & Scope

The operator explicitly approved the following design choices for this change:

1. **Authentication via Google OAuth 2.0**: Authorize access with Google OAuth (`drive.readonly` scope) using PKCE (`S256`) and single-use `state` CSRF validation, persisting the OAuth token locally for the single-operator instance.
2. **On-Demand Full Folder Ingestion (No Webhooks / No Background Polling)**: Deliver complete, idempotent folder ingestion on demand first; webhooks and scheduled background sync remain deferred.
3. **Recursive Subfolders, Native Export, and Drive File ID Identity**:
   - Traverse nested subfolders recursively (with cycle protection and shortcut skipping).
   - Export Google Workspace native formats (`Docs -> .docx`, `Sheets -> .xlsx`, `Slides -> .pptx`, and optionally `Drawings -> .png` when `include_images` is enabled) into formats supported by the existing Docling extraction pipeline.
   - Key each document deterministically by its Google Drive `file_id` (`doc_id(corpus, f"gdrive:{file_id}")` + `external_id` in SQLite) so file renames or moves within the folder update metadata in place without creating duplicate documents.
4. **Full Stack Surface (CLI + FastAPI + Next.js Web UI)**: Expose Google Drive OAuth setup, folder browsing, and folder ingestion across `rag gdrive ...`, `/api/v1/connectors/gdrive/*` & `/api/v1/ingest/gdrive`, and the `/knowledge` Web UI workspace.

### Non-Goals / Exclusions

- Multi-user authentication, per-user OpenSearch document ACLs, or multi-tenant isolation (`UNDECIDED` in `AGENTS.md`).
- Google Drive push notifications / webhooks (`changes.watch`) or background polling daemons.
- Copying third-party connector codebases (implemented from scratch using `httpx` and existing repository abstractions).

## Capabilities

### New Capabilities

- `google-drive-ingestion`: Google OAuth 2.0 PKCE client, local `0600` token persistence with automatic refresh and disconnect/revoke, recursive Google Drive v3 folder traversal, native Workspace export, streaming `max_bytes` enforcement, and `file_id`-keyed corpus ingestion/re-sync/deletion.

### Modified Capabilities

- `backend-api`: Add Google Drive OAuth status/start/callback/disconnect, folder browsing, and Drive folder ingestion endpoints plus additive `external_id` field on document records.
- `web-ui`: Add Google Drive connector connection status, OAuth connect/disconnect controls, interactive folder browser dialog, and folder ingestion form on `/knowledge`.

## Impact

- **Dependencies**: Reuses existing `httpx` (zero new Python or npm runtime packages).
- **Storage**: Upgrades SQLite metadata schema (`v3 -> v4`) in [src/rag/storage.py](file:///home/dkhanh/Data/Projects/RAG/src/rag/storage.py) to add `external_id` and allow Drive file renames/duplicate display names; stores OAuth token JSON at `GOOGLE_OAUTH_TOKEN_PATH` (default `data/gdrive_oauth_token.json`, `0600`).
- **Core Pipeline**: Extracts shared `_ingest_document_bytes` helper in [src/rag/ingest.py](file:///home/dkhanh/Data/Projects/RAG/src/rag/ingest.py) and widens `root_path` support across retrieval/Q&A/evaluation/CLI/API for `gdrive://<folder_id>` corpus URIs.
- **Frontend**: Adds Google Drive card & folder picker modal on `/knowledge` ([frontend/app/knowledge/page.tsx](file:///home/dkhanh/Data/Projects/RAG/frontend/app/knowledge/page.tsx)) with MSW + Vitest coverage.
