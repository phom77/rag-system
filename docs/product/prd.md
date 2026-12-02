# PRD

Current release: **single-operator local RAG workbench** (CLI, FastAPI REST API, and Next.js Web UI). Multi-user access control, external cloud/DMS connectors, and production deployment remain deferred (`UNDECIDED`).

| Field | Status |
| --- | --- |
| Problem and supporting evidence | Local multi-format document search and grounded Q&A with verifiable source/page/line citations and explicit abstention. |
| Users, tasks, and context | Single operator ingesting local directories or uploading files, inspecting chunks, searching, asking grounded questions, and running benchmarks. |
| Current workflow and pain points | Pure dense kNN struggles on cross-document comparison and version/entity disambiguation (`benchmarks/reports/`). |
| Useful outcomes and how to measure them | Grounded answers with verified citations, accurate abstention on unanswerable queries, and `Recall@k` / `nDCG@k` / `MRR@k` / `FullRecall@k` on `papers-7-hard-v1`. |
| Initial release scope and non-goals | **In scope:** local CLI, FastAPI API, Next.js Web UI, OpenSearch + SQLite + Docling Serve, evaluation harness. **Deferred (`UNDECIDED`):** multi-tenancy, auth/ACLs, cloud connectors, streaming chat history. |
| Interaction and output formats | CLI (`rag`), REST JSON (`/api/v1/*`), and Web UI (`/chat`, `/knowledge`, `/chunks`, `/search`, `/eval`). |
| Corpus, owners, and usage rights | Operator-supplied local corpora and the versioned 7-paper `papers-7-hard-v1` benchmark (`benchmarks/manifest.json`). |
| Access, tenancy, and personal data requirements | Single-operator local scope only; multi-user ACLs, tenancy, and personal-data handling are `UNDECIDED`. |
| Decision owner, source, and confirmation date | Repository owner via archived OpenSpec changes in `openspec/changes/archive/` and `openspec/specs/`. |

Record the source and evidence for each requirement. Give each assumption a verification method. Link [journeys](user-journeys.md), [acceptance criteria](acceptance-criteria.md), and [quality attributes](quality-attributes.md) as evidence becomes available.
