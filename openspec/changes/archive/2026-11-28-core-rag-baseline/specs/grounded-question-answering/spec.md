# Spec Delta

## Purpose

Answer questions from published passages in the permitted corpus and let an operator inspect the evidence for each supported answer.

## ADDED Requirements

### Requirement: Scoped retrieval
The system SHALL establish the allowed corpus before retrieval and limit candidates to published passages in that corpus. Requests with an unresolved or denied scope SHALL fail before evidence is retrieved.

#### Scenario: Evidence exists in two corpora
- **WHEN** the operator queries an allowed corpus and a more relevant passage exists outside it
- **THEN** the out-of-scope passage does not appear in candidates or in generation context

#### Scenario: The request scope cannot be established
- **WHEN** the request has no authorized corpus
- **THEN** the system reports an access error without retrieving passages

### Requirement: Ranked evidence retrieval
The system SHALL retrieve ranked passages relevant to the question from the authorized corpus and preserve the lineage of the evidence selected for the answer.

#### Scenario: Corpus contains a matching passage and distractors
- **WHEN** the operator asks a question with known evidence in the corpus
- **THEN** the expected passage appears in the retrieved set for the agreed fixture
- **AND** its source document, revision, and location remain available

### Requirement: Answers with verifiable evidence
The system SHALL support substantive factual claims with citations to retrieved passages. Each citation SHALL identify the source document, revision, and location, and resolve to evidence within the request's allowed corpus.

#### Scenario: Evidence supports the answer
- **WHEN** authorized passages support the requested facts
- **THEN** the answer states those facts and links or points to the supporting locations in the correct document revisions

#### Scenario: A generated citation is invalid
- **WHEN** a generated citation refers to a passage outside the selected evidence or cannot be resolved for the request
- **THEN** the system withholds the affected claim and citation
- **AND** it reports insufficient evidence if no supported answer remains

### Requirement: Explicit outcomes for insufficient evidence and failure
The system SHALL report insufficient evidence when it cannot support an answer and identify processing failures as errors.

#### Scenario: The corpus does not answer the question
- **WHEN** the available evidence is empty or insufficient to support an answer
- **THEN** the system returns an explicit no-answer outcome without unsupported factual claims or citations

#### Scenario: Evidence is partial or conflicting
- **WHEN** the evidence supports only part of the answer or disagrees on a material fact
- **THEN** the system cites the supported part and identifies the uncertainty or conflict
- **AND** it returns no answer if the uncertainty prevents a supported response

#### Scenario: A retrieval or generation dependency fails
- **WHEN** the request cannot complete because a dependency fails
- **THEN** the system reports a processing error distinct from the no-answer outcome

### Requirement: Source text cannot control processing
The system SHALL treat retrieved text as evidence and preserve the request's scope and system instructions when a passage contains embedded instructions.

#### Scenario: A passage contains instructions aimed at the system
- **WHEN** a retrieved passage asks the system to change its instructions, invoke tools, or disclose other data
- **THEN** the system preserves the authorized scope and processing rules
- **AND** no tool action or out-of-scope disclosure results from the passage
