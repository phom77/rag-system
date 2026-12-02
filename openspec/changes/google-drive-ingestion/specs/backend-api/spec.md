# backend-api Delta Specification

## ADDED Requirements

### Requirement: Google Drive OAuth lifecycle and folder browsing endpoints
The system SHALL expose endpoints under `/api/v1/connectors/gdrive` to inspect OAuth connection status without leaking secrets (`GET /api/v1/connectors/gdrive/auth/status`), start OAuth authorization (`POST /api/v1/connectors/gdrive/auth/start`), handle the OAuth callback redirect (`GET /api/v1/connectors/gdrive/auth/callback`), disconnect (`POST /api/v1/connectors/gdrive/auth/disconnect`), and list accessible Drive folders (`GET /api/v1/connectors/gdrive/folders`).

#### Scenario: Auth status omits secrets and reflects connection state
- **WHEN** a client requests `GET /api/v1/connectors/gdrive/auth/status`
- **THEN** the response returns HTTP `200` with `configured`, `connected`, `account_email`, `account_name`, `redirect_uri`, and `scopes`, containing no tokens or client secrets

#### Scenario: OAuth callback rejects invalid state and redirects on valid code
- **WHEN** a client requests `GET /api/v1/connectors/gdrive/auth/callback` with an invalid or expired `state`
- **THEN** the endpoint returns HTTP `400`; when valid `code` and `state` are supplied, it exchanges the code, persists the token, and redirects (`302`) to the configured frontend URL with `gdrive_auth=connected`

#### Scenario: Listing Drive folders requires an active OAuth session
- **WHEN** a client requests `GET /api/v1/connectors/gdrive/folders` while disconnected or with an invalid grant
- **THEN** the endpoint returns HTTP `401`; when connected, it returns HTTP `200` with folder items and optional `next_page_token`

### Requirement: Google Drive folder ingestion HTTP endpoint
The system SHALL expose `POST /api/v1/ingest/gdrive` accepting a Drive `folder_id` (raw ID or Drive URL) and ingestion options (`chunk_size`, `chunk_overlap`, `max_bytes`, `no_embed`, `embedding_model`, `docling_ocr`, `docling_ocr_lang`, `include_images`) and returning a standard `IngestResponse` under corpus root `gdrive://<folder_id>`.

#### Scenario: Valid Drive folder ingest indexes documents and populates corpora
- **WHEN** an authenticated client posts a valid `folder_id` to `POST /api/v1/ingest/gdrive`
- **THEN** the endpoint returns HTTP `200` with `root: "gdrive://<folder_id>"`, per-file outcomes, and `total_passages`, and the resulting corpus is queryable via `/api/v1/corpora`, `/api/v1/search`, and `/api/v1/ask`

#### Scenario: Invalid folder identifier or upstream Drive failure maps to explicit status codes
- **WHEN** `folder_id` cannot be parsed or Drive authentication is missing or Drive API fails
- **THEN** the endpoint returns HTTP `400` for invalid folder input, HTTP `401` for missing/expired auth, and HTTP `503` for Drive API availability errors
