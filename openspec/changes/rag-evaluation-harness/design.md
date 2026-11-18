# Design

## Context

See [proposal.md](proposal.md) for motivation and approved choices. The repository already implements:
- Multi-format ingestion (`rag ingest`) with `start_page` / `end_page` lineage in [src/rag/ingest.py](../../../src/rag/ingest.py), [src/rag/chunking.py](../../../src/rag/chunking.py), and [src/rag/opensearch_store.py](../../../src/rag/opensearch_store.py).
- Scoped kNN retrieval (`retrieve_chunks`) in [src/rag/retrieval.py](../../../src/rag/retrieval.py).
- Grounded Q&A (`answer_question`) with `<evidence>` isolation and strict citation verification in [src/rag/qa.py](../../../src/rag/qa.py).
- Repository evaluation rules in [docs/rag/evaluation-plan.md](../../../docs/rag/evaluation-plan.md) and [rules/rag-evaluation.md](../../../rules/rag-evaluation.md).

## Goals / Non-Goals

**Goals:**
- Provide a manifest + JSONL schema tailored to multi-page PDF research papers (`(source_path, page_no)` relevance units) and compatible with any ingested corpus.
- Compute exact, deterministic retrieval (`Recall@k`, `nDCG@k`) and Q&A (`Citation Validity`, `Abstention Accuracy`, `Answerable Coverage`) metrics with clear per-slice breakdowns and denominators.
- Support offline/mocked testing in `pytest` while enabling real end-to-end benchmarking locally once the user places PDFs in `benchmarks/papers/` and turns on `docling-serve` + Kaggle/ngrok.

**Non-Goals:**
- Committing large or copyrighted research PDFs into Git (`benchmarks/papers/*.pdf` and `benchmarks/reports/` are git-ignored).
- Modifying retrieval ranking or chunking algorithms in this change (establish the measurement baseline first).

## Decisions

### 1. Relevance unit and deduplication for multi-page PDFs
- **Decision:** Define the relevance unit as `(source_path, page_no)` when `pages` are specified in a dataset label (and `source_path` when `pages` is `None`/empty, e.g. for `.md`/`.txt` or document-level labels).
  - A retrieved `RetrievalHit` covers `(hit.source_path, p)` for `p` in `range(hit.start_page, (hit.end_page or hit.start_page) + 1)` if `hit.start_page is not None`, else `(hit.source_path, None)`.
  - During `Recall@k` and `nDCG@k` computation, track `seen_units` across ranks `1..k`: only the **first** hit matching a labeled `(source_path, page_no)` unit contributes gain to DCG@k and counts toward Recall@k.
- **Rationale:** Matches [docs/rag/evaluation-plan.md](../../../docs/rag/evaluation-plan.md) ("Define the unit of relevance and deduplication rules") and prevents a multi-chunk overlap on page 3 from artificially pushing `Recall@k` or `nDCG@k` past `1.0`.
- **Alternative considered:** Chunk-ID ground truth (`chunk_id`). Rejected because `chunk_id` changes whenever `chunk_size`, `chunk_overlap`, or `docling-serve` version changes, making cross-configuration comparison impossible! `(source_path, page_no)` remains stable across chunking and parser tuning.

### 2. Benchmark directory layout & Git hygiene
- **Decision:**
  - Delete `tests/fixtures/company_handbook/` (confirmed unused by any test).
  - Keep `tests/fixtures/sample_corpus/` untouched for automated tests.
  - Add `benchmarks/` with:
    - `benchmarks/papers/.gitkeep` (git-ignored `benchmarks/papers/*.pdf`)
    - `benchmarks/reports/.gitkeep` (git-ignored `benchmarks/reports/*` except `.gitkeep`)
    - `benchmarks/manifest.json` (versioned schema `1`: `snapshot_id`, `description`, `usage_rights`, `papers` list with `source_path`, `title`, `source_url`, `license`, `sha256`)
    - `benchmarks/dataset.jsonl` (starter schema template / example queries aligned with `manifest.json`, ready for the user to populate alongside their PDFs)
    - `benchmarks/README.md` (workflow guide: drop PDFs -> compute/update SHA-256 -> `rag ingest benchmarks/papers` -> `rag eval`)
- **Rationale:** Keeps Git clean and license-safe while versioning ground-truth queries, SHA-256 snapshots, and provenance.

### 3. Manifest verification (`--verify-manifest`)
- **Decision:** When `--verify-manifest` is passed (or automatically when `manifest.json` sits next to `dataset.jsonl` and `--papers-dir` is provided), compute SHA-256 of local PDFs under `--papers-dir` (or check active documents in SQLite `documents.source_sha256`) against `manifest.json`:
  - Fail explicitly if an expected paper is missing or its SHA-256 differs from the manifest (unless `--no-verify-manifest` is passed during rapid local iteration on new drafts).
  - Also provide a small helper sub-option or script behavior (e.g. `rag eval --init-manifest`? Keep it simple: document `sha256sum` or add `rag eval-init`? No, keep CLI minimal — `rag eval` validates the manifest and prints expected vs actual SHA-256 on mismatch!).
- **Rationale:** Prevents comparing retrieval scores across silently drifted PDF snapshots.

### 4. Q&A & Optional LLM-as-Judge Scoring
- **Decision:**
  - Always evaluate deterministic Q&A metrics when not `--retrieval-only`:
    - `verified_citation_rate`: fraction of `answered` queries whose returned citations are all verified (always 1.0 under `qa.py`, tracked explicitly as a regression guard).
    - `expected_evidence_hit_rate`: fraction of `answered` queries (on `answerable` items) whose verified citations overlap at least one labeled relevant `(source_path, page_no)` unit.
    - `answerable_coverage`: fraction of `answerable` queries returning `status == "answered"`.
    - `incorrect_abstention_rate`: fraction of `answerable` queries returning `status == "no_answer"`.
    - `unanswerable_abstention_rate`: fraction of `unanswerable` (including `prompt_injection`) queries returning `status == "no_answer"`.
    - `dependency_error_count`: count of queries failing with `EmbeddingError`/`LLMError`/`OpenSearchStoreError` (excluded from quality numerators? No — kept in total denominator and reported separately so failures never silently inflate accuracy!).
  - When `--judge` is enabled:
    - Configure judge via `RAG_JUDGE_MODEL` / `--judge-model` (defaults to `RAG_LLM_MODEL`), `RAG_JUDGE_BASE_URL` (falls back to `RAG_LLM_BASE_URL` / `RAG_EMBEDDING_BASE_URL`), `RAG_JUDGE_API_KEY`.
    - Send question, generated answer, cited passage texts, and optional `reference_answer` to the judge requesting strict JSON: `{"groundedness": "supported"|"partial"|"unsupported"|"contradicted", "useful": true|false, "rationale": "..."}`.
    - Record `judge_model` and rubric version in the report; when `--judge` is off, explicitly record `NOT MEASURED`.
- **Rationale:** Separates deterministic metrics (fast, zero extra API cost) from optional LLM-judge metrics, following [docs/rag/evaluation-plan.md](../../../docs/rag/evaluation-plan.md).

## Risks / Trade-offs

- **[Risk] User drops PDFs into `benchmarks/papers/` before updating `manifest.json` / `dataset.jsonl`** → **Mitigation:** Provide clear error messages showing missing/mismatched SHA-256s and document a clear step-by-step workflow in `benchmarks/README.md` (including `--no-verify-manifest` for draft iteration).
- **[Risk] Ground-truth labels by page can miss cases where Docling shifts a paragraph across a page boundary or lacks `page_no`** → **Mitigation:** Allow `pages` in `dataset.jsonl` to be a list (e.g. `[4, 5]`) or `null` for document-level matching.
- **[Risk] LLM-as-judge calls double generation latency and can be noisy** → **Mitigation:** Make `--judge` opt-in, separate `JudgeConfig`, and export per-query Markdown/JSON traces so humans can audit or score a sample directly.
