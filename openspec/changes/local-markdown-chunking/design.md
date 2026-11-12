# Design

## Context

The repository has no application code, test runner, or package manifest. The machine has Python 3.15 and `pip`, but not `uv`. The approved choices and the scope are in [proposal.md](proposal.md). The required behavior is in the [document-chunking spec](specs/document-chunking/spec.md).

## Goals / Non-Goals

**Goals:**
- One local process with no network access at runtime and a single SQLite file as its only state.
- Passages whose offsets are exact, so that later citations can point back to the source.
- A storage layout that a later embedding stage can extend without rewriting passages.

**Non-Goals:**
- Token-accurate sizing, vector columns, and retrieval queries.
- Concurrent writers, or more than one corpus root per run.

## Decisions

### Runtime and layout (proposed)
Python ≥ 3.12, `src/` layout, package `rag`, `pyproject.toml` with setuptools. Install with `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'`. The CLI uses standard library `argparse` and runs as `python -m rag` or through the `rag` console script.
- *Alternatives:* `uv` is not installed and would add a tool. `typer`/`click` add dependencies the two commands do not need.

### Splitter: `RecursiveCharacterTextSplitter.from_language(Language.MARKDOWN)`
It splits on Markdown headings first, then code fences, horizontal rules, paragraphs, lines, and words. With `add_start_index=True` it returns each chunk's start offset in the input. Because it emits exact substrings, `text[start:start+len(chunk)] == chunk` holds and can be asserted for every passage. The heading path is computed separately: a single pass records ATX headings (`#`–`######`) outside fenced code blocks with their offsets, and each passage gets the heading stack in effect at its start offset.
- *Alternative:* `MarkdownHeaderTextSplitter` followed by a recursive splitter. Rejected because it strips and re-joins lines, which loses exact offsets, and the proposal requires resolvable locations.
- *Alternative:* a custom splitter. Rejected by the user decision to use LangChain.

### Sizing: characters for now
Default `chunk_size=1000`, `chunk_overlap=150`, measured with `len`. Both are configurable by CLI flags and are recorded in the stored configuration. The embedding model and its tokenizer are not chosen yet. Switching to token length later only changes the configuration hash, so passages are regenerated under a new configuration without touching revisions.

### Identity
- `doc_id` = SHA-256 of `corpus_id + "\0" + relative POSIX path`, where `corpus_id` = SHA-256 of the resolved absolute root path. Each identifier is truncated to 32 hex characters.
- `revision_id` = SHA-256 of the normalized UTF-8 text.
- `config_id` = SHA-256 of the canonical JSON of the splitter settings, the splitter library version, and the normalizer version.
- `chunk_id` = SHA-256 of `doc_id`, `revision_id`, `config_id`, and the ordinal.
Hashing the normalized text means that NFC and CRLF variants do not create new revisions.

### Storage schema (SQLite, standard library `sqlite3`)
- `corpora(corpus_id PK, root_path, created_at)`
- `documents(doc_id PK, corpus_id, source_path, current_revision_id NULL, status ['active'|'removed'], updated_at)`
- `revisions(doc_id, revision_id, content TEXT, byte_size, created_at, PK(doc_id, revision_id))`
- `chunk_configs(config_id PK, settings_json)`
- `chunks(chunk_id PK, doc_id, revision_id, config_id, ordinal, text, start_char, end_char, start_line, end_line, heading_path_json, UNIQUE(doc_id, revision_id, config_id, ordinal))`
- `runs(run_id PK, corpus_id, started_at, finished_at, counts_json)` and `run_files(run_id, source_path, outcome, reason)`

"Current passages" means the chunks matching `documents.current_revision_id` and the active `config_id`, for documents with status `active`. Old revisions remain as history. The schema version is recorded in `PRAGMA user_version`. If the version is unknown, the app refuses to run instead of migrating silently.

### Per-file transaction
For each file: read the bytes, then validate, normalize, and hash. If the revision and configuration are already stored, record the file as unchanged. Otherwise, inside one `BEGIN IMMEDIATE … COMMIT` transaction, insert the revision, the configuration, and the chunks, then update `documents`. Any exception rolls back that file only and records it as a failure. Removal marking runs at the end, and only if the directory walk itself completed without errors.

### Input limit
The default maximum file size is 10 MiB, configurable with `--max-bytes`.

### Exit codes
`0` means every file succeeded. `1` means at least one file was rejected or failed. `2` means a usage or fatal error, such as a bad path or an unknown schema version.

## Risks / Trade-offs

- [Character sizing is not token sizing; Vietnamese uses more tokens per character.] → Defaults are conservative, and the size is configurable and recorded. Revisit when the embedding model is chosen.
- [The heading regex can misread unusual Markdown, such as setext headings or HTML headings.] → Only ATX headings are supported, outside fences. The heading path is metadata only and does not affect the passage text. Fixtures cover fenced `#` lines.
- [The database stores the full document text.] → It stays local in `data/`, which is git-ignored. Inputs are synthetic or operator-owned (see the proposal assumptions). Deleting the database file removes all copies.
- [LangChain splitter behavior may change between versions.] → Pin a compatible range (`>=1.1,<2`), record the version in `config_id`, and assert offset equality at runtime.
- [Rejected and removed files keep their earlier revisions in history.] → Acceptable for a disposable development corpus. A purge policy belongs to a later change.

## Migration Plan

There is no existing data. Rollback consists of deleting `data/rag.sqlite3` and re-running ingestion.
