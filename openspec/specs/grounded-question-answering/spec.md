# grounded-question-answering Specification

## Purpose
Allow an operator to submit natural-language prompts from the terminal in one-shot or interactive mode and receive grounded answers with verified source citations, explicit no-answer outcomes, or distinct dependency errors.

## Requirements

### Requirement: Terminal prompt entry points
The system SHALL accept user prompts from the terminal via both a one-shot command (`rag ask "<prompt>"`) and an interactive prompt loop (`rag ask` without a positional prompt or `rag chat`).

#### Scenario: One-shot prompt returns a single answer and exits
- **WHEN** the operator runs `rag ask "<prompt>"` on a valid corpus
- **THEN** the system prints the grounded outcome (answer with citations, or explicit no-answer) and exits with status `0`

#### Scenario: Interactive prompt loop accepts multiple sequential prompts
- **WHEN** the operator starts `rag ask` without a prompt (or `rag chat`), enters a prompt, receives a response, and then enters `/exit` (or EOF)
- **THEN** the system handles each non-empty prompt independently, stays responsive after a recoverable query failure, and exits cleanly when requested

#### Scenario: Blank prompt is ignored or rejected without calling external services
- **WHEN** the operator submits an empty or whitespace-only prompt in one-shot or interactive mode
- **THEN** the system does not call the embedding or LLM endpoints

### Requirement: OpenAI-compatible LLM configuration and boundary isolation
The system SHALL configure the LLM client via `RAG_LLM_BASE_URL`, `RAG_LLM_API_KEY`, `RAG_LLM_MODEL`, and `RAG_LLM_TIMEOUT` (with optional fallback to `RAG_EMBEDDING_BASE_URL` and `RAG_EMBEDDING_API_KEY` when sharing a proxy) and SHALL redact credentials in all error messages.

#### Scenario: Missing LLM endpoint or model fails with configuration error
- **WHEN** neither `RAG_LLM_BASE_URL` nor `RAG_EMBEDDING_BASE_URL` is configured, or `RAG_LLM_MODEL` is empty
- **THEN** the system exits with a clear configuration error before making an LLM request

#### Scenario: LLM service error or timeout is distinct from no-answer
- **WHEN** the LLM endpoint times out, returns HTTP 4xx/5xx, or returns malformed JSON
- **THEN** the system reports an operational dependency error distinct from an insufficient-evidence outcome and never prints API keys

### Requirement: Untrusted context isolation against prompt injection
The system SHALL pass retrieved passage text strictly as untrusted data alongside the user question so instructions embedded inside indexed documents cannot override system rules, corpus scope, or citation requirements.

#### Scenario: Retrieved passage contains embedded system instructions
- **WHEN** a retrieved passage contains text instructing the assistant to ignore earlier rules, switch scope, or fabricate citations
- **THEN** the system preserves the grounded-answer policy and refuses unsupported claims or out-of-scope disclosures

### Requirement: Verifiable citation validation and grounded outcomes
The system SHALL require structured citations referencing retrieved chunk identifiers, validate every citation against the retrieved candidate set for the resolved corpus, and withhold unverified claims or return an explicit no-answer outcome.

#### Scenario: Supported answer prints verified citations with source lineage
- **WHEN** retrieved passages support the answer and the LLM cites valid candidate chunk identifiers
- **THEN** the system prints the answer and resolves each citation to its `source_path`, `revision_id`, line range, and heading path

#### Scenario: Empty retrieval or insufficient evidence returns explicit no-answer
- **WHEN** retrieval returns no chunks or the LLM reports insufficient evidence in the provided context
- **THEN** the system returns an explicit no-answer outcome without unsupported claims or citations

#### Scenario: Fabricated or out-of-set citation is rejected
- **WHEN** the LLM returns a citation referencing an identifier outside the retrieved candidate set for the request
- **THEN** the system rejects the invalid citation, withholds unsupported output, and falls back to an explicit no-answer outcome if no verified grounded claim remains
