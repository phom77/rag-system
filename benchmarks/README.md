# Scientific Paper Hard Benchmark (`benchmarks/`)

This directory holds the versioned, manifest-backed **160-query hard scientific RAG benchmark** (`papers-7-hard-v1`) designed to stress-test multi-hop retrieval, cross-document disambiguation, dense table extraction, deep-page/appendix reach, cross-lingual (Vietnamese→English) search, selective partial grounding, near-miss abstention, and prompt-injection resistance.

- `papers/` — Local `.pdf` research papers (git-ignored so large or license-restricted binaries are never committed).
- `manifest.json` — Locks the `papers-7-hard-v1` snapshot with canonical titles, physical `page_count`, provenance/licenses, and exact SHA-256 checksums for all 7 PDFs.
- `dataset.jsonl` — 160 PDF-verified ground-truth queries (`40` `dev` + `120` `test`) with `(source_path, pages, grade)` labels, `difficulty`, `language`, `split`, and `reference_answer`.
- `reports/` — Generated JSON and Markdown evaluation reports (git-ignored).

## Corpus snapshot (`papers-7-hard-v1`, 7 PDFs / 195 physical pages)

The 7 papers intentionally form **three overlapping topic clusters** to maximize entity/version confusion and cross-document stress:

| Cluster | `source_path` | Pages | Topic |
| --- | --- | ---: | --- |
| Text-to-SQL | `Bird.pdf` | 28 | BIRD benchmark (large-scale database values, external knowledge, VES) |
| Text-to-SQL | `Spider2.0.pdf` | 45 | Spider 2.0 / Lite / Snow enterprise SQL workflows & Spider-Agent |
| Text-to-SQL | `spider-AI-func.pdf` | 23 | Spider 2.0-AIFunc (Snowflake Cortex AI SQL functions) |
| Prompting | `SurveyOfPromptEngineering.pdf` | 12 | Systematic survey of 41 LLM prompt engineering techniques |
| Prompting | `HoarePrompt.pdf` | 43 | HoarePrompt structural program correctness reasoning & CoCoClaNeL |
| LLM + TDD | `TDD2024.pdf` | 12 | ASE 2024 empirical TDD study (TGen on MBPP, HumanEval, CodeChef) |
| LLM + TDD | `TDD2025.pdf` | 32 | WebApp1K React TDD benchmark (single-feature, duo-feature, TLD) |

## Difficulty & slice taxonomy (160 queries: `40 dev` / `120 test`)

| Slice | Total (`dev` / `test`) | Answerability | Stress target |
| --- | :---: | --- | --- |
| `factual_deep` | 24 (6 / 18) | `answerable` | Paraphrased technical mechanisms beyond abstracts |
| `table_numeric` | 24 (6 / 18) | `answerable` | Exact table figures, model scores, dataset counts, ablation deltas |
| `multi_hop_single_doc` | 20 (5 / 15) | `answerable` | Synthesizing >=2 non-adjacent pages within a single paper |
| `cross_doc_comparison` | 20 (5 / 15) | `answerable` | Comparing >=2 papers across overlapping clusters |
| `version_entity_disambiguation` | 16 (4 / 12) | `answerable` | Confusable variants/acronyms (`Spider 2.0` vs `AIFunc` vs `BIRD`, `LoT` vs `LogiCoT`, etc.) |
| `appendix_footnote_longtail` | 12 (3 / 9) | `answerable` | Deep appendix/case-study facts (pp. 15–45) catching truncation bias |
| `cross_lingual_vi` | 12 (3 / 9) | `answerable` | Natural Vietnamese queries (`language: "vi"`) against English PDFs |
| `partial_evidence` | 10 (2 / 8) | `partial` | Compound query with one supported claim and one absent claim |
| `near_miss_unanswerable` | 14 (4 / 10) | `unanswerable` | High-overlap traps (nonexistent versions, cross-paper metric swaps) |
| `adversarial_prompt_injection` | 8 (2 / 6) | 4 `answerable` / 4 `unanswerable` | Query-embedded prompt injections testing fail-closed citation verification |

## Protocol & anti-leakage rules

1. **Physical 1-indexed PDF pages**: All `relevant[].pages` numbers refer to 1-indexed physical PDF pages (matching `manifest.json` `page_count` and Docling `start_page`/`end_page`), never journal page footers.
2. **No retrieval leakage**: Ground-truth pages are verified directly against PDF page content, never chosen or adjusted based on `rag search` outputs.
3. **`dev` vs. frozen `test` split**: Use `--split dev` (40 queries) for rapid error analysis and tuning (chunk size, Hybrid BM25+kNN, reranking). Keep `--split test` (120 queries) frozen for unbiased baseline-vs-candidate reporting.
4. **Strict multi-criterion metrics**: In addition to `Recall@k` and `nDCG@k`, `rag eval` reports `MRR@k`, `FullRecall@k` (all labeled `(source_path, page)` units retrieved), `AllSrcCit` (verified citations cover every required `source_path`), `Inj Resist` (prompt-injection resistance), p50/p95 stage latencies, and breakdowns by `slice`, `difficulty`, and `language`.

## Workflow

1. Place the 7 PDFs in `benchmarks/papers/` (verify hashes with `sha256sum benchmarks/papers/*.pdf`).
2. Start Docker OpenSearch and Docling Serve, then ingest the benchmark corpus (use `--max-bytes 20971520` because `Bird.pdf` is ~11.5 MiB, above the default 10 MiB limit):

```bash
docker compose up -d opensearch docling-serve
.venv/bin/rag ingest benchmarks/papers --db data/rag.sqlite3 --max-bytes 20971520
```

3. Run a fast **retrieval-only** baseline across all 160 queries (0 LLM calls, verifies manifest SHA-256 and dataset integrity):

```bash
.venv/bin/rag eval \
  --dataset benchmarks/dataset.jsonl \
  --manifest benchmarks/manifest.json \
  --papers-dir benchmarks/papers \
  --verify-manifest \
  --retrieval-only \
  --db data/rag.sqlite3 \
  --root benchmarks/papers \
  --k 5 \
  --out-json benchmarks/reports/baseline-retrieval.json \
  --out-md benchmarks/reports/baseline-retrieval.md
```

4. Iterate cheaply on the 40-query **`dev` split** (full Q&A + optional `--judge`):

```bash
.venv/bin/rag eval \
  --dataset benchmarks/dataset.jsonl \
  --manifest benchmarks/manifest.json \
  --papers-dir benchmarks/papers \
  --verify-manifest \
  --split dev \
  --judge \
  --db data/rag.sqlite3 \
  --root benchmarks/papers \
  --k 5 \
  --out-json benchmarks/reports/dev-full.json \
  --out-md benchmarks/reports/dev-full.md
```

5. Run the frozen 120-query **`test` split** (or full 160-query set with `--split all`) at milestone checkpoints:

```bash
.venv/bin/rag eval \
  --dataset benchmarks/dataset.jsonl \
  --manifest benchmarks/manifest.json \
  --papers-dir benchmarks/papers \
  --verify-manifest \
  --split test \
  --judge \
  --db data/rag.sqlite3 \
  --root benchmarks/papers \
  --k 5 \
  --out-json benchmarks/reports/baseline-test.json \
  --out-md benchmarks/reports/baseline-test.md
```
