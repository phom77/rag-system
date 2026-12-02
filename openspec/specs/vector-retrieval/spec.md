# vector-retrieval Specification

## Purpose
Establish corpus scope, embed search queries consistently with the indexed embedding model, and retrieve ranked current passages from OpenSearch with complete source lineage.

## Requirements

### Requirement: Corpus scope resolution before retrieval
The system SHALL resolve the authorized corpus from the metadata database before embedding a query or searching OpenSearch, and SHALL fail before inference or retrieval if no active corpus matches or multiple corpora are ambiguous.

#### Scenario: Single active corpus is selected automatically
- **WHEN** the metadata database contains one active corpus and the operator runs a search without specifying a corpus root
- **THEN** the system resolves that corpus as the search scope and excludes passages belonging to any other corpus

#### Scenario: Multiple corpora require explicit selection
- **WHEN** the metadata database contains multiple corpora and the operator runs a search without specifying a corpus root
- **THEN** the system stops with a usage error before calling the embedding endpoint or querying OpenSearch

#### Scenario: Unknown corpus or missing database fails before retrieval
- **WHEN** the specified database does not exist or the requested corpus root is not registered
- **THEN** the system exits with an error without calling the embedding endpoint or returning passages

### Requirement: Query embedding compatibility
The system SHALL embed the search query with the configured embedding model and verify that the resulting vector dimension matches the target vector field in OpenSearch before ranking candidates.

#### Scenario: Empty or whitespace-only query is rejected
- **WHEN** the operator submits an empty or whitespace-only query string
- **THEN** the system rejects the input with a usage error without calling the embedding endpoint

#### Scenario: Vector field mismatch fails explicitly
- **WHEN** the configured embedding model or vector dimension does not match any active indexed vector field for the corpus
- **THEN** the system reports a compatibility error instead of returning unranked or mismatched results

#### Scenario: Embedding service failure stops retrieval cleanly
- **WHEN** the embedding endpoint is unconfigured, unreachable, or returns an HTTP or payload error
- **THEN** the system reports a dependency error without leaking credentials and returns no stale results

### Requirement: Ranked kNN retrieval with lineage
The system SHALL retrieve up to `k` current (`is_current = true`) passages ranked by vector similarity within the resolved corpus and preserve document, revision, line range, character range, heading path, and score metadata.

#### Scenario: Top-k current passages are returned with lineage
- **WHEN** the operator runs `rag search "<query>" --k 3` against an indexed corpus
- **THEN** the system returns at most 3 current passages ordered by descending similarity score, showing each hit's `source_path`, `revision_id`, line range, heading path, and text excerpt

#### Scenario: Retired or removed revisions are excluded
- **WHEN** a document has older retired revisions or was marked removed during ingestion
- **THEN** `rag search` excludes non-current passages from the returned results

#### Scenario: No current chunks exist in scope
- **WHEN** the resolved corpus has zero current indexed chunks for the active embedding model
- **THEN** `rag search` reports that no matching passages were found in the corpus without raising an internal crash
