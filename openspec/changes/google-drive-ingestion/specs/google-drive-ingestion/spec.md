# google-drive-ingestion Specification

## Purpose
Authenticate a single operator with Google Drive via OAuth 2.0 (PKCE), traverse a target Drive folder and its subfolders recursively, export Google Workspace native files, and ingest documents into OpenSearch and SQLite keyed stably by Drive file ID.

## ADDED Requirements

### Requirement: Google OAuth 2.0 PKCE authentication and secure local token persistence
The system SHALL authenticate Google Drive access using OAuth 2.0 Authorization Code flow with PKCE (`S256`), single-use TTL `state` verification, and least-privilege `drive.readonly` scope, persisting tokens locally with restrictive permissions (`0600`) and supporting automatic refresh and revocation.

#### Scenario: Generating an OAuth authorization URL requires configured credentials
- **WHEN** the operator initiates Google Drive authentication without `GOOGLE_OAUTH_CLIENT_ID` or `GOOGLE_OAUTH_CLIENT_SECRET` configured
- **THEN** the system rejects the request with a configuration error without fabricating tokens or exposing secrets

#### Scenario: OAuth callback exchanges code, validates state, and persists token securely
- **WHEN** Google redirects back with a valid `code` and matching unexpired `state`
- **THEN** the system exchanges the authorization code with the PKCE `code_verifier`, preserves any prior `refresh_token` if omitted, stores the token JSON atomically with `0600` permissions, and records account email metadata

#### Scenario: Expired access token refreshes automatically and invalid grant clears access
- **WHEN** a Drive request executes with an expired access token and valid refresh token
- **THEN** the system refreshes the access token transparently and retries once; if Google returns `invalid_grant`, it raises an authentication-required error

#### Scenario: Disconnecting revokes and deletes the local token
- **WHEN** the operator disconnects Google Drive
- **THEN** the system attempts token revocation and removes the local OAuth token file

### Requirement: Recursive Drive folder traversal with pagination and safety guards
The system SHALL accept a Google Drive folder ID or Drive folder URL, validate that the target is an active folder, recursively traverse nested subfolders with pagination (`nextPageToken`) and cycle protection, skip shortcuts, and sanitize relative display paths.

#### Scenario: Nested subfolders and multi-page listings are discovered recursively
- **WHEN** a root Drive folder spans multiple API pages and contains nested subfolders with supported files and shortcuts
- **THEN** discovery traverses all reachable subfolders exactly once, collects supported files with sanitized relative paths, skips shortcuts, and marks `complete = True`

#### Scenario: Partial folder listing failure prevents destructive removal
- **WHEN** listing one subfolder fails due to a transient or permission error while other folders succeed
- **THEN** the failure is recorded in discovery errors (`complete = False`) and existing active documents in the corpus are not marked removed

### Requirement: Google Workspace native export and streaming size enforcement
The system SHALL export supported Google Workspace native files (`Docs -> .docx`, `Sheets -> .xlsx`, `Slides -> .pptx`, and `Drawings -> .png` when `include_images` is enabled) and enforce `max_bytes` both before download (when size is known) and during response streaming.

#### Scenario: Google Docs, Sheets, and Slides export to Docling-compatible formats
- **WHEN** a Drive folder contains a Google Doc, Google Sheet, and Google Slide
- **THEN** the client exports each via Drive export API to `.docx`, `.xlsx`, and `.pptx` respectively and passes those bytes to extraction

#### Scenario: Oversized Drive files are rejected without buffering unbounded bytes
- **WHEN** a Drive file's declared size or streamed export payload exceeds `max_bytes`
- **THEN** the file is rejected with a size-limit reason while valid files in the same folder continue ingesting

### Requirement: Stable Drive file ID identity and corpus lifecycle sync
The system SHALL identify each Drive document by `(corpus_id, file_id)` (`external_id` in SQLite schema `v4` and `doc_id = ids.doc_id(corpus, f"gdrive:{file_id}")`) under corpus root `gdrive://<folder_id>`, handling renames, edits, idempotent re-syncs, and removals cleanly.

#### Scenario: Renaming or moving a Drive file updates metadata without duplication
- **WHEN** an already-ingested Drive file keeps the same `file_id` but is renamed or moved to another subfolder and re-ingested
- **THEN** the system preserves the existing `doc_id`, updates `source_path` in SQLite and OpenSearch without leaving duplicate active documents

#### Scenario: Deleting a file from Drive retires its chunks on next complete sync
- **WHEN** a previously ingested file is removed or trashed in Drive and a complete folder sync runs
- **THEN** OpenSearch marks its chunks `is_current = false` and SQLite marks the document `removed`
