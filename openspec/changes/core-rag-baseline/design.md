# Design

## Context

The repository has no application, test runner, or chosen stack. This design proposes a single-operator baseline with an isolated corpus. It uses the [ingestion spec](specs/document-ingestion/spec.md) and [question-answering spec](specs/grounded-question-answering/spec.md) as behavior contracts after approval. See the [proposal](proposal.md) for scope and approval status.

## Goals / Non-Goals

- **Goals** — Define a repeatable file-to-answer path, retain passage lineage, enforce the corpus boundary, and make each stage verifiable through the approved entry point or its integration boundary.
- **Non-goals** — External connector APIs, background synchronization, user-facing document replacement or deletion, multi-user authorization, and production infrastructure. A fixture-only second corpus may be used to verify isolation.

## Decisions

The operator will host both model services on Kaggle and expose their inference APIs through ngrok. Other recommendations below are provisional. Checkpoint 0 in [tasks](tasks.md) records the approved selections before scaffolding, installation, data access, or model calls.

| Decision | Starting point and alternatives | What remains to confirm |
| --- | --- | --- |
| Entry point and file format | Propose a local CLI and UTF-8 `.txt` for the first run. A thin upload and question UI remains an option if visual interaction is required. | Entry point, supported limits, and representative files. |
| Application runtime, access, and storage | Prefer one local RAG process and a dedicated, resettable corpus and index. Compare local storage with a dedicated index service if requirements justify one. The trusted application runtime selects the corpus before contacting model services. | Stack, run environment, persistence, access boundary, and cleanup. |
| Retrieval | Embed passages at ingestion and questions at retrieval using a compatible embedding model revision and output dimension. Rank by vector similarity inside the authorized corpus. Consider a lexical comparison only if needed to evaluate the baseline. | Embedding model and revision, dimension, similarity, index, and k. |
| Model hosting and transport | Connect to operator-managed embedding and LLM services on Kaggle over authenticated ngrok HTTPS routes. Configure the routes independently so they can share a base URL or use separate URLs. | Exact model IDs and revisions, request and response contracts, endpoint paths, authentication, and service limits. Qwen3-4B and Qwen3-Embedding-0.6B are candidates from the discussion. |

### Data flow

1. Submit a file to the authorized corpus. Validate the configured format and limits, extract text, and split it into passages. Track the source, document ID, revision, and passage location.
2. Send only authorized passage text to the embedding service. Validate the vectors and record the model revision and dimensions with the index. Stage passages until indexing succeeds. A replay uses stable revision identity. Failed or partial ingestion stays out of retrieval.
3. Resolve the allowed corpus before embedding the question. Validate compatibility with the index before vector ranking. Assign citation references to the selected evidence. Send only the question and selected passages to the LLM as untrusted input, with document-driven actions disabled.
4. Validate returned citation references against the selected evidence and allowed corpus. Resolve each reference to the indexed revision and location. Withhold unsupported claims under the answer policy. Use fixture-based review to check that cited content supports each material claim as well as checking reference validity.
5. Surface answer, insufficient evidence, or operational failure distinctly. Keep source text and credentials out of routine logs. Capture only the evidence needed to reproduce verification.

### Remote inference boundary

- The operator starts the Kaggle runtime and ngrok tunnel. The RAG application keeps the corpus index and source lineage and consumes the two inference APIs. Use a synthetic corpus for remote verification.
- Keep endpoint URLs and authentication configurable at runtime. Verify TLS and require authentication on both routes. Supply credentials through the approved secret mechanism. Keep credentials and inference payloads out of version control, normal logs, and diagnostic reports.
- Set bounded request timeouts. If the tunnel stops or its address changes, report a dependency error and let the operator replace the configured URL. Treat authentication failures, malformed responses, and incompatible vectors as failures. Keep the app and tunnel configured to avoid request and response body capture during normal verification. [ngrok HTTP endpoints](https://ngrok.com/docs/gateway/endpoints/http#authentication) · [Traffic Inspector](https://ngrok.com/docs/gateway/endpoints/http#traffic-inspector)

### Verification approach

Use a versioned fixture manifest with document revisions, question and relevance labels, expected supporting locations, and answerability. Include distractors, conflicting or partial evidence, a document containing embedded instructions, and a fixture outside the allowed corpus. Verify both actual inference routes using synthetic inputs before relying on them for the end-to-end check. Record model revisions, vector dimensions, Recall@k, and nDCG@k with the selected k and label rules. Score answer correctness, groundedness, citation validity, and abstention on the agreed cases. Release targets and production SLOs remain outside this change. See the [evaluation plan](../../../docs/rag/evaluation-plan.md).

## Risks / Trade-offs

| Risk | Mitigation |
| --- | --- |
| A repeated or interrupted ingest exposes duplicate or partial passages | Use stable revision identity, verify publication visibility, and exercise replay and forced indexing failure. |
| A highly relevant passage crosses the corpus boundary | Establish access before retrieval and assert candidate and generation-context isolation with an out-of-scope fixture. |
| A plausible response cites fabricated or irrelevant evidence | Validate reference membership and resolution, then assess claim support with labeled questions. Preserve the no-answer outcome. |
| The Kaggle session stops or the ngrok endpoint becomes unreachable | Keep URLs configurable, verify bounded failure behavior, and rerun the inference smoke checks after the operator restores connectivity. |
| The embedding model or dimensions change | Reject queries incompatible with the current index. Rebuild the isolated index for an approved model revision or dimension change. |
| Changes to retrieval settings make comparison misleading | Record corpus version, queries, access scope, k, and retrieval and generation settings with the results. |

## Migration Plan

This change starts with an empty development corpus. A failed baseline run can discard the dedicated test index and regenerate it from the approved fixtures. Keep cleanup scoped to that corpus and preserve any unrelated data. Verify a reset and rerun using the same fixture revision.
