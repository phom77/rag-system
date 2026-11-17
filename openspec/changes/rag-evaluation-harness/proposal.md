# Proposal

## Why

The repository now supports multi-format ingestion (via fast-path text/Markdown and `docling-serve` for PDFs), scoped OpenSearch kNN retrieval, and grounded terminal Q&A (`rag search`, `rag ask`, `rag chat`). However, there is no repeatable benchmark harness to measure retrieval accuracy (`Recall@k`, `nDCG@k`), citation validity, abstention behavior, or groundedness when tuning chunking, hybrid retrieval, or models—and the unused synthetic Markdown handbook (`tests/fixtures/company_handbook/`) should be replaced with a benchmark structure tailored to scientific research paper PDFs.

## What Changes

- Remove the unused `tests/fixtures/company_handbook/` Markdown files while keeping `tests/fixtures/sample_corpus/` intact for automated unit and integration tests.
- Create a versioned benchmark workspace under `benchmarks/`:
  - `benchmarks/papers/` (git-ignored `*.pdf` files so large or license-restricted scientific papers stay out of Git, plus `.gitkeep` and `benchmarks/README.md`).
  - `benchmarks/manifest.json` recording corpus version, paper identifiers/sources, usage rights, and expected SHA-256 checksums for reproducible snapshot checks.
  - `benchmarks/dataset.jsonl` storing versioned evaluation queries with `query_id`, `query`, `slice` (`answerable`, `multi_page`, `table`, `unanswerable`, `prompt_injection`), `answerability`, relevance labels by `(source_path, page_no)` unit, and optional `reference_answer` / `expected_facts`.
- Add an evaluation module (`src/rag/evaluation.py`) and CLI command (`rag eval`) supporting:
  - Retrieval evaluation (`Recall@k`, `nDCG@k` with deduplicated `(source_path, page_no)` relevance units, explicit denominators, and zero-label handling).
  - Grounded Q&A evaluation (`Citation Validity`, expected-evidence citation hit rate, `unanswerable` abstention rate, `answerable` coverage / incorrect abstention rate).
  - Optional `--judge` mode using an OpenAI-compatible LLM with a fixed rubric (`supported`, `unsupported`, `contradicted`, `useful`) to score groundedness and answer quality, explicitly reporting `NOT MEASURED` when `--judge` is omitted.
  - `--retrieval-only` flag to benchmark vector retrieval without calling the generation LLM.
  - Manifest verification (`--verify-manifest`) checking that ingested/local PDFs match the manifest snapshot and SHA-256 before scoring.
  - Structured JSON (`--out-json`) and human-readable Markdown (`--out-md`) report generation including pipeline/model versions, denominators, per-slice breakdowns, and per-query trace rows for human review.
- **Out of scope:** Automated downloading of copyrighted PDFs, CI execution against live Kaggle/ngrok or `docling-serve` endpoints, and hybrid BM25+kNN retrieval changes (the harness establishes the baseline first).

## Capabilities

### New Capabilities

- `rag-evaluation`: Manage a versioned, manifest-backed scientific paper benchmark dataset and execute reproducible retrieval and grounded Q&A evaluations (`rag eval`) producing JSON and Markdown metric reports.

### Modified Capabilities

None. No published specs exist under `openspec/specs/` yet.

## Impact

- **Removed fixtures:** Deletes `tests/fixtures/company_handbook/*.md` (confirmed unreferenced by any test).
- **New benchmark structure:** Adds `benchmarks/README.md`, `benchmarks/manifest.json`, `benchmarks/dataset.jsonl`, `benchmarks/papers/.gitkeep`, and `.gitignore` rules for `benchmarks/papers/*.pdf` and `benchmarks/reports/`.
- **Code modules (`src/rag/`):** Adds `src/rag/evaluation.py` (dataset/manifest loader, metric calculators, optional LLM judge, report writers), extends `src/rag/config.py` if needed for optional `JudgeConfig` / `RAG_JUDGE_MODEL` (falling back to `LLMConfig`), and adds `rag eval` to `src/rag/cli.py`.
- **Tests & docs:** Adds `tests/test_evaluation.py` and CLI tests in `tests/test_cli.py` using synthetic manifests, fake OpenSearch/embedder/LLM doubles, and mocked `httpx` responses; updates `README.md`.

## Approval and assumptions

- **Confirmed by the user on 2026-11-17 (chat):**
  - Remove `tests/fixtures/company_handbook/`, preserve `tests/fixtures/sample_corpus/` for automated unit/integration tests, and create a separate benchmark structure for scientific research paper PDFs.
  - Store PDF files in `benchmarks/papers/` (git-ignored) and commit `manifest.json` + `dataset.jsonl` (sources, SHA-256, queries, page-level relevance labels).
  - Build the full `rag eval` command covering Retrieval (`Recall@k`, `nDCG@k`), Grounded Q&A (`Citation Validity`, `No-answer accuracy`), JSON/Markdown reporting, and optional LLM-as-judge groundedness scoring.
- **Assumptions / TBD:**
  - Actual scientific paper PDFs and their curated questions will be supplied locally by the user in `benchmarks/papers/`; the repository ships a valid schema + synthetic sample manifest/dataset template (or starter entries) plus a helper/validation path so `rag eval` can be exercised immediately.
  - Implementation approval pending user review of this OpenSpec change before running `openspec-apply-change`.
