# Proposal

## Why

Currently `rag ingest` only discovers `.md` and `.markdown` files. Real-world corpora commonly contain plain text, PDFs, Word documents, presentations, spreadsheets, and HTML exports, which cannot be ingested without converting them into structured, traceable passages.

## What Changes

- Follow OpenRAG's two-path ingestion architecture (Option B, approved by the user):
  - **Fast plain-text path (no Docling):** Handle `.md`, `.markdown`, and `.txt` directly in Python with zero external parser overhead.
  - **Docling Serve path (Docker HTTP service):** Add `docling-serve` (`ghcr.io/docling-project/docling-serve-cpu`) to `docker-compose.yml` (under profile `docling`, port `5001`) and an `httpx` client (`DoclingServeClient`) to convert `.pdf`, `.docx`/`.docm`/`.dotx`/`.dotm`, `.pptx`/`.pptm`/`.potx`/`.potm`/`.ppsx`/`.ppsm`, `.xlsx`/`.xls`, `.csv`, `.html`/`.htm`/`.xhtml`, and `.adoc`/`.asciidoc`/`.asc`, plus optional image extensions (`.png`, `.jpg`, `.jpeg`, `.tiff`, `.bmp`, `.webp`) when `--include-images` / `RAG_DOCLING_INCLUDE_IMAGES=true` is enabled.
- Extract structured blocks from Docling JSON output (`texts`, `tables`, `pictures` descriptions/placeholders), preserve page numbers (`start_page` / `end_page`) and `parser` metadata (`plain_text` vs `docling`) alongside `start_line` / `end_line` and `heading_path`, and normalize + split extracted Markdown through the existing chunking pipeline.
- Upgrade SQLite schema (`SCHEMA_VERSION = 3`) to store `source_sha256` and `parser` on `documents` so unchanged binary/Docling files skip redundant Docling conversion and embedding calls on re-runs, while migrating existing v2 databases cleanly without breaking active Markdown documents.
- Surface `start_page` / `end_page` (when present) and `parser` in OpenSearch chunk records, `rag show`, `rag search`, and `rag ask` / `rag chat` citations.
- Handle Docling failure modes cleanly per file: encrypted/password-protected PDF detection, oversized files (`--max-bytes`), textless documents, and unreachable `docling-serve` errors without crashing the batch or affecting valid files.
- **Out of scope:** Embedding `docling` Python/PyTorch packages inside `.venv`, multi-worker background task queues, VLM picture annotation providers, and live automated CI tests against `docling-serve` (unit/CLI tests use `httpx.MockTransport` and real synthetic binary fixtures; Docker live Docling check is optional/manual).

## Capabilities

### New Capabilities

- `multi-format-ingestion`: Discover plain-text and Docling-supported formats, route text/Markdown through the fast path and rich formats through `docling-serve`, preserve page and parser lineage, skip unchanged files via source hash + parser state, and isolate per-file extraction failures.

### Modified Capabilities

None. No published specs exist under `openspec/specs/` yet (`local-markdown-chunking`, `opensearch-chunk-embedding`, and `terminal-grounded-qa` remain unarchived).

## Impact

- **Infrastructure & config:** Updates `docker-compose.yml` (adds `docling-serve` service under `docling` profile), `.env.example`, and `src/rag/config.py` (`DoclingConfig`).
- **Source modules (`src/rag/`):** Updates `discovery.py`, `storage.py` (`SCHEMA_VERSION = 3` with `v2 -> v3` migration), `chunking.py` (`start_page`/`end_page` on `Passage`), `ingest.py`, `opensearch_store.py`, `retrieval.py`, `qa.py`, `cli.py`, and adds `src/rag/extractors.py` (or `docling_client.py` + `extractors.py`).
- **Tests (`tests/`):** Adds unit and CLI tests with `httpx.MockTransport` for Docling JSON responses, encrypted PDF trailer detection, v2->v3 SQLite migration, page-numbered citations, and fast-path `.txt`/`.md` preservation.
- **Data & runtime boundary:** Document bytes for non-text formats are sent over local HTTP to `RAG_DOCLING_URL` (default `http://127.0.0.1:5001`). Plain `.md`/`.markdown`/`.txt` never leave the Python process during parsing.

## Approval and assumptions

- **Approved by the user on 2026-11-16 (chat):** Option B — adopt OpenRAG's `docling-serve` architecture with a local fast-path for `.md`/`.markdown`/`.txt` and Docker `docling-serve` for rich formats, and proceed with OpenSpec creation and implementation.
- **Assumptions:**
  - `docling-serve` exposes `/health` and `/v1/convert/file` returning `{"document": {"json_content": ..., "md_content": ...}, "status": ..., "errors": [...]}` compatible with `docling-serve-cpu`.
  - Existing v2 SQLite databases (`data/rag.sqlite3`) migrate in place to v3 by adding `source_sha256` and `parser` columns on `documents` (without wiping existing active pointers).
