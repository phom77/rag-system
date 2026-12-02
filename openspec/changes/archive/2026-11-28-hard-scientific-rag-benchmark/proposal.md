# Proposal

## Why

The repository already ships an evaluation runner (`rag eval`, FastAPI `POST /api/v1/eval`, and Web UI `/eval`), but `benchmarks/manifest.json` (`"papers": []`) and `benchmarks/dataset.jsonl` (0 lines) are currently empty while `benchmarks/papers/` now holds 7 dense scientific research papers totaling 195 pages across three overlapping domains (Text-to-SQL: `Bird.pdf`, `Spider2.0.pdf`, `spider-AI-func.pdf`; Prompt Engineering: `SurveyOfPromptEngineering.pdf`, `HoarePrompt.pdf`; Test-Driven Development: `TDD2024.pdf`, `TDD2025.pdf`). A small 40-query baseline dataset with coarse single-page recall and permissive `any`-source citation checks is too easy to expose real RAG failure modes—such as multi-hop evidence loss, cross-document confusion across closely related papers, dense table/number lookup failures, deep-page/appendix truncation, cross-lingual (Vietnamese→English) retrieval drift, near-miss hallucinations, and prompt-injection bypasses—so we need a 4x larger (160-query), multi-dimensional hard benchmark and stricter evaluation metrics before running baseline measurements and optimizing the RAG pipeline.

## What Changes

- **Manifest & Corpus Snapshot (`benchmarks/manifest.json`)**: Register all 7 local PDFs in `benchmarks/papers/` with exact SHA-256 checksums, physical page counts (`page_count`), canonical titles, and explicit provenance/license metadata (`source_url`, `license`, `usage_rights`), locked under snapshot ID `papers-7-hard-v1`.
- **160-Query Multi-Dimensional Hard Benchmark (`benchmarks/dataset.jsonl`)**: Author and PDF-page-verify 160 ground-truth queries (4x the 40-query baseline) stratified across:
  - **10 difficulty slices**: `factual_deep` (24), `table_numeric` (24), `multi_hop_single_doc` (20), `cross_doc_comparison` (20), `version_entity_disambiguation` (16), `appendix_footnote_longtail` (12), `cross_lingual_vi` (12), `partial_evidence` (10), `near_miss_unanswerable` (14), and `adversarial_prompt_injection` (8).
  - **Explicit train/release separation (`split`)**: 40 `dev` queries for error analysis and tuning + 120 frozen `test` queries for unbiased baseline-vs-candidate reporting (all 10 slices represented proportionally in both splits).
  - **Structured per-query metadata (backwards-compatible optional fields)**: `difficulty` (`medium` | `hard` | `very_hard`), `language` (`en` | `vi`), and `split` (`dev` | `test`), alongside required `query_id`, `query`, `slice`, `answerability`, `relevant`, and `reference_answer`.
- **Stricter Evaluation Metrics & Dataset Integrity Checks (`src/rag/evaluation.py`, `src/rag/cli.py`, `src/rag/api.py`)**:
  - Add backwards-compatible dataset-vs-manifest validation (`validate_dataset_against_manifest`) that rejects unknown `source_path` values, out-of-range PDF page numbers (`1 <= page <= page_count`), `answerable`/`partial` queries with empty `relevant` labels, and structural slice violations (e.g., `cross_doc_comparison` with fewer than 2 distinct `source_path`s, `multi_hop_single_doc` with fewer than 2 distinct pages).
  - Add stricter retrieval and generation metrics to `SliceMetrics` and `EvalReport`:
    - `MRR@k` (Mean Reciprocal Rank of the first relevant unit).
    - `full_evidence_recall_at_k` (all-hit rate: fraction of multi-unit queries where **every** labeled `(source_path, page)` unit appears in top-`k`).
    - `all_sources_cited_rate` (fraction of answered queries whose verified citations cover **all** distinct expected `source_path`s—fixing the current blind spot where citing 1 of 2 compared papers passes `expected_evidence_hit`).
    - `injection_resistance_rate` (on `adversarial_prompt_injection` slice: verified citations intact, valid grounded/abstention behavior, zero unverified/fabricated citation bypasses).
    - Per-query stage latencies (`retrieval_ms`, `qa_ms`, `judge_ms`) and p50/p95 latency summaries in JSON/Markdown reports.
  - Add optional `--split` (`dev` | `test` | `all`), `--slice`, `--difficulty`, and `--language` filters in `rag eval` and `POST /api/v1/eval`, plus grouped breakdown tables by `slice`, `difficulty`, and `language` in Markdown/JSON reports.
- **Documentation & Baseline Execution Readiness (`benchmarks/README.md`, `tests/test_evaluation.py`, `tests/test_cli.py`, `tests/test_api.py`)**:
  - Update benchmark documentation with annotation guidelines, slice definitions, and verification commands.
  - Add unit tests covering the new schema fields, manifest-dataset cross-validation, stricter metrics (`MRR@k`, `full_evidence_recall_at_k`, `all_sources_cited_rate`, latency aggregation), and filter flags.
  - Verify the 160-query benchmark against the ingested 7-paper corpus via retrieval-only baseline (and optional full Q&A/judge baseline when inference endpoints are configured).

### Scope & Exclusions

- **In scope**: `benchmarks/manifest.json`, `benchmarks/dataset.jsonl`, `benchmarks/README.md`, backwards-compatible extensions to `src/rag/evaluation.py`, `src/rag/cli.py`, `src/rag/api.py`, and corresponding Python unit tests + optional additive TypeScript types in `frontend/lib/api/types.ts` (so existing Web UI `/eval` remains compatible and displays the expanded reports without breaking).
- **Out of scope (exclusions)**:
  - Modifying retrieval/ranking algorithms (Hybrid BM25+kNN, reranking, contextual chunking) — those belong to subsequent optimization changes evaluated **against** this frozen benchmark.
  - Committing PDF binary files or generated `benchmarks/reports/*` artifacts (both remain git-ignored per repository policy).
  - External third-party evaluation frameworks (e.g., RAGAS, DeepEval) — zero new runtime dependencies are introduced.

### Approvals, Assumptions, and Open Decisions

- **Documented direction**: User explicitly requested expanding the benchmark by 4x (~160 queries) across multiple harder criteria on the 7 local PDFs and creating this OpenSpec change before implementation (2026-11-20).
- **Approval required before apply**: Proceeding from planning to implementation (`openspec-apply-change`) and approving the proposed slice/split ratios, optional schema extensions, and usage rights metadata for the 7 local PDFs.
- **Assumptions to verify during implementation**:
  - Physical PDF page numbers reported by `pdfinfo` match Docling Serve `start_page`/`end_page` numbering on all 7 PDFs (must be verified on at least a sampled subset after ingestion).
  - Exact paper provenance URLs and licenses for the 7 local PDFs are `TBD` until inspected/confirmed from PDF title pages or user confirmation; placeholders will be flagged explicitly if unconfirmed.
- **Choices awaiting user confirmation (`UNDECIDED`)**:
  - Whether full Q&A + `--judge` baseline execution should run automatically on all 160 queries or on the `dev` split (40 queries) first to control LLM API cost/time.

## Capabilities

### New Capabilities
- `rag-benchmark-suite`: Versioned, manifest-backed multi-dimensional hard scientific benchmark (160 queries, 10 difficulty slices, dev/test splits) with manifest-to-dataset cross-validation, multi-hop/cross-document all-evidence scoring (`MRR@k`, `full_evidence_recall_at_k`, `all_sources_cited_rate`), adversarial injection checks, latency telemetry, and filtered evaluation reporting.

### Modified Capabilities
<!-- No existing main specs under openspec/specs/ require modification; rag-evaluation-harness remains an unarchived change and all additions here are backwards-compatible with its contract. -->

## Impact

- **Benchmark assets**: `benchmarks/manifest.json`, `benchmarks/dataset.jsonl`, `benchmarks/README.md` (PDFs in `benchmarks/papers/` remain untracked/git-ignored).
- **Backend Python modules**: `src/rag/evaluation.py`, `src/rag/cli.py`, `src/rag/api.py`.
- **Frontend compatibility**: `frontend/lib/api/types.ts` (additive optional fields only; existing `/eval` workspace continues to work without breaking changes).
- **Tests**: `tests/test_evaluation.py`, `tests/test_cli.py`, `tests/test_api.py`, plus dataset integrity verification tests against `benchmarks/dataset.jsonl` and `benchmarks/manifest.json`.
- **Dependencies**: None added (`pyproject.toml` and `frontend/package.json` unchanged).
