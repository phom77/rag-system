# rag-evaluation Specification

## Purpose
Evaluate retrieval and grounded question-answering quality against a versioned, manifest-backed corpus of scientific paper PDFs with reproducible Recall@k, nDCG@k, citation validity, abstention, and optional judge metrics.

## Requirements

### Requirement: Versioned benchmark manifest and dataset validation
The system SHALL load and validate a benchmark manifest (`manifest.json`) and query dataset (`dataset.jsonl`) specifying corpus snapshot metadata, expected SHA-256 file hashes, query slices, answerability labels, and page-level relevance labels before executing evaluation.

#### Scenario: Valid manifest and dataset load cleanly
- **WHEN** the operator provides a valid `manifest.json` and `dataset.jsonl` containing `answerable` and `unanswerable` queries with `(source_path, pages, grade)` labels
- **THEN** the loader validates all required fields and prepares the evaluation items without mutating the corpus

#### Scenario: Malformed dataset or manifest mismatch fails explicitly
- **WHEN** `dataset.jsonl` contains duplicate `query_id` values, invalid `answerability` labels, or `--verify-manifest` detects missing files or SHA-256 mismatches
- **THEN** `rag eval` aborts with a clear usage/validation error before querying OpenSearch or calling inference endpoints

### Requirement: Deduplicated page-level retrieval evaluation
The system SHALL compute `Recall@k` and `nDCG@k` over distinct `(source_path, page_no)` relevance units (falling back to `source_path` when unpaged), excluding queries with zero relevant labels from the retrieval ranking denominator and reporting slice and overall denominators explicitly.

#### Scenario: Multiple chunks from the same relevant page are deduplicated
- **WHEN** top-k retrieval returns three chunks from the same labeled `(paper.pdf, page 2)` unit and one relevant `(paper.pdf, page 5)` unit is missed
- **THEN** `(paper.pdf, page 2)` is counted once in `Recall@k` and `nDCG@k`, preventing duplicate chunks from inflating scores above `1.0`

#### Scenario: Unanswerable queries do not distort retrieval ranking averages
- **WHEN** a dataset includes `unanswerable` queries with empty `relevant` labels alongside `answerable` queries
- **THEN** `Recall@k` and `nDCG@k` average only over queries with at least one relevant unit and report the exact retrieval denominator

### Requirement: Grounded Q&A, citation, and abstention metrics
The system SHALL evaluate full Q&A runs by reporting verified citation validity, expected-evidence citation hit rate, `unanswerable` abstention accuracy, and `answerable` coverage / incorrect abstention rate, while supporting `--retrieval-only` to skip generation.

#### Scenario: Answerable and unanswerable outcomes are scored separately
- **WHEN** an `answerable` query returns a verified citation matching its labeled source/page and an `unanswerable` query returns `no_answer`
- **THEN** the report records `100%` answerable coverage, `100%` abstention accuracy, and valid verified citations

#### Scenario: Retrieval-only mode skips LLM calls and marks Q&A metrics unmeasured
- **WHEN** the operator runs `rag eval --retrieval-only`
- **THEN** the system computes `Recall@k` and `nDCG@k`, makes zero LLM calls, and marks Q&A metrics as `NOT MEASURED` in the report

### Requirement: Optional LLM-as-judge groundedness and answer quality scoring
The system SHALL support an optional `--judge` mode using an OpenAI-compatible LLM with a recorded model ID and structured rubric (`supported`, `unsupported`, `contradicted`, `useful`), and SHALL mark groundedness and answer quality `NOT MEASURED` when `--judge` is omitted.

#### Scenario: Judge mode evaluates answered outputs against retrieved evidence
- **WHEN** the operator runs `rag eval --judge` and an answer is generated
- **THEN** the judge evaluates whether the answer is supported by its cited evidence and useful for the query, recording the judge model ID and rubric scores

#### Scenario: Default evaluation without judge omits judge calls cleanly
- **WHEN** the operator runs `rag eval` without `--judge`
- **THEN** no judge requests are sent and groundedness/answer-quality fields explicitly state `NOT MEASURED`

### Requirement: Reproducible JSON and Markdown evaluation reports
The system SHALL output a summary in the terminal and optionally write structured JSON (`--out-json`) and Markdown (`--out-md`) reports recording pipeline versions, corpus root, `k`, model IDs, slice breakdowns, denominators, unmeasured metrics, and per-query traces.

#### Scenario: JSON and Markdown reports capture full run metadata and per-slice metrics
- **WHEN** `rag eval --out-json report.json --out-md report.md` completes
- **THEN** both files exist and contain snapshot metadata, `config_id`, `embedding_model`, `llm_model`, overall and per-slice metrics, denominators, and per-query details
