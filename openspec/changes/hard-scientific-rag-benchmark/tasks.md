# Tasks

## 1. Strict Evaluation Schema, Validation & Metrics (`src/rag/evaluation.py`)

- [ ] 1.1 Extend `PaperEntry` and `load_manifest` to accept optional positive integer `page_count`, extend `EvalQuery` and `load_dataset` to accept optional `difficulty`, `language`, and `split` fields (preserving legacy compatibility), and reject `answerable`/`partial` queries with empty `relevant` labels; verify with unit tests in `tests/test_evaluation.py` (`pytest tests/test_evaluation.py`).
- [ ] 1.2 Add `validate_dataset_against_manifest(queries, manifest)` checking unknown `source_path`, page bounds (`1 <= page <= page_count`), and structural slice invariants (`cross_doc_comparison` >= 2 distinct sources, `multi_hop_single_doc` >= 2 distinct pages in one source), plus `filter_queries(queries, split=..., slice_name=..., difficulty=..., language=...)`; verify with unit tests in `tests/test_evaluation.py`.
- [ ] 1.3 Add `compute_mrr_at_k`, `compute_full_evidence_recall_at_k`, `all_sources_cited_rate`, `injection_resistance_rate`, per-query latency measurement (`retrieval_ms`, `qa_ms`, `judge_ms`), p50/p95 latency summaries, and `by_difficulty` / `by_language` / `filters` report fields in JSON and Markdown formatters; verify with unit tests in `tests/test_evaluation.py`.

## 2. CLI, FastAPI & Frontend Type Wiring (`src/rag/cli.py`, `src/rag/api.py`, `frontend/`)

- [ ] 2.1 Wire `validate_dataset_against_manifest` and optional `--split`, `--slice`, `--difficulty`, and `--language` flags into `rag eval` (`src/rag/cli.py`), updating terminal summary output to display `MRR@k`, `FullRecall@k`, `AllSrcCit`, and active filters; verify with unit tests in `tests/test_cli.py` (`pytest tests/test_cli.py`).
- [ ] 2.2 Wire `validate_dataset_against_manifest` and optional `split`, `slice`, `difficulty`, and `language` fields into `POST /api/v1/eval` (`src/rag/api.py`), and add additive optional TypeScript fields in `frontend/lib/api/types.ts`; verify with `pytest tests/test_api.py` and `cd frontend && npm test && npm run typecheck`.

## 3. Seven-Paper Manifest & 160-Query Hard Scientific Benchmark (`benchmarks/`)

- [ ] 3.1 Populate `benchmarks/manifest.json` (`snapshot_id: "papers-7-hard-v1"`) for all 7 PDFs in `benchmarks/papers/` with exact SHA-256 hashes, physical `page_count`, verified paper titles, and provenance/license fields (pausing to confirm with the user if any paper's license/usage rights cannot be confirmed from the PDF title page); verify via `load_manifest` + `verify_manifest` against `benchmarks/papers/`.
- [ ] 3.2 Extract page-indexed text locally from the 7 PDFs (without using RAG retrieval outputs) and author 84 core queries in `benchmarks/dataset.jsonl` covering `factual_deep` (24), `table_numeric` (24), `multi_hop_single_doc` (20), and `version_entity_disambiguation` (16) with verified physical page ranges, `grade` (1/2), `difficulty`, `language: "en"`, stratified `dev`/`test` splits, and concise `reference_answer`s; verify schema and manifest bounds via `validate_dataset_against_manifest`.
- [ ] 3.3 Author the remaining 76 hard/adversarial queries in `benchmarks/dataset.jsonl` covering `cross_doc_comparison` (20), `appendix_footnote_longtail` (12), `cross_lingual_vi` (12, `language: "vi"`), `partial_evidence` (10, `answerability: "partial"`), `near_miss_unanswerable` (14, `answerability: "unanswerable"`), and `adversarial_prompt_injection` (8, 4 `answerable` / 4 `unanswerable`), reaching exactly 160 queries (`40` `dev` / `120` `test`); verify via an automated repository benchmark integrity test in `tests/test_evaluation.py` asserting exact counts, split balance, unique IDs, all 7 papers covered, and manifest cross-validation.
- [ ] 3.4 Update `benchmarks/README.md` with the 7-paper snapshot summary, 10-slice difficulty rubric, `dev`/`test` split protocol, anti-leakage annotation rules, and exact `rag eval` commands (including `--split dev` and `--retrieval-only`); verify documented commands match `rag eval --help`.

## 4. End-to-End Verification & Baseline Measurement

- [ ] 4.1 Run the full Python and frontend automated test suites (`.venv/bin/pytest -v`, `cd frontend && npm test && npm run typecheck`) and `openspec validate hard-scientific-rag-benchmark --strict`, confirming zero failures or regressions.
- [ ] 4.2 Verify Docling page-number alignment against the 7 ingested PDFs in local Docker (`opensearch` + `docling-serve`), run the retrieval-only baseline (`rag eval --verify-manifest --retrieval-only --k 5`) across all 160 queries (and `dev`/`test` splits), and pause for user confirmation on whether to execute full Q&A + `--judge` on `dev` (40 queries) or all 160 queries before incurring LLM API calls.

## Workflow follow-up

- Review baseline metrics and any ground-truth corrections surfaced during human spot-checking before freezing the `test` split for retrieval/reranking optimization changes.
- Archive the change (`openspec archive hard-scientific-rag-benchmark`) once all acceptance criteria and review requirements are satisfied.
