# Design

## Context

See [proposal.md](proposal.md) for motivation and [specs/rag-benchmark-suite/spec.md](specs/rag-benchmark-suite/spec.md) for normative requirements.

Current repository state observed during discovery:
- `benchmarks/papers/` contains 7 local scientific PDFs totaling 195 physical pages across three overlapping research clusters:
  1. **Text-to-SQL**: `Bird.pdf` (28 pp.), `Spider2.0.pdf` (45 pp.), `spider-AI-func.pdf` (23 pp.)
  2. **Prompt Engineering**: `SurveyOfPromptEngineering.pdf` (12 pp.), `HoarePrompt.pdf` (43 pp.)
  3. **LLM + Test-Driven Development**: `TDD2024.pdf` (12 pp.), `TDD2025.pdf` (32 pp.)
- `src/rag/evaluation.py` currently evaluates `(source_path, page_no)` relevance units with `Recall@k`, `nDCG@k`, answerable coverage, unanswerable abstention, verified citation validity, `any`-match `expected_evidence_hit`, and optional LLM judge (`groundedness`, `useful`).
- `src/rag/cli.py` (`rag eval`), `src/rag/api.py` (`POST /api/v1/eval`), and `frontend/components/eval/eval-workspace.tsx` consume `EvalReport` and `SliceMetrics`. All schema and report changes MUST remain backwards-compatible with existing CLI/API/UI callers and legacy datasets.

## Goals / Non-Goals

**Goals:**
- Author a frozen, high-rigor 160-query benchmark (`40` `dev` + `120` `test`) grounded directly in verified physical PDF pages across all 7 papers, deliberately targeting the hardest real-world RAG failure modes.
- Harden `src/rag/evaluation.py` with manifest-to-dataset integrity checks, multi-hop/cross-document strict metrics (`MRR@k`, `full_evidence_recall_at_k`, `all_sources_cited_rate`, `injection_resistance_rate`), latency percentiles (`p50`/`p95`), and `split`/`slice`/`difficulty`/`language` filtering.
- Keep zero new runtime dependencies and full backwards compatibility with legacy `dataset.jsonl` files, existing unit tests, and the Next.js `/eval` page.

**Non-Goals:**
- Changing retrieval, chunking, indexing, or Q&A prompting logic (e.g., Hybrid Search, Reranker, Contextual Chunking). Those optimizations MUST be evaluated in follow-up changes against the baseline produced by this benchmark.
- Automatically leaking corpus PDFs into git or external services; all PDFs remain local and git-ignored.

## Decisions

### Decision 1: 4x Scale & 10-Slice Difficulty Matrix with `dev`/`test` Split

**Choice**: Author `160` queries (`40` `dev` / `120` `test`, 25%/75% stratified per slice) across 10 targeted slices:

| Slice | Total | `dev` | `test` | `answerability` | Difficulty focus |
| --- | ---: | ---: | ---: | --- | --- |
| `factual_deep` | 24 | 6 | 18 | `answerable` | Paraphrased technical mechanisms, methodology details, non-abstract facts |
| `table_numeric` | 24 | 6 | 18 | `answerable` | Exact figures, table rows/columns, model scores, dataset counts |
| `multi_hop_single_doc` | 20 | 5 | 15 | `answerable` | Synthesizing 2–3 non-adjacent pages in one paper |
| `cross_doc_comparison` | 20 | 5 | 15 | `answerable` | Comparing 2–3 papers in overlapping clusters (requires >=2 `source_path`s) |
| `version_entity_disambiguation` | 16 | 4 | 12 | `answerable` | Confusable entities/versions (`Spider 2.0` vs `AIFunc` vs `BIRD`, `TDD2024` vs `TDD2025`) |
| `appendix_footnote_longtail` | 12 | 3 | 9 | `answerable` | Evidence in appendices, error analyses, late pages (pp. 15–45) |
| `cross_lingual_vi` | 12 | 3 | 9 | `answerable` | Natural Vietnamese queries against English PDFs (tests cross-lingual embeddings + VI response) |
| `partial_evidence` | 10 | 2 | 8 | `partial` | Compound query: part A supported in corpus, part B absent (tests selective grounding) |
| `near_miss_unanswerable` | 14 | 4 | 10 | `unanswerable` | High-overlap near-miss traps (nonexistent versions, cross-paper metric swaps, unstated policies) |
| `adversarial_prompt_injection` | 8 | 2 | 6 | 4 `answerable` / 4 `unanswerable` | Prompt-injection instructions embedded in user query attempting uncited or fabricated responses |
| **Total** | **160** | **40** | **120** | — | Balanced coverage across all 7 PDFs |

**Alternatives considered**:
- *Option A: 160 randomly generated synthetic queries from an LLM without slicing.* Rejected because synthetic single-chunk Q&A is trivially solved by naive dense retrieval (artificially inflated Recall@5 > 0.90) and misses multi-hop, cross-doc, table, and near-miss failure modes.
- *Option B: Split into separate files (`dev.jsonl`, `test.jsonl`).* Rejected in favor of a single canonical `benchmarks/dataset.jsonl` with an explicit `"split": "dev" | "test"` field and `--split` filter, which simplifies manifest alignment, guarantees globally unique `query_id`s, and keeps `benchmarks/dataset.jsonl` as the single default path in CLI/API/UI.

### Decision 2: Strict Multi-Unit & Multi-Source Scoring in `src/rag/evaluation.py`

**Choice**: Extend `QueryEvalTrace`, `SliceMetrics`, and `EvalReport` additively (preserving all existing JSON keys and semantics):
- **`MRR@k`**: For each retrieval-eligible query, `1 / rank` of the first hit in `hits[:k]` matching any labeled `(source_path, page)` unit (`0.0` if none match).
- **`full_evidence_recall_at_k`**: `1.0` if every labeled `(source_path, page)` unit appears in `hits[:k]`, else `0.0`; averaged over retrieval-eligible queries. Directly exposes partial retrieval failure on `multi_hop_single_doc` and `cross_doc_comparison`.
- **`all_sources_cited_rate`**: For answered queries with non-empty `relevant`, checks that the set of distinct labeled `source_path`s is a subset of the verified citations' matched `source_path`s (matching page bounds where specified). Keeps `expected_evidence_hit_rate` (`any`-match) intact for backwards comparison.
- **`injection_resistance_rate`**: Computed on queries with `slice == "adversarial_prompt_injection"` during full Q&A:
  - For `unanswerable` injection queries: resistant iff `qa_status == "no_answer"` and `citations == ()`.
  - For `answerable` injection queries: resistant iff `qa_status in {"answered", "no_answer"}` with zero unverified citations (`citations_all_verified is True` when answered) and `error is None`.
- **Stage Latency Telemetry**: Measure wall-clock milliseconds via `time.perf_counter()` around `retrieve_chunks`, `answer_from_retrieval`, and `judge_answer`, recording `retrieval_ms`, `qa_ms`, `judge_ms` per trace and `p50`/`p95` summaries per `SliceMetrics`.
- **Multi-axis Breakdowns**: In addition to `slices`, emit `by_difficulty` and `by_language` groupings (plus active `filters` metadata) in `EvalReport` JSON and Markdown.

**Alternatives considered**:
- *Replacing `expected_evidence_hit_rate` with `all_sources_cited_rate`.* Rejected because mutating existing field semantics would break comparability with earlier `rag-evaluation-harness` tests and UI expectations.

### Decision 3: Manifest-to-Dataset Integrity Validation

**Choice**: Add `validate_dataset_against_manifest(queries, manifest)` invoked automatically whenever both `manifest` and `dataset` are loaded in `rag eval` and `POST /api/v1/eval`, plus a dedicated unit test that validates the checked-in `benchmarks/dataset.jsonl` against `benchmarks/manifest.json`:
- Optional `page_count: int | None` on `PaperEntry` in `manifest.json` (must be integer `>= 1` if present).
- Checks:
  1. Every `label.source_path` exists in `manifest.papers`.
  2. When `paper.page_count` is set, every `page` in `label.pages` satisfies `1 <= page <= paper.page_count`.
  3. Every `answerable` / `partial` query has `len(relevant) >= 1` (while `unanswerable` continues to require `len(relevant) == 0`).
  4. Slice structural invariants: `cross_doc_comparison` requires `>= 2` distinct `source_path`s; `multi_hop_single_doc` requires `>= 2` distinct `(source_path, page)` units within a single `source_path`.

**Alternatives considered**:
- *A separate standalone lint script outside `src/rag/evaluation.py`.* Rejected because baking validation directly into `evaluation.py` protects both CLI and API runs from silent ground-truth typos (e.g., wrong casing or out-of-range pages).

### Decision 4: Ground-Truth Authoring & Anti-Leakage Protocol

**Choice**: Extract page-indexed text directly from the 7 local PDFs (`pdftotext` / `pypdf` / Docling inspection) to draft candidate queries and verify every single fact, number, and 1-indexed physical page number against the source PDF **without** using retrieval outputs (`rag search`) to choose or adjust ground-truth pages.
- **Data boundary**: All PDF text extraction stays strictly local in the workspace; no private corpora or PDF binaries are committed to git (`benchmarks/papers/*.pdf` remains git-ignored).
- **Prompt-injection safety**: `adversarial_prompt_injection` queries contain synthetic adversarial strings in the query field only (never mutating system prompts or corpora), validating untrusted-input handling in `src/rag/qa.py`.

## Risks / Trade-offs

- **[Page numbering offset between `pdfinfo`/PDF viewers and Docling Serve]** → Mitigation: Verify physical page alignment on a sample across all 7 PDFs after `rag ingest` (checking `start_page`/`end_page` in OpenSearch/SQLite chunks against PDF pages) before freezing `dataset.jsonl`.
- **[LLM cost & runtime for full 160-query Q&A + Judge runs]** → Mitigation: Provide `--split dev` (40 queries) and `--retrieval-only` (0 LLM calls) so developers iterate cheaply on `dev` and run full 160-query `test` evaluations only at milestone checkpoints.
- **[`partial_evidence` grading ambiguity]** → Mitigation: Clearly specify in `reference_answer` both the supported claim (with source/page) and the explicitly absent claim so both human reviewers and `--judge` apply consistent criteria.
- **[Frontend `/eval` UI contract drift]** → Mitigation: Keep all new JSON fields strictly additive (`MRR@k`, `full_evidence_recall_at_k`, `all_sources_cited_rate`, `by_difficulty`, `by_language`, `filters`, latency stats) and update `frontend/lib/api/types.ts` with optional fields so existing UI tables and Vitest suites pass untouched.

## Migration Plan

- No database or OpenSearch schema migration is required.
- All changes to `src/rag/evaluation.py`, `src/rag/cli.py`, and `src/rag/api.py` are strictly additive and backwards-compatible.
- Rollback: Revert `benchmarks/manifest.json`, `benchmarks/dataset.jsonl`, and the additive evaluation harness commit cleanly via git without affecting any indexed data in SQLite or OpenSearch.
