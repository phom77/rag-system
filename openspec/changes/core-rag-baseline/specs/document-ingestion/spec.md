# Spec Delta

## Purpose

Let an operator bring a document into the approved corpus and make its indexed text traceable to the submitted revision.

## ADDED Requirements

### Requirement: Document submission
The system SHALL accept supported files through the approved entry point and report an actionable rejection for invalid, unsupported, or unreadable input.

#### Scenario: Supported file is submitted
- **WHEN** the operator submits a supported file within the configured limits
- **THEN** the system accepts it for ingestion in the configured corpus

#### Scenario: File cannot be accepted
- **WHEN** the submitted file is invalid, unsupported, exceeds the configured limits, or has no readable text
- **THEN** the operator receives the reason and no passages from the file become searchable

### Requirement: Ingestion outcome
The system SHALL make passages retrievable only after successful ingestion and report the outcome to the operator.

#### Scenario: Ingestion completes
- **WHEN** a valid document is processed and its passages are successfully indexed
- **THEN** the system reports that the document is searchable
- **AND** its published passages can be found through retrieval

#### Scenario: Indexing fails partway
- **WHEN** ingestion fails before publication completes
- **THEN** the system reports a failure
- **AND** partial results from the failed ingestion do not appear in retrieval

### Requirement: Traceable passages
The system SHALL associate each published passage with a stable document identifier, a revision identifier, and a location in that revision. A repeat submission of an already indexed document revision SHALL avoid duplicate searchable passages for that revision.

#### Scenario: Passage is returned for use as evidence
- **WHEN** retrieval returns a passage from an indexed document
- **THEN** its source document, revision, and location can be resolved

#### Scenario: The same revision is replayed
- **WHEN** the same document revision is submitted again to the same corpus
- **THEN** the existing revision remains searchable without duplicated passages
