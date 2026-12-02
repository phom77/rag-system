# web-ui Delta Specification

## ADDED Requirements

### Requirement: Google Drive OAuth connection, folder browsing, and ingestion in Knowledge workspace
The Knowledge workspace SHALL provide a Google Drive ingestion card showing OAuth configuration/connection status, Connect/Disconnect actions, a folder ID/URL input with an interactive Drive folder browser dialog, ingestion options (`no_embed`, `docling_ocr`, `include_images`), and per-file ingestion outcome reporting.

#### Scenario: Unconfigured and disconnected states guide operator action
- **WHEN** Google OAuth is unconfigured on the backend
- **THEN** the Google Drive card displays setup instructions without enabling Connect; when configured and disconnected, activating Connect requests `/api/v1/connectors/gdrive/auth/start`

#### Scenario: Connected operator browses folders, ingests, and inspects outcomes
- **WHEN** Google Drive is connected and the operator browses folders in the modal, selects a folder, and submits ingestion
- **THEN** the workspace calls `POST /api/v1/ingest/gdrive`, renders the returned `IngestOutcomeSummary`, refreshes corpora and document inventory, and preserves form input if `401`/`503` errors occur
