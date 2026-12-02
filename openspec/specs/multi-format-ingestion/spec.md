# multi-format-ingestion Specification

## Purpose
Discover and ingest plain-text and rich document formats using a local fast-path for Markdown and plain text and an HTTP Docling Serve pipeline for PDF, Office, and HTML documents while preserving page and source lineage.

## Requirements

### Requirement: Multi-format file discovery and opt-in image handling
The system SHALL recursively discover supported plain-text (`.md`, `.markdown`, `.txt`) and Docling document formats (`.pdf`, `.docx`, `.docm`, `.dotx`, `.dotm`, `.pptx`, `.pptm`, `.potx`, `.potm`, `.ppsx`, `.ppsm`, `.xlsx`, `.xls`, `.csv`, `.html`, `.htm`, `.xhtml`, `.adoc`, `.asciidoc`, `.asc`), and SHALL include image extensions (`.png`, `.jpg`, `.jpeg`, `.tiff`, `.bmp`, `.webp`) only when image ingestion is enabled.

#### Scenario: Mixed directory selects supported documents and skips images by default
- **WHEN** the operator runs `rag ingest` on a folder containing `.md`, `.txt`, `.pdf`, `.docx`, `.png`, and `.exe` files without `--include-images`
- **THEN** the discovery step selects `.md`, `.txt`, `.pdf`, and `.docx` in sorted order and ignores `.png` and `.exe`

#### Scenario: Image ingestion flag includes supported image formats
- **WHEN** the operator runs `rag ingest` with `--include-images` on a folder containing `.png` and `.jpg` files
- **THEN** discovery includes those image files for Docling processing

### Requirement: Two-path extraction routing
The system SHALL parse `.md`, `.markdown`, and `.txt` files directly in Python without contacting `docling-serve`, and SHALL invoke `docling-serve` only when encountering non-plain-text supported files that need conversion.

#### Scenario: Plain-text and Markdown corpus succeeds without Docling Serve running
- **WHEN** `rag ingest` runs on a directory containing only `.md`, `.markdown`, and `.txt` files while `docling-serve` is unreachable
- **THEN** all valid files are ingested and indexed without calling `docling-serve`

#### Scenario: Rich document formats are converted through Docling Serve
- **WHEN** `rag ingest` encounters a `.pdf`, `.docx`, or `.html` file
- **THEN** the system sends its bytes to `docling-serve`, extracts structured blocks into normalized Markdown, and chunks the resulting passages

### Requirement: Page and parser lineage preservation
The system SHALL record the parser identifier and page range (`start_page`, `end_page`) on passages produced from paged Docling output, and SHALL display page metadata in inspection, search, and grounded Q&A citations when present.

#### Scenario: Multi-page PDF preserves page numbers across retrieval and citations
- **WHEN** a multi-page `.pdf` is ingested from Docling output containing fragments on pages 1 and 2 and later queried with `rag search` or `rag ask`
- **THEN** the stored chunks and displayed search/citation output include the resolved `start_page` and `end_page` alongside `source_path` and `revision_id`

### Requirement: Hash-based idempotency for binary and Docling files
The system SHALL store the raw source SHA-256 and parser configuration in SQLite (`SCHEMA_VERSION = 3`) so unchanged binary or rich files skip redundant `docling-serve` conversion and embedding calls on repeated ingestion runs.

#### Scenario: Re-ingesting an unchanged PDF skips Docling and embedding calls
- **WHEN** `rag ingest` runs twice on the same directory containing an unmodified `.pdf` with identical chunking, Docling, and embedding settings
- **THEN** the second run reports the `.pdf` as `unchanged` without calling `docling-serve` or the embedding endpoint

#### Scenario: Modifying a PDF or changing OCR settings triggers re-extraction
- **WHEN** the `.pdf` bytes change or the operator toggles `--docling-ocr`
- **THEN** the system re-extracts the document through `docling-serve`, retires prior chunks (`is_current = false`), and indexes the new revision

### Requirement: Per-file extraction error isolation
The system SHALL reject oversized or textless files and report password-protected PDFs, Docling conversion errors, or unreachable `docling-serve` instances per file without aborting valid files in the same run.

#### Scenario: Password-protected PDF or unreachable Docling fails only that file
- **WHEN** a directory contains a valid `.md` file and an encrypted `.pdf` (or `docling-serve` is down when ingesting `.pdf`)
- **THEN** the `.md` file is ingested cleanly, the `.pdf` is reported as `rejected` or `failed` with a diagnostic reason, and `rag ingest` exits with status `1`
