# Proposal

## Why

The repository can already chunk local Markdown files, generate embeddings through an OpenAI-compatible endpoint, and store active passages and vectors in Docker OpenSearch (`rag ingest`, `rag show`), with `OpenSearchChunkStore.knn_search` implemented at the persistence layer. However, there is no user-facing query or question-answering entry point yet: an operator cannot run semantic search or enter prompts in the terminal to receive source-grounded answers.

## What Changes

- Add a scoped semantic retrieval service and CLI command (`rag search "<query>"`) that establishes the target corpus from SQLite metadata, embeds the query via `OpenAICompatibleEmbedder`, validates compatibility with the indexed embedding model/dimension, and runs `OpenSearchChunkStore.knn_search` over current chunks (`is_current = true`) while preserving source, revision, heading path, and line-range lineage.
- Add an OpenAI-compatible chat-completions LLM client (`/v1/chat/completions`) configured independently via `RAG_LLM_BASE_URL`, `RAG_LLM_API_KEY`, `RAG_LLM_MODEL`, and `RAG_LLM_TIMEOUT` (with optional fallback to `RAG_EMBEDDING_BASE_URL` / `RAG_EMBEDDING_API_KEY` when the embedding and LLM services share a Kaggle/ngrok proxy).
- Add grounded question-answering orchestration that treats retrieved passages as untrusted context, instructs the LLM to answer strictly from retrieved evidence with structured chunk citations, validates every citation against the retrieved candidate set and active corpus scope, and distinguishes supported answers, explicit `no-answer` outcomes (missing/insufficient/invalidated citations), and dependency/configuration errors.
- Add terminal Q&A commands supporting both one-shot execution (`rag ask "<prompt>"`) and an interactive prompt loop (`rag ask` without a positional prompt, plus `rag chat` alias) with clean exit commands and error isolation.
- **Out of scope:** Multi-turn conversation memory across prompts, hybrid/BM25 reranking, web UI or HTTP server, multi-user ACL/RBAC enforcement, and live automated CI tests against Kaggle/ngrok (covered via unit/mocked HTTP tests locally and manual/operator smoke tests when Kaggle is online).

## Capabilities

### New Capabilities

- `vector-retrieval`: Establish corpus scope, embed search queries consistently with the indexed model, retrieve ranked current passages via OpenSearch kNN search, and expose `rag search` with full source lineage.
- `grounded-question-answering`: Answer user prompts in the terminal (one-shot and interactive loop) from retrieved passages using an OpenAI-compatible LLM, validating citations against retrieved evidence and reporting explicit no-answer or operational failure outcomes.

### Modified Capabilities

None. No published specs exist under `openspec/specs/` yet (`local-markdown-chunking` and `opensearch-chunk-embedding` remain unarchived).

## Impact

- **Code modules (`src/rag/`):** Updates `config.py` (`LLMConfig`), `cli.py` (`search`, `ask`, `chat` subcommands and interactive loop), and adds retrieval, LLM client, and grounded Q&A modules (e.g., `retrieval.py`, `llm.py`, `qa.py`).
- **Configuration & docs:** Updates `.env.example` and `README.md` with `RAG_LLM_*` environment variables and terminal usage examples.
- **Tests (`tests/`):** Adds unit and CLI tests with in-memory fakes / `httpx.MockTransport` so full verification passes while Kaggle is offline, plus optional live integration checks against Docker OpenSearch.
- **External data boundary:** Sends user prompts and top-k retrieved passage text from the selected synthetic/authorized corpus to the configured `RAG_LLM_BASE_URL` endpoint.

## Approval and assumptions

- **Confirmed by the user on 2026-11-16 (chat):**
  - The operator already verified live embedding ingestion; Kaggle is currently turned off, so offline verification relies on mocked HTTP transports until the operator runs a live smoke test.
  - Support both one-shot terminal prompts (`rag ask "<prompt>"`) and an interactive terminal prompt loop (`rag ask` / `rag chat`).
  - Configure the LLM via OpenAI-compatible `/v1/chat/completions` using `RAG_LLM_BASE_URL`, `RAG_LLM_API_KEY`, and `RAG_LLM_MODEL` (allowing shared Kaggle/ngrok URL/key fallback when desired).
  - Include both `rag search` (kNN retrieval) and `rag ask` with verified source citations (document, revision, line range) and explicit `no-answer` when evidence is insufficient.
- **Assumptions requiring confirmation / TBD:**
  - `RAG_LLM_MODEL` exact model ID/revision on Kaggle is `TBD` (configured via `.env` / `--llm-model` at runtime; default placeholder documented in `.env.example`).
  - Single-turn grounded Q&A per prompt (each interactive prompt retrieves fresh evidence without sending prior chat history to the LLM, keeping context bounded and citations unambiguous).
  - Default corpus resolution when `--root` / `--corpus` is omitted: auto-select if SQLite contains exactly one active corpus, or require `--root` when multiple corpora exist (matching `rag show` disambiguation semantics).
  - **Implementation approval:** Pending user review of this change before running `openspec-apply-change`.
