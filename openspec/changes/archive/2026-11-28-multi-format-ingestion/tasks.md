# Tasks

Implement against [multi-format-ingestion spec](specs/multi-format-ingestion/spec.md) and [design](design.md). Pause and return to the user if implementation requires installing PyTorch/`docling` directly into `.venv` or changing the approved Docker `docling-serve` architecture.

## 1. Infrastructure, config & SQLite v3 migration

- [x] 1.1 Add `docling-serve` service (`ghcr.io/docling-project/docling-serve-cpu:latest`, port `127.0.0.1:5001:5001`, `/health` healthcheck, `profiles: ["docling"]`) to `docker-compose.yml`, add `RAG_DOCLING_*` settings to `.env.example`, and implement `DoclingConfig` in `src/rag/config.py`. Verify with unit tests in `tests/test_config.py` covering defaults, boolean/language parsing, URL validation, and `parser_key` determinism.
- [x] 1.2 Upgrade `src/rag/storage.py` to `SCHEMA_VERSION = 3` (adding `source_sha256` and `parser` columns on `documents`, implementing non-destructive `v2 -> v3` migration, and refusing unknown versions). Verify with unit tests in `tests/test_storage.py` covering fresh v3 schema, v2 -> v3 migration preserving active revisions, and `source_sha256` / `parser` persistence.

## 2. Multi-format discovery & Docling Serve client

- [x] 2.1 Update `src/rag/discovery.py` with `PLAIN_TEXT_SUFFIXES` (`.md`, `.markdown`, `.txt`), `DOCLING_SUFFIXES`, and `IMAGE_SUFFIXES`, adding `include_images: bool = False` while keeping hidden-entry and symlink exclusions. Verify with unit tests in `tests/test_discovery.py` covering mixed formats with and without `include_images`.
- [x] 2.2 Implement `src/rag/docling_client.py` (`DoclingServeClient`, `DoclingConversionError`, `DoclingServiceUnavailableError`, `is_encrypted_pdf`, `extract_pages_from_docling_json`, `easyocr` language resolution). Verify with unit tests in `tests/test_docling_client.py` using `httpx.MockTransport` covering `POST /v1/convert/file`, structured multi-page JSON (`texts` + `tables` + headings), `md_content` fallback, encrypted PDF detection, textless output, and HTTP/network errors.

## 3. Extraction routing, page-aware chunking & OpenSearch lineage

- [x] 3.1 Extend `Passage` in `src/rag/chunking.py` with optional `start_page`, `end_page`, and `parser`, add `split_extracted_document(...)` to map chunk character spans onto page spans, and implement `src/rag/extractors.py` routing `.md`/`.markdown`/`.txt` locally and rich formats lazily through `DoclingServeClient`. Verify with unit tests in `tests/test_chunking.py` and `tests/test_extractors.py`.
- [x] 3.2 Update `src/rag/ingest.py`, `src/rag/opensearch_store.py`, `src/rag/retrieval.py`, and `src/rag/qa.py` to persist and return `start_page`, `end_page`, and `parser`, skip unchanged Docling files via `source_sha256` + `parser_key`, and isolate per-file Docling failures. Verify with unit tests in `tests/test_ingest.py`, `tests/test_opensearch_store.py`, `tests/test_retrieval.py`, and `tests/test_qa.py`.

## 4. CLI, documentation & end-to-end verification

- [x] 4.1 Wire `--docling-url`, `--docling-ocr` / `--no-docling-ocr`, `--docling-ocr-lang`, and `--include-images` on `rag ingest` in `src/rag/cli.py`, and format page numbers (`page X` / `pages X-Y`) when present in `rag show`, `rag search`, and `rag ask` / `rag chat`. Verify with CLI tests in `tests/test_cli.py` covering mixed `.md` + `.txt` + `.pdf` ingestion, unchanged PDF re-runs without calling Docling, and page-numbered citations.
- [x] 4.2 Update `README.md` with multi-format support and `docker compose up -d docling-serve` instructions, then run `.venv/bin/pytest -v`, `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`, and `openspec validate multi-format-ingestion --strict`.

### Verification results (2026-11-16)

- `.venv/bin/pytest -v`: `83 passed, 1 skipped in 0.54s` (`PASS`).
- `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`: `84 passed in 4.81s` (`PASS`, live Docker OpenSearch HTTPS integration test).
- `docker compose config --quiet`: `PASS` (verified `docling-serve` Compose service definition).
- `.venv/bin/rag ingest --help`: prints `--docling-url`, `--docling-ocr`, `--docling-ocr-lang`, `--include-images` (`PASS`).
- `openspec validate multi-format-ingestion --strict`: `Change 'multi-format-ingestion' is valid` (`PASS`).
- **Not yet run:** Live `docling-serve` container smoke test on real `.pdf`/`.docx` files (container not pulled/started in this session; covered via `httpx.MockTransport` unit/CLI tests).

## Workflow follow-up

- When running with real binary documents locally, start `docker compose up -d docling-serve`, wait for `http://127.0.0.1:5001/health`, and smoke-test `rag ingest` + `rag ask` on a folder containing real `.pdf` and `.docx` files.
- After independent review, archive completed OpenSpec changes (`local-markdown-chunking`, `opensearch-chunk-embedding`, `terminal-grounded-qa`, `multi-format-ingestion`) into `openspec/specs/`.
