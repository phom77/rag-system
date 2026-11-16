# Tasks

Implement against [vector-retrieval spec](specs/vector-retrieval/spec.md), [grounded-question-answering spec](specs/grounded-question-answering/spec.md), and [design](design.md). Pause and confirm with the user if implementation requires a new external dependency, changes to the SQLite schema, or a non-OpenAI-compatible LLM protocol.

## 1. Configuration & corpus scope resolution

- [x] 1.1 Add `LLMConfig` (`RAG_LLM_BASE_URL` with fallback to `RAG_EMBEDDING_BASE_URL`, `RAG_LLM_API_KEY`, `RAG_LLM_MODEL`, `RAG_LLM_TIMEOUT`, `RAG_LLM_TEMPERATURE`, `RAG_LLM_MAX_TOKENS`) in `src/rag/config.py` and document the variables in `.env.example`. Verify with unit tests in `tests/test_config.py` (or `tests/test_llm.py`) covering explicit LLM settings, fallback to embedding URL/key, missing URL/model rejection, and secret redaction in `repr`/errors.
- [x] 1.2 Add corpus scope resolution and active embedding model lookup in `src/rag/storage.py` (`resolve_corpus`, `corpus_embedding_models`). Verify with unit tests in `tests/test_storage.py` covering single-corpus auto-selection, multi-corpus disambiguation failure, unknown `--root`, and removed/unembedded corpora.

## 2. Scoped vector retrieval (`rag search`)

- [x] 2.1 Implement `src/rag/retrieval.py` (`RetrievalHit`, `RetrievalResult`, `retrieve_chunks`) to resolve corpus scope, validate non-empty queries and `k >= 1`, verify embedding model/OpenSearch vector field compatibility, execute `OpenSearchChunkStore.knn_search`, and preserve chunk lineage (`source_path`, `revision_id`, line/char ranges, `heading_path`, `score`). Verify with unit tests in `tests/test_retrieval.py` using fake OpenSearch + `httpx.MockTransport` embedder covering ranked hits, corpus isolation, model mismatch, empty results, and embedder failures.
- [x] 2.2 Wire `rag search "<query>"` in `src/rag/cli.py` and document usage in `README.md`. Verify with CLI tests in `tests/test_cli.py` covering ranked hit output with lineage, ambiguous/missing corpus errors, and `rag search` against live Docker OpenSearch when `RAG_RUN_OPENSEARCH_IT=1`.

## 3. OpenAI-compatible LLM client & grounded Q&A

- [x] 3.1 Implement `OpenAICompatibleLLM` (`POST /chat/completions`) in `src/rag/llm.py` with bounded timeouts, `ngrok-skip-browser-warning` header, response validation, and credential-redacted `LLMError` handling. Verify with unit tests in `tests/test_llm.py` using `httpx.MockTransport` covering valid completions, HTTP 4xx/5xx, timeout, and malformed JSON.
- [x] 3.2 Implement `src/rag/qa.py` (`answer_question`, `QAResult`, `VerifiedCitation`) with untrusted `<evidence>` prompt framing, structured JSON response parsing, strict citation verification against the retrieved candidate set, and `no_answer` fallback for empty evidence, LLM abstention, or fabricated citations. Verify with unit tests in `tests/test_qa.py` covering supported answers, missing evidence, partial/invalid citations, and prompt-injection fixtures inside retrieved chunks.

## 4. Terminal Q&A entry points (`rag ask` & `rag chat`)

- [x] 4.1 Wire one-shot `rag ask "<prompt>"` and interactive prompt loop (`rag ask` without prompt and `rag chat` alias) in `src/rag/cli.py`, formatting grounded answers with verified citations, explicit `[No answer]` messages, distinct dependency exit codes, and clean `/exit` / EOF termination. Verify with CLI unit/subprocess tests in `tests/test_cli.py` covering one-shot answer, `no-answer`, dependency error exit status, interactive multi-prompt session recovery after an error, and blank prompt handling.
- [x] 4.2 Update `README.md` with `rag search`, `rag ask`, and `rag chat` examples and `.env` LLM configuration notes, then run `.venv/bin/pytest -v`, `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v` (with Docker OpenSearch running), and `openspec validate terminal-grounded-qa --strict`.

### Verification results (2026-11-16)

- `.venv/bin/pytest -v`: `67 passed, 1 skipped in 0.47s` (`PASS`, OpenSearch IT skipped unless `RAG_RUN_OPENSEARCH_IT=1`).
- `RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v`: `68 passed in 3.75s` (`PASS`, including live Docker OpenSearch `knn_search` + scoped `retrieve_chunks` against `opensearchproject/opensearch:3.8.0`).
- `.venv/bin/rag --help`: prints `ingest`, `show`, `search`, `ask`, `chat` (`PASS`).
- `openspec validate terminal-grounded-qa --strict`: `Change 'terminal-grounded-qa' is valid` (`PASS`).
- **Not yet run:** Live end-to-end `rag search` / `rag ask` against Kaggle/ngrok (Kaggle notebook is currently turned off by the operator).

## Workflow follow-up

- When the operator turns Kaggle back on, configure `RAG_LLM_BASE_URL`, `RAG_LLM_API_KEY`, and `RAG_LLM_MODEL` in `.env` and run a live smoke test of `rag search` and `rag ask` against the ingested synthetic corpus (`tests/fixtures/company_handbook` or `tests/fixtures/sample_corpus`).
- After independent review and approval, sync specs and archive `terminal-grounded-qa` (alongside `local-markdown-chunking` and `opensearch-chunk-embedding`) into `openspec/specs/`.
