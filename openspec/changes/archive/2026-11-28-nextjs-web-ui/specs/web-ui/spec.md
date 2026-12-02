# Spec Delta: `web-ui`

## Purpose

Provides an official browser workspace over the RAG FastAPI service so operators can manage corpora and ingested documents, ask grounded questions with verifiable source citations, inspect semantic search results, and run benchmark evaluations.

## ADDED Requirements

### Requirement: Dependency health visibility in application shell
The web application SHALL query backend health on initial load and display the operational status of SQLite, OpenSearch, Docling, embedding configuration, and LLM configuration in a persistent header indicator.

#### Scenario: All dependencies are ready
- **WHEN** the backend health endpoint reports `status: "ok"` with OpenSearch, embedding, and LLM configured
- **THEN** the header indicator shows a healthy ready state without blocking workspace navigation

#### Scenario: Degraded or unreachable backend dependencies
- **WHEN** the backend health endpoint reports `status: "degraded"`, reports unconfigured embedding or LLM providers, or fails to respond
- **THEN** the header indicator displays an explicit warning or error badge identifying the affected dependency

### Requirement: Active corpus selection and stale-state protection
The web application SHALL load available corpora, allow switching the active corpus scope across workspace views, and cancel or ignore out-of-order responses from a previously selected corpus.

#### Scenario: Switching the active corpus clears stale view state
- **WHEN** the user selects a different corpus while viewing documents, search hits, or Q&A results
- **THEN** the application updates the active corpus scope, resets prior corpus-specific results, and requests data only for the newly selected corpus

#### Scenario: Late response from previous corpus arrives after switch
- **WHEN** an in-flight request for corpus A resolves after the user has switched to corpus B
- **THEN** the application discards the stale corpus A response and displays only results matching corpus B

#### Scenario: No ingested corpora exist yet
- **WHEN** the backend returns an empty corpus list
- **THEN** the application renders an empty-corpus guidance banner directing the user to ingest documents in the Knowledge workspace

### Requirement: Grounded Q&A submission and distinct outcome states
The Chat workspace SHALL allow submitting natural-language questions with configurable `k` and `min_score` retrieval parameters and SHALL clearly distinguish loading, grounded answer, abstention (`no_answer`), and dependency error states.

#### Scenario: Question answered with grounded evidence
- **WHEN** the user submits a question and the backend returns `status: "answered"` with answer text and citations
- **THEN** the workspace renders the formatted answer along with clickable citation references and retrieved count metadata

#### Scenario: Insufficient evidence abstention
- **WHEN** the backend returns `status: "no_answer"` with an optional `reason`
- **THEN** the workspace renders a dedicated abstention notice distinct from technical errors and does not present fabricated answers or citations

#### Scenario: Retrieval or LLM dependency unavailable
- **WHEN** the Q&A request fails with HTTP `503` or network error
- **THEN** the workspace displays the backend error detail in an accessible error banner while preserving the user's question input for retry

### Requirement: Interactive citation verification inspector
The Chat workspace SHALL let users inspect the exact provenance and chunk excerpt for every returned citation without leaving the conversation context.

#### Scenario: Opening a citation detail panel
- **WHEN** the user activates a citation chip or citation list entry (by click or keyboard Enter/Space)
- **THEN** the citation inspector displays the source file path, citation label, similarity score, line range, page range (when present), heading path, and excerpt text

#### Scenario: Citation missing excerpt or page metadata
- **WHEN** a citation record omits optional fields such as `end_page`, `heading_path`, or `text`
- **THEN** the citation inspector omits or marks those fields cleanly without runtime errors or misleading placeholders

### Requirement: Knowledge document upload and directory ingestion
The Knowledge workspace SHALL support ingesting documents via multipart browser file upload and server-side directory path submission with configurable `no_embed` and Docling OCR options, showing clear per-file outcomes.

#### Scenario: Uploading files for ingestion
- **WHEN** the user selects or drops one or more supported files, specifies a corpus name, and starts upload
- **THEN** the workspace submits a `multipart/form-data` request, shows a non-blocking pending state, displays returned run counts (`ingested`, `unchanged`, `skipped`, `failed`), and refreshes the corpus and document lists

#### Scenario: Ingesting a local directory path
- **WHEN** the user enters a directory path and submits directory ingestion
- **THEN** the workspace submits the directory ingest request and presents per-file status and skip/failure messages returned by the backend

#### Scenario: Invalid ingestion configuration or empty file selection
- **WHEN** the user attempts upload without files or submits invalid directory/parameter input that returns HTTP `400`
- **THEN** the workspace displays the validation error clearly and does not clear form inputs

### Requirement: Dedicated chunks explorer and document chunk inspection
The web application SHALL provide both a dedicated Chunks screen and direct document inspection links so users can browse any document's stored chunks in order, filter visible chunks locally, and inspect spans and metadata.

#### Scenario: Viewing chunks from the dedicated Chunks screen
- **WHEN** the user navigates to the Chunks screen and selects a document from the active corpus (or opens it via `doc_id` query parameter)
- **THEN** the screen retrieves and renders ordered chunks showing ordinal index, character/line/page spans, parser name, heading path, embedding dimensions, and chunk text

#### Scenario: Filtering chunks and jumping from Knowledge inventory
- **WHEN** the user activates Inspect Chunks on a document row in Knowledge or types a keyword filter on the Chunks screen
- **THEN** the application opens the document's chunks without leaving broken links and filters rendered chunks client-side by matching text, heading path, or page number

### Requirement: Paginated document inventory and deletion
The Knowledge workspace SHALL display paginated documents for the active corpus and remove documents after explicit user confirmation.

#### Scenario: Browsing paginated documents
- **WHEN** the active corpus contains more documents than the current page limit
- **THEN** the document inventory renders current page bounds (`offset`, `limit`, `total`) and allows keyboard-accessible next/previous page navigation

#### Scenario: Confirming document deletion
- **WHEN** the user triggers Delete on a document row and confirms the confirmation prompt
- **THEN** the application calls the delete endpoint, notifies the user of removal, and refreshes the document list and corpus metrics

### Requirement: Direct semantic search workbench
The Search workspace SHALL allow querying ranked vector/keyword retrieval results independently of LLM answer generation and inspecting full hit metadata.

#### Scenario: Executing a semantic search query
- **WHEN** the user submits a non-empty search query with optional `k` and `min_score` filters
- **THEN** the workspace displays ranked chunk hits ordered as returned by the backend with score, source path, line/page range, heading path, and expandable chunk text

#### Scenario: Search returns zero hits or dependency error
- **WHEN** the search request succeeds with zero hits or fails with HTTP `400` / `503`
- **THEN** the workspace renders an explicit empty-hits state or error alert distinguishing "no matching chunks" from backend failure

### Requirement: Benchmark evaluation runner and metric transparency
The Evaluation workspace SHALL execute benchmark evaluation runs against a selected dataset and corpus, displaying aggregate and per-slice metrics alongside explicit unmeasured indicators.

#### Scenario: Running retrieval-only evaluation
- **WHEN** the user submits an evaluation run with `retrieval_only: true`
- **THEN** the workspace displays aggregate and slice metrics (`Recall@k`, `nDCG@k`, and dataset query counts) and explicitly marks generation and judge metrics listed in `unmeasured_metrics` as `NOT MEASURED`

#### Scenario: Inspecting per-query evaluation diagnostics
- **WHEN** an evaluation report completes
- **THEN** the workspace allows expanding individual query rows to inspect retrieval scores, retrieved source provenance, citation verification status, and abstention or error outcomes

### Requirement: Safe untrusted content rendering and accessible feedback
The web application SHALL treat all document text, chunk excerpts, filenames, and LLM outputs as untrusted data without raw HTML execution and SHALL expose keyboard-operable controls and accessible status updates.

#### Scenario: Untrusted HTML or script tags inside retrieved chunks or answers
- **WHEN** a retrieved chunk excerpt, source filename, or generated answer contains HTML `<script>` tags or raw markup
- **THEN** the web application renders the text safely escaped without executing embedded HTML or scripts

#### Scenario: Keyboard navigation and async status announcement
- **WHEN** a user navigates workspace tabs, forms, citation chips, and dialogs using only the keyboard during async loading or error states
- **THEN** interactive controls receive visible focus in logical order, buttons announce busy/disabled states appropriately, and alerts/notifications use accessible status roles
