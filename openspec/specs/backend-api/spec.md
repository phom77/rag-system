# backend-api Specification

## Purpose
Expose a typed FastAPI REST API (`rag serve`) for corpus and document management, file upload and directory ingestion, scoped kNN retrieval, grounded question answering, and benchmark evaluation.

## Requirements

### Requirement: Service health and configuration visibility
The system SHALL expose `GET /api/v1/health` reporting SQLite, OpenSearch, and Docling Serve reachability alongside configured embedding/LLM model availability without exposing credentials or passwords.

#### Scenario: Health check reports dependency states without leaking secrets
- **WHEN** a client requests `GET /api/v1/health` while OpenSearch is reachable and Docling Serve is down
- **THEN** the endpoint returns HTTP `200` with `opensearch: "ok"`, `docling: "unreachable"`, and no API keys or passwords in the payload

### Requirement: Corpus listing, paginated document listing, chunk inspection, and deletion
The system SHALL expose endpoints to list corpora (`GET /api/v1/corpora`), paginate active documents (`GET /api/v1/documents`), inspect current chunks (`GET /api/v1/documents/{doc_id}/chunks`), and delete an active document (`DELETE /api/v1/documents/{doc_id}`).

#### Scenario: Paginated documents and chunk inspection preserve ordering and lineage
- **WHEN** a client queries `GET /api/v1/documents?corpus_id=<id>&limit=10&offset=0` and then `GET /api/v1/documents/{doc_id}/chunks`
- **THEN** the response returns active documents sorted by `source_path` with `total` count, and ordered chunks preserving `start_page`, `end_page`, `start_line`, `end_line`, and `heading_path`

#### Scenario: Deleting a document removes its current chunks from OpenSearch and SQLite
- **WHEN** a client sends `DELETE /api/v1/documents/{doc_id}` for an active document
- **THEN** OpenSearch marks its chunks `is_current = false`, SQLite marks it `removed`, and subsequent `GET /api/v1/documents/{doc_id}/chunks` returns HTTP `404`

### Requirement: Directory and multipart upload ingestion
The system SHALL support both local directory ingestion (`POST /api/v1/ingest/directory`) and multipart browser file uploads (`POST /api/v1/ingest/upload`) with path-traversal sanitization and byte-size enforcement.

#### Scenario: Uploaded supported files are sanitized, ingested, and reported per file
- **WHEN** a client posts valid files (e.g. `../evil/note.md` or `paper.pdf`) to `POST /api/v1/ingest/upload`
- **THEN** filenames are sanitized to safe basenames inside the managed upload corpus, oversized or unsupported files are rejected per file, and valid files are indexed and returned in the run report

#### Scenario: Missing directory fails validation with HTTP 400
- **WHEN** a client posts a non-existent directory path to `POST /api/v1/ingest/directory`
- **THEN** the endpoint returns HTTP `400` without creating empty corpus rows

### Requirement: Scoped search, grounded Q&A, and evaluation HTTP endpoints
The system SHALL expose `POST /api/v1/search`, `POST /api/v1/ask`, and `POST /api/v1/eval` reusing the repository's retrieval, citation verification, and benchmark evaluation contracts and separating validation errors from dependency failures.

#### Scenario: Grounded Q&A endpoint distinguishes answered, no_answer, and dependency errors
- **WHEN** a client posts a question to `POST /api/v1/ask`
- **THEN** supported and insufficient-evidence outcomes return HTTP `200` with `status: "answered"` (and verified citations) or `status: "no_answer"`, whereas OpenSearch/Embedding/LLM failures return HTTP `503` without leaking credentials

#### Scenario: Evaluation endpoint runs retrieval-only or full benchmark and returns JSON metrics
- **WHEN** a client posts `{dataset_path, retrieval_only: true}` to `POST /api/v1/eval`
- **THEN** the endpoint returns HTTP `200` with overall/per-slice `Recall@k`, `nDCG@k`, denominators, and `unmeasured_metrics`
