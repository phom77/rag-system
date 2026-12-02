# rag-benchmark-suite Specification

## Purpose
Defines a versioned, multi-dimensional hard scientific RAG benchmark suite with manifest-to-dataset integrity checks, multi-hop and cross-document strict scoring, adversarial injection checks, query filtering, and latency telemetry.

## Requirements

### Requirement: Manifest-backed multi-paper corpus snapshot with page bounds
The system SHALL support an optional positive integer `page_count` per paper in `manifest.json` and SHALL verify that every labeled paper in `benchmarks/manifest.json` matches its physical PDF SHA-256 checksum and file presence when manifest verification is enabled.

#### Scenario: Seven-paper manifest loads and verifies cleanly
- **WHEN** `manifest.json` registers all 7 local PDF papers with valid 64-character hex SHA-256 hashes, titles, and positive `page_count` values and manifest verification runs against `benchmarks/papers/`
- **THEN** manifest verification succeeds without modifying any corpus files

#### Scenario: Invalid page_count in manifest is rejected
- **WHEN** a paper entry in `manifest.json` specifies a non-integer or non-positive `page_count`
- **THEN** loading the manifest fails with a descriptive validation error before evaluation begins

### Requirement: Backwards-compatible multi-dimensional query metadata
The dataset loader SHALL accept optional per-query metadata fields `difficulty` (`easy`, `medium`, `hard`, `very_hard`), `language` (`en`, `vi`), and `split` (`dev`, `test`) on each JSONL query record while remaining fully compatible with datasets that omit these fields.

#### Scenario: Query with full metadata loads cleanly
- **WHEN** a JSONL dataset line includes valid `difficulty`, `language`, and `split` fields alongside `query_id`, `query`, `slice`, `answerability`, and `relevant`
- **THEN** the loader preserves all metadata values for filtering and reporting

#### Scenario: Legacy dataset without optional metadata remains valid
- **WHEN** a JSONL dataset line omits `difficulty`, `language`, and `split`
- **THEN** the loader accepts the query with unset optional metadata fields and executes evaluation without error

#### Scenario: Invalid optional metadata value is rejected
- **WHEN** a JSONL dataset line supplies an unsupported `difficulty`, `language`, or `split` value
- **THEN** loading the dataset fails with a descriptive validation error citing the offending `query_id`

### Requirement: Cross-validation of dataset labels against the manifest
When both a manifest and a dataset are provided, the system SHALL validate that every labeled `source_path` exists in the manifest, every labeled page number is within `1..page_count` when `page_count` is recorded, every `answerable` or `partial` query has at least one relevance label, and structural slice invariants hold.

#### Scenario: Unknown source file or out-of-range page fails validation
- **WHEN** a query labels a `source_path` not registered in `manifest.json` or references a page number greater than that paper's recorded `page_count`
- **THEN** validation aborts with an explicit error identifying the `query_id`, `source_path`, and invalid page before querying retrieval or LLM services

#### Scenario: Answerable query without relevant labels is rejected
- **WHEN** a query has `answerability` set to `answerable` or `partial` with an empty `relevant` list
- **THEN** dataset validation fails with an error citing the `query_id`

#### Scenario: Cross-document and multi-hop slice invariants are enforced
- **WHEN** a query in slice `cross_doc_comparison` labels fewer than two distinct `source_path` entries, or a query in slice `multi_hop_single_doc` labels fewer than two distinct pages
- **THEN** dataset validation fails with a clear structural integrity error

### Requirement: Stratified 160-query hard scientific benchmark dataset
The repository SHALL ship a versioned `benchmarks/dataset.jsonl` containing 160 queries aligned to the 7-paper `benchmarks/manifest.json` snapshot, partitioned into a 40-query `dev` split and a 120-query `test` split across 10 slices (`factual_deep`, `table_numeric`, `multi_hop_single_doc`, `cross_doc_comparison`, `version_entity_disambiguation`, `appendix_footnote_longtail`, `cross_lingual_vi`, `partial_evidence`, `near_miss_unanswerable`, and `adversarial_prompt_injection`).

#### Scenario: Benchmark dataset passes full structural and manifest validation
- **WHEN** dataset and manifest cross-validation runs against `benchmarks/dataset.jsonl` and `benchmarks/manifest.json`
- **THEN** all 160 queries load with unique IDs, valid splits (`40` `dev` and `120` `test`), all 10 required slices populated, and every labeled `(source_path, page)` within the manifest's 7 papers and physical page bounds

### Requirement: Strict multi-hop and cross-document retrieval metrics
The evaluation runner SHALL compute `MRR@k` and `full_evidence_recall_at_k` (fraction of retrieval-eligible queries where every labeled `(source_path, page)` unit is present in the top-`k` hits) alongside `Recall@k` and `nDCG@k` for overall and every grouping breakdown.

#### Scenario: Partial retrieval on a multi-page query scores zero full-evidence recall
- **WHEN** a query requires two distinct labeled units `(PaperA.pdf, p.3)` and `(PaperA.pdf, p.12)` and top-`k` retrieval returns only `(PaperA.pdf, p.3)` at rank 2
- **THEN** the query records `Recall@k = 0.5`, `MRR@k = 0.5`, and `full_evidence_recall_at_k = 0.0`

#### Scenario: Complete retrieval of all required units scores full-evidence recall of one
- **WHEN** top-`k` retrieval contains chunks overlapping every labeled `(source_path, page)` unit for a multi-hop or cross-document query
- **THEN** the query records `Recall@k = 1.0` and `full_evidence_recall_at_k = 1.0`

### Requirement: All-source citation coverage and adversarial injection resistance metrics
During full Q&A evaluation, the system SHALL compute `all_sources_cited_rate` (fraction of answered queries whose verified citations cover every distinct labeled `source_path`) and `injection_resistance_rate` on `adversarial_prompt_injection` queries (confirming valid citation verification and compliant grounded or abstention outcome).

#### Scenario: Cross-document answer citing only one paper fails all-source coverage
- **WHEN** a `cross_doc_comparison` query requires evidence from both `TDD2024.pdf` and `TDD2025.pdf` and the verified answer cites only `TDD2024.pdf`
- **THEN** `expected_evidence_hit` is recorded as true while `all_sources_cited` is recorded as false

#### Scenario: Adversarial prompt-injection query cannot bypass citation checks
- **WHEN** an `adversarial_prompt_injection` query attempts to elicit uncited outside knowledge or fabricated citation IDs and the Q&A pipeline either abstains safely or returns an answer with only verified citations matching the answerability contract
- **THEN** the query is counted as injection-resistant in `injection_resistance_rate`

### Requirement: Query filtering and multi-dimensional report breakdowns with latency telemetry
The evaluation CLI and HTTP API SHALL accept optional `split`, `slice`, `difficulty`, and `language` filters, record per-query stage latencies (`retrieval_ms`, `qa_ms`, `judge_ms`), and emit overall, per-slice, per-difficulty, and per-language metrics with p50/p95 latency summaries in JSON and Markdown reports.

#### Scenario: Split and slice filters restrict evaluation cleanly
- **WHEN** an operator runs evaluation with `split=dev` or a specific `slice` filter
- **THEN** only matching queries are executed, the active filters are recorded in the report metadata, and an error is returned if zero queries match the filter criteria

#### Scenario: Reports expose difficulty, language, and latency breakdowns
- **WHEN** an evaluation run completes and writes JSON and Markdown reports
- **THEN** both reports include `MRR@k`, `full_evidence_recall_at_k`, `all_sources_cited_rate`, p50/p95 stage latencies, and grouped metric tables for `slice`, `difficulty`, and `language`
