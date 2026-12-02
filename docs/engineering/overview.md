# Engineering overview

The repository implements a single-operator local RAG system backed by published capability specifications in [openspec/specs/](../../openspec/specs/). Core boundaries follow the flow below:

- Ingest permitted local corpora (plain-text Markdown/TXT locally and PDF/Office/HTML/images via `docling-serve`), preserve source, revision, chunk config, and page/line lineage in SQLite (`data/rag.sqlite3`) and OpenSearch (`rag_chunks`).
- Scope dense kNN retrieval strictly to the selected `corpus_id` and `is_current: true` chunks; generate single-turn grounded JSON answers with strict citation validation and explicit `no_answer` abstention when evidence is missing or citations fail validation.
- Evaluate retrieval and grounded Q&A against the versioned `papers-7-hard-v1` benchmark (`benchmarks/dataset.jsonl`) with manifest SHA-256 verification and per-slice/per-difficulty/latency reporting.

## Architecture decisions

| Decision | Status | Current baseline / evidence needed |
| --- | --- | --- |
| Output and interaction surface | DECIDED | Single-operator CLI (`rag`), FastAPI REST API (`/api/v1/*`), and Next.js 15 Web UI (`/chat`, `/knowledge`, `/chunks`, `/search`, `/eval`). |
| Stack and runtime environment | DECIDED | Python 3.12+/3.13, FastAPI, SQLite v3, OpenSearch 3.8, `docling-serve` (pinned digest), Next.js 15 / React 19 / TypeScript, Docker Compose. |
| Module boundaries and topology | DECIDED | Local CLI/FastAPI process + OpenSearch container + Docling Serve container + Next.js frontend proxy. Multi-user topology is `UNDECIDED`. |
| ACLs, identity, and tenancy | UNDECIDED | Deferred for single-operator local use; requires permission matrix, identity source, and revocation lifecycle before multi-user deployment. |
| Storage, personal data, retention, and deletion | PARTIAL | Local SQLite + OpenSearch soft-deletion (`is_current=false`) + managed upload deletion; formal retention/purge deadlines and multi-user policy are `UNDECIDED`. |
| Retrieval and generation strategy | DECIDED (baseline) | Dense kNN (`faiss` HNSW cosine) + single-turn grounded JSON Q&A; hybrid lexical/kNN retrieval and reranking are `UNDECIDED` candidates. |
| Vendors and budget | DECIDED (dev) | OpenAI-compatible HTTP endpoints (e.g., Kaggle + ngrok proxy or local model servers); production hosting/budget is `UNDECIDED`. |
| Baselines, thresholds, and SLOs | PARTIAL | Baseline measured on `papers-7-hard-v1` (`benchmarks/reports/`); formal release gates and production SLOs are `TBD`. |

Compare options against established requirements. Options may include returning evidence directly or synthesizing answers, using lexical, semantic, or hybrid retrieval, and processing within one process or splitting components at justified boundaries. If proposing a chatbot, vector-only retrieval, agentic RAG, microservices, or event sourcing, document the evidence for that choice.

See the [ADR template](adr-template.md), [provider comparison](../rag/provider-comparison.md), and [threat model](../security/threat-model.md).
