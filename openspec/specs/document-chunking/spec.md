# document-chunking Specification

## Purpose
Turn a local folder of Markdown documents into normalized, traceable passages that later stages such as embedding and retrieval can consume.

## Requirements

### Requirement: Local source discovery
The system SHALL scan a given directory recursively and select regular files whose extension is `.md` or `.markdown`, case-insensitive. It SHALL skip hidden files and directories and symbolic links, and process files in a deterministic order.

#### Scenario: Nested Markdown files are found
- **WHEN** the operator runs ingestion on a directory containing Markdown files at several depths and files of other types
- **THEN** every Markdown file is processed and no other file is processed

#### Scenario: Hidden entries and symbolic links are skipped
- **WHEN** the directory contains a hidden directory with Markdown files and a symbolic link to a Markdown file
- **THEN** neither is processed and the symbolic link is reported as skipped

#### Scenario: Directory is missing
- **WHEN** the given path does not exist or is not a directory
- **THEN** the command exits with a usage error and writes nothing to storage

### Requirement: Input validation
The system SHALL reject a file that exceeds the configured size limit, is not valid UTF-8, or contains no non-whitespace text after normalization, and SHALL report the reason for each rejected file.

#### Scenario: Invalid file is rejected
- **WHEN** a file is oversized, has invalid UTF-8 bytes, or is empty or whitespace-only
- **THEN** that file is reported as rejected with its reason and none of its passages are stored

#### Scenario: One bad file does not stop the run
- **WHEN** a directory contains both valid files and a rejected file
- **THEN** the valid files are processed and stored
- **AND** the command exits with a non-zero status that indicates partial failure

### Requirement: Text normalization
The system SHALL normalize accepted text to Unicode NFC, convert line endings to LF, remove a leading byte order mark, and remove control characters other than tab and line feed before computing revisions and passages.

#### Scenario: Equivalent Vietnamese encodings match
- **WHEN** two files contain the same Vietnamese text, one with precomposed and one with decomposed diacritics
- **THEN** both produce the same normalized text and the same revision identifier

#### Scenario: Line endings do not create a new revision
- **WHEN** a file is re-saved with CRLF line endings and no other change
- **THEN** the revision identifier stays the same

### Requirement: Structure-aware passage splitting
The system SHALL split normalized text into passages no longer than the configured maximum size, prefer Markdown heading, paragraph, line, and word boundaries in that order, and apply the configured overlap between consecutive passages.

#### Scenario: Long document is split
- **WHEN** a document longer than the maximum passage size is processed
- **THEN** it yields several passages, each within the maximum size, in source order

#### Scenario: Short document stays whole
- **WHEN** a document shorter than the maximum passage size is processed
- **THEN** it yields exactly one passage containing its full normalized text

### Requirement: Passage lineage
The system SHALL store each passage with a stable passage identifier, its document identifier and source path, its revision identifier, its ordinal, its start and end character offsets and line numbers within the normalized revision text, the heading path in effect at its start, and the chunking configuration that produced it.

#### Scenario: Passage resolves to its source
- **WHEN** a stored passage from a multi-passage document is inspected
- **THEN** the stored revision text sliced at its character offsets equals the passage text
- **AND** its heading path matches the Markdown headings that enclose its start

### Requirement: Idempotent re-ingestion
The system SHALL store each document revision and chunking configuration at most once, make the newest revision of each source current, and keep each file's changes atomic so a failed file leaves its previous state intact.

#### Scenario: Unchanged folder is re-ingested
- **WHEN** ingestion runs twice on the same folder with no changes
- **THEN** the second run reports every file as unchanged and the passage count does not change

#### Scenario: A file changes
- **WHEN** a file's content changes and ingestion runs again
- **THEN** the file is reported as updated and only passages of its new revision are current

#### Scenario: Processing fails partway through a file
- **WHEN** an error occurs while storing a file's passages
- **THEN** none of that attempt's passages are stored and the file's previous current revision is unchanged

### Requirement: Removed sources
The system SHALL mark a previously ingested source of the same corpus as removed when a complete scan no longer finds it, so that its passages are no longer current.

#### Scenario: A file is deleted from the folder
- **WHEN** a previously ingested file is deleted and ingestion runs again on the folder
- **THEN** the file is reported as removed and it has no current passages

### Requirement: Run report and inspection
The system SHALL print a run summary with counts per outcome and the total number of current passages, and SHALL allow the operator to list the current passages of a given source. Reports SHALL NOT print document text except in the explicit inspection command.

#### Scenario: Operator reviews a run
- **WHEN** an ingestion run finishes
- **THEN** the output lists the number of new, updated, unchanged, rejected, and removed files, each rejected path with its reason, and the passage total

#### Scenario: Operator inspects a document
- **WHEN** the operator requests the passages of an ingested source path
- **THEN** the system lists each current passage with its ordinal, offsets, line range, heading path, and text
