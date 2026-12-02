# Design

## Context

See [proposal.md](proposal.md) for motivation and approved scope (Option B, modeled on OpenRAG). Currently:
- [src/rag/discovery.py](../../../src/rag/discovery.py) only accepts `.md` and `.markdown`.
- [src/rag/ingest.py](../../../src/rag/ingest.py) assumes every file is UTF-8 text decoded via `normalize_bytes`.
- [src/rag/storage.py](../../../src/rag/storage.py) is on `SCHEMA_VERSION = 2` (`documents` has no `source_sha256` or `parser` column).
- [src/rag/chunking.py](../../../src/rag/chunking.py) produces `Passage` records with line/char offsets and `heading_path`, without page numbers.

## Goals / Non-Goals

**Goals:**
- Support plain-text (`.md`, `.markdown`, `.txt`) fast-path and `docling-serve` rich-format extraction under one clean `DocumentExtractor` / `DoclingServeClient` abstraction.
- Avoid redundant `docling-serve` round-trips on unchanged files by tracking `source_sha256` and `parser` key in SQLite v3.
- Preserve page numbers (`start_page`, `end_page`) from Docling JSON (`texts`, `tables`, `pictures`) through OpenSearch, `rag show`, `rag search`, and `rag ask` citations.
- Keep `.venv` lightweight (using existing `httpx`, no `docling`/PyTorch packages installed in `.venv`).

**Non-Goals:**
- Async background polling (`/v1/convert/file/async`) unless needed later — sync `POST /v1/convert/file` with configurable timeout (`RAG_DOCLING_TIMEOUT`, default `300s`) keeps the CLI simple and deterministic.
- VLM picture annotation providers (left out of scope; uncaptioned picture-only documents emit OpenRAG's `<!-- image -->` marker when no other text/tables exist, or are rejected as textless if completely empty).

## Decisions

### 1. Docker Compose & `DoclingConfig`
- **Decision:** Add a `docling-serve` service (`ghcr.io/docling-project/docling-serve-cpu:latest`, port `127.0.0.1:5001:5001`, healthcheck `GET /health`) under `profiles: ["docling"]` in `docker-compose.yml`.
- **Rationale:** Matches OpenRAG's isolated service model (`port 5001`, `/health`) while keeping `docker compose up -d` fast when only OpenSearch is needed; `docker compose up -d docling-serve` or `docker compose --profile docling up -d` starts Docling explicitly.
- **Configuration (`src/rag/config.py`):** Add `DoclingConfig`:
  - `RAG_DOCLING_URL` (default `http://127.0.0.1:5001`)
  - `RAG_DOCLING_TIMEOUT` (default `300.0`)
  - `RAG_DOCLING_OCR` (default `false`)
  - `RAG_DOCLING_OCR_LANGUAGES` (default `"vi,en"` — translated via OpenRAG's `easyocr` mapping so Vietnamese + English work out of the box when OCR is enabled)
  - `RAG_DOCLING_TABLE_STRUCTURE` (default `true`)
  - `RAG_DOCLING_INCLUDE_IMAGES` (default `false`)
  - Include a deterministic `parser_key` string (e.g. `docling:ocr=0,lang=vi+en,table=1`) stored in SQLite so toggling OCR/table flags invalidates unchanged hash skip and re-extracts!

### 2. Docling API & Structured Page-Aware Extraction (`src/rag/docling_client.py` & `src/rag/extractors.py`)
- **Decision:** Call `POST <docling_url>/v1/convert/file` with multipart `files=(filename, data)` and form options (`to_formats=["json"]`, `image_export_mode="placeholder"`, `do_ocr`, `ocr_engine="easyocr"`, `ocr_lang`, `do_table_structure`).
- **Parsing `document.json_content`:**
  - Group `texts` and `tables` by `page_no` (from `prov[0].page_no`, defaulting to `1` if `prov` is absent; for unpaged formats like `.docx`/`.html`/`.csv`, check if `prov` exists—if `pages` dict in `json_content` is empty/1-page non-PDF or `prov` is missing, still render headings + tables cleanly and record `page_no` only when `prov` actually contains `page_no`).
  - Preserve Markdown structure so `split_markdown` works seamlessly:
    - Items with `label in {"title", "section_header"}` render as `# <text>` or `## <text>` (respecting `level` clamped to `1..6`).
    - Items with `label == "list_item"` render as `- <text>`.
    - Tables convert `data.table_cells` into Markdown pipe tables (`| col1 | col2 |` + `| --- | --- |`) per row (cleaner for `MarkdownHeaderTextSplitter` and LLM comprehension than raw tabs!).
    - Normalize CJK Kangxi radicals (`normalize_cjk_radicals`, adapted from OpenRAG) and run `normalize_text` (NFC, LF, control char stripping).
    - Fall back to `document.md_content` if `json_content` yields no texts/tables (e.g., if a server returns only Markdown).
  - **Page range tracking across chunks:** Build the full normalized Markdown string per page (`list[tuple[int | None, str]]`), join pages with `\n\n` while recording each page's `[char_start, char_end)` span in the full text. After `split_markdown(full_text, config)` runs on the full document (so headings carry across pages!), map each `Passage`'s `[start_char, end_char)` to `(start_page, end_page)` by overlapping page spans!
- **Rationale:** Gives both accurate cross-page heading hierarchy (`heading_path`), exact `full_text[start_char:end_char] == text`, AND accurate `start_page` / `end_page` for PDFs!

### 3. Encrypted PDF & Error Handling
- **Decision:** Port OpenRAG's lightweight trailer `/Encrypt` detector (`is_encrypted_pdf`) into `src/rag/docling_client.py` so if `docling-serve` returns a load failure on an encrypted PDF, the reason cleanly surfaces as `"PDF is password-protected (Incorrect password)"`.
- Distinguish user-input rejections (`RejectedInput` -> outcome `rejected`: oversized, invalid UTF-8 on plain text, password-protected PDF, no readable text) from operational/Docling service failures (unreachable `docling-serve`, HTTP 5xx, timeout -> outcome `failed`).

### 4. SQLite v2 -> v3 Migration & OpenSearch Mapping Compatibility
- **Decision:** Bump `SCHEMA_VERSION = 3` in `src/rag/storage.py`:
  - `documents` gains `source_sha256 TEXT` and `parser TEXT`.
  - `_migrate_v2_to_v3` runs `ALTER TABLE documents ADD COLUMN source_sha256 TEXT` and `ALTER TABLE documents ADD COLUMN parser TEXT` without resetting existing `current_revision_id` pointers (so already-ingested Markdown corpora stay intact!). Wait: on the next ingest of an already-ingested `.md` file, `state.source_sha256` is `None`, or wait — for plain-text `.md`/`.markdown`/`.txt`, we check `revision_id(text)` as before (or backfill `source_sha256`/`parser`? Checking `revision_id(text)` + `parser == "plain_text"` or matching when `state.parser is None` for `.md` keeps existing `.md` files `"unchanged"`!). Even cleaner: for plain-text files (`parser == "plain_text"`), match unchanged when `current_revision_id == revision` (regardless of `parser is None` from v2) AND `current_config_id` & `current_embedding_model` match! For Docling files (`parser.startswith("docling:")`), match unchanged when `source_sha256 == raw_sha256` and `parser == parser_key` and `current_config_id` & `current_embedding_model` match!
  - In `src/rag/opensearch_store.py`, add `"start_page": {"type": "integer"}`, `"end_page": {"type": "integer"}`, `"parser": {"type": "keyword"}` to `build_base_mappings()`. Existing OpenSearch indices with dynamic mapping enabled (OpenSearch default) automatically index these fields on new documents without requiring re-creation of `rag_chunks`.

### 5. CLI & Display Formatting
- **Decision:** Add optional ingestion flags to `rag ingest`:
  - `--docling-url`, `--docling-ocr` / `--no-docling-ocr`, `--docling-ocr-lang`, `--include-images`
  - Format lineage in `rag show`, `rag search`, and `rag ask` citations as:
    - When `start_page` is present: `page 3` (or `pages 3-4`) alongside `lines ...` (or `pages 3-4  lines 10-24`).
    - When `start_page` is `None` (`.md`/`.txt`): keep existing `lines X-Y` format unchanged so all existing CLI tests remain green.

## Risks / Trade-offs

- **[Risk] `docling-serve` container image is large (~3–4 GB) and takes ~15–30s to cold-start** → **Mitigation:** Placed under `profiles: ["docling"]` in `docker-compose.yml` and initialized lazily in `rag ingest` only when a non-plain-text file needs extraction.
- **[Risk] PDF extraction output varies slightly across `docling-serve` versions** → **Mitigation:** Normalize extracted text with `normalize_text` and track `parser_key` in SQLite; provide fallback to `md_content` if `json_content` has no `texts`/`tables`.
- **[Risk] Table-heavy `.xlsx`/`.csv` files split mid-row when `chunk_size` is small** → **Mitigation:** Render tables cleanly as Markdown pipe tables and rely on `RecursiveCharacterTextSplitter` line boundaries; note table-aware chunking as a future tuning improvement if evaluation shows degradation.
