# Proposal

## Why

The repository is at the foundation stage. The product discussion prioritized proving that an operator can submit a document and get a trustworthy, source-backed answer before connecting external storage or a DMS.

## What Changes

- Accept a document through one operator-facing entry point, report ingestion outcome, and make successfully indexed passages available to the question-answering flow.
- Retrieve evidence within the allowed corpus using embeddings and answer from that evidence with resolvable source references. Return an explicit no-answer outcome when evidence is insufficient and a separate error when processing fails.
- Connect the RAG application to operator-managed embedding and LLM services hosted on Kaggle and reached through ngrok. The operator provisions and starts those services.
- Record a reproducible baseline for retrieval and answer quality using a small, versioned, authorized corpus.
- Defer cloud or DMS connectors, synchronization, user-facing replacement and deletion, project ACLs, multi-user deployment, and production operations to separate changes. The verification corpus is disposable and can be reset through the approved development workflow.

## Capabilities

### New Capabilities

- `document-ingestion`: Accept files, report ingestion status, and publish passages with source, revision, and location.
- `grounded-question-answering`: Retrieve authorized evidence, answer with verifiable citations, and report insufficient evidence or operational failure.

### Modified Capabilities

## Impact

- Introduces the first ingestion and question-answering entry point and the supporting corpus index, source metadata, and evaluation fixtures.
- Sends authorized passages and queries to the embedding service and sends the question and selected evidence to the LLM service. Use synthetic fixtures for the remote baseline. Any broader data transfer requires separate approval.
- The repository currently has no published OpenSpec capabilities. This change adds two.

## Approval and assumptions

- **Confirmed direction** — The user requested an OpenSpec plan for the core RAG flow first, broken into small tasks with checkpoints, for review before implementation.
- **Confirmed model hosting** — In the 2026-11-11 plan review, the user chose to host both the embedding model and the LLM on Kaggle and expose their inference APIs through ngrok.
- **Proposed scope** — One operator, one isolated corpus, manual submission, and one entry point for submission and questioning. Use synthetic or otherwise explicitly authorized inputs. This scope and the behaviors in the delta specs are a draft for review.
- **UNDECIDED** — Entry point, first file format and limits, application runtime and stack, persistence and access boundary, vector index and ranking settings, exact model IDs and revisions, inference API contracts, authentication method, and spending. Resolve the applicable choices at the pre-implementation checkpoint in [tasks](tasks.md).
- **TBD** — Representative questions, corpus snapshot, and measured baseline. Production thresholds and SLOs are outside this change.
- **Implementation approval** — Pending. Record the approver, date, plan revision, selected options, and authorized side effects before implementation.

Evidence from the repository is recorded in the [PRD](../../../docs/product/prd.md), [engineering overview](../../../docs/engineering/overview.md), and [RAG evaluation plan](../../../docs/rag/evaluation-plan.md).
