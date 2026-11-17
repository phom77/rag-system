# Tasks

Implement against [rag-evaluation spec](specs/rag-evaluation/spec.md) and [design](design.md). Pause and return to the user if implementation requires new external packages or changes to `tests/fixtures/sample_corpus/`.

## 1. Benchmark workspace & fixture cleanup

- [x] 1.1 Remove unused `tests/fixtures/company_handbook/` Markdown files while keeping `tests/fixtures/sample_corpus/` untouched, and update `.gitignore` to ignore `benchmarks/papers/*.pdf` and `benchmarks/reports/*` (preserving `.gitkeep`). Verify that `.venv/bin/pytest -v` still passes without `company_handbook/`.
- [x] 1.2 Create `benchmarks/README.md`, `benchmarks/papers/.gitkeep`, `benchmarks/reports/.gitkeep`, `benchmarks/manifest.json` (versioned schema template), and `benchmarks/dataset.jsonl` (starter schema template), and implement manifest/dataset validation (`load_manifest`, `load_dataset`, `verify_manifest`) in `src/rag/evaluation.py`. Verify with unit tests in `tests/test_evaluation.py` covering valid loading, duplicate `query_id` rejection, invalid `answerability` rejection, and SHA-256 mismatch detection.

## 2. Retrieval & Q&A metric computation

- [x] 2.1 Implement page-aware deduplicated retrieval scoring (`compute_recall_at_k`, `compute_ndcg_at_k`, `evaluate_retrieval`) in `src/rag/evaluation.py` using `(source_path, page_no)` relevance units and excluding zero-label queries from ranking averages. Verify with unit tests in `tests/test_evaluation.py` covering multi-chunk same-page deduplication, multi-page hits, graded relevance, and empty-label handling.
- [x] 2.2 Implement grounded Q&A metric aggregation (`evaluate_qa`, covering `answerable_coverage`, `incorrect_abstention_rate`, `unanswerable_abstention_rate`, `verified_citation_rate`, `expected_evidence_hit_rate`, `dependency_error_count`, and per-slice summaries) and `--retrieval-only` behavior. Verify with unit tests in `tests/test_evaluation.py` using fake store/embedder/LLM doubles.

## 3. Optional LLM-as-judge & report generation

- [x] 3.1 Add `JudgeConfig` (optional `RAG_JUDGE_*` env vars with fallback to `LLMConfig`) in `src/rag/config.py` and implement `judge_answer(...)` in `src/rag/evaluation.py` with structured rubric parsing (`supported`/`partial`/`unsupported`/`contradicted`, `useful`), explicitly marking groundedness/answer quality `NOT MEASURED` when `--judge` is disabled. Verify with unit tests in `tests/test_evaluation.py` using `httpx.MockTransport` / fake judge LLM.
- [x] 3.2 Implement JSON and Markdown report serializers (`format_report_json`, `format_report_markdown`, `write_reports`) in `src/rag/evaluation.py` recording snapshot ID, `config_id`, model IDs, `k`, denominators, per-slice breakdowns, unmeasured metrics, and per-query traces. Verify with unit tests in `tests/test_evaluation.py`.

## 4. CLI (`rag eval`), documentation & verification

- [x] 4.1 Wire `rag eval` (`--dataset`, `--manifest`, `--papers-dir`, `--verify-manifest`, `--db`, `--root`, `--k`, `--min-score`, `--retrieval-only`, `--judge`, `--judge-model`, `--out-json`, `--out-md`, plus OpenSearch/Embedding/LLM flags) in `src/rag/cli.py`. Verify with CLI tests in `tests/test_cli.py` covering retrieval-only evaluation, full Q&A + judge evaluation, manifest mismatch error exit, and report file outputs.
- [x] 4.2 Update `README.md` with benchmark and `rag eval` usage instructions, then run `.venv/bin/pytest -v`, `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`, and `openspec validate rag-evaluation-harness --strict`.

### Verification results (2026-11-17)

- `.venv/bin/pytest -v`: `89 passed, 1 skipped in 0.81s` (`PASS`).
- `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`: `90 passed in 5.63s` (`PASS`, including live Docker OpenSearch `3.8.0` integration test).
- `.venv/bin/rag --help`: prints `{ingest,show,search,ask,chat,eval}` (`PASS`).
- `openspec validate rag-evaluation-harness --strict`: `Change 'rag-evaluation-harness' is valid` (`PASS`).
- **Not yet run:** Live benchmark run against user-supplied research paper PDFs in `benchmarks/papers/` (awaiting the user adding PDFs, manifest entries, and labeled queries, with `docling-serve` and Kaggle running).

## Workflow follow-up

- Add your scientific research paper PDFs into `benchmarks/papers/`, update `benchmarks/manifest.json` (with paper titles, licenses, and SHA-256 checksums) and `benchmarks/dataset.jsonl` (with curated questions and page-level ground truth), then run `docker compose up -d docling-serve`, `rag ingest benchmarks/papers --db data/rag.sqlite3`, and `rag eval` when Kaggle is online to record the baseline report.
