# Proposal

## Why

Before connecting any embedding or LLM service, the operator needs a reliable way to turn a local folder of documents into traceable passages. Proving that step in isolation de-risks the ingestion half of [core-rag-baseline](../core-rag-baseline/proposal.md) and lets chunk quality be inspected before any model choice is made.

## What Changes

- Add a local command that scans one directory recursively, reads every Markdown file, and reports a per-file outcome (new, updated, unchanged, rejected, removed).
- Validate and normalize each file (strict UTF-8, Unicode NFC, consistent line endings) so mixed English and Vietnamese text has a single canonical form.
- Split each accepted document into passages along Markdown structure, with a configurable size and overlap.
- Store documents, revisions, passages, and run results in a local SQLite file. Each passage keeps its source path, revision, character and line range, heading path, and the chunking configuration that produced it.
- Make re-runs idempotent: an unchanged file produces no duplicate passages, a changed file produces a new current revision, and a file that disappeared from the folder stops being current.
- Add a command to inspect the stored passages of a document.
- **Out of scope:** embeddings, vector indexes, retrieval, answer generation, non-Markdown formats, remote services, watch mode or background sync, multi-user access, and ACLs.

## Capabilities

### New Capabilities

- `document-chunking`: Discover local Markdown sources, validate and normalize their text, split them into passages with resolvable source locations, and persist them with revision and configuration lineage.

### Modified Capabilities

None. No capability specs are published yet.

## Impact

- Introduces the first application code in the repository: a Python package, a CLI entry point, a test suite, and a `pyproject.toml`.
- New runtime dependency: `langchain-text-splitters` (MIT, 1.1.x on PyPI). New development dependency: `pytest`. SQLite comes from the Python standard library.
- Creates a local SQLite database (default `data/rag.sqlite3`, git-ignored) that holds a copy of the normalized document text. No data leaves the machine.
- Overlap with `core-rag-baseline`: that draft plans a `.txt` first format and a `document-ingestion` capability with embedding and publication. After this change, reconcile that draft (file format, tasks 2.1–2.2, and capability boundary) in a separate update.

## Approval and assumptions

- **Approved by the user on 2026-11-12 (chat):** first format is Markdown; documents contain both English and Vietnamese; chunking uses LangChain; storage is SQLite for now; embedding is deferred; the phase goal is to read all documents in a local folder and split them into chunks.
- **Approved by the user on 2026-11-12 (chat, "apply"):** Python 3.12+ with a `venv` and `pip` (no `uv` installed on this machine), a CLI built on the standard library `argparse`, character-based chunk sizing (defaults 1000 characters, 150 overlap) until an embedding model and tokenizer are chosen, and a 10 MiB default file limit. The user also asked for a git repository with professional branch names and commits made by the agent.
- **Assumption:** Input documents are synthetic or owned by the operator and may be stored in plain form in the local database. Wrong if the corpus contains personal or restricted data; that would need the storage approval checkpoint.
- **TBD:** Representative real documents and their sizes, used later to tune chunk size.
- **Implementation approval:** Granted by the user on 2026-11-12 for this plan revision. Authorized side effects: create a local venv, install `langchain-text-splitters` and `pytest` from PyPI, write the git-ignored `data/` database, and commit to the local git repository.
