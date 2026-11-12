# Tasks

Implement against the [document-chunking spec](specs/document-chunking/spec.md) and the [design](design.md). Use only synthetic fixtures under `tests/fixtures/`. For each check, record the command and the observed result. Pause and return to the user if a task needs a new dependency, a change to the storage location, or behavior outside the spec.

## Checkpoint 0 — Approve the plan

Record the user's approval of the proposed runtime (Python + venv + argparse), the character-based sizing defaults, and the 10 MiB file limit in the [proposal](proposal.md) before starting group 1. **Approved on 2026-11-12. See the proposal.**

## 1. Project scaffold

- [ ] 1.1 Add `pyproject.toml` (package `rag`, `src/` layout, `langchain-text-splitters>=1.1,<2`, dev extra `pytest`), the `rag` console script, and `data/` and `.venv/` entries in `.gitignore`. Verify that `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'` succeeds and that `.venv/bin/rag --help` prints usage.

## 2. Discovery, validation, and normalization

- [ ] 2.1 Implement directory discovery (recursive, `.md`/`.markdown`, skip hidden entries and symbolic links, sorted order). Verify with pytest using a temporary tree that contains nested, hidden, symbolic-link, and non-Markdown files.
- [ ] 2.2 Implement validation and normalization (size limit, strict UTF-8, BOM, NFC, LF, control characters, empty text). Verify with pytest: NFD and NFC Vietnamese produce the same revision ID, CRLF produces the same revision ID, and invalid, oversized, and empty inputs are rejected with distinct reasons.

## 3. Splitting and lineage

- [ ] 3.1 Implement passage splitting with the LangChain Markdown splitter and `add_start_index`, plus line ranges and heading paths. Verify with pytest on a mixed English/Vietnamese fixture: every passage is within `chunk_size`, `content[start:end] == text`, the order is preserved, a short document yields one passage, and a `#` inside a code fence is not treated as a heading.
- [ ] 3.2 Implement stable IDs and the configuration hash. Verify with pytest that IDs are deterministic across runs and that changing `chunk_size` changes `config_id`.

## 4. SQLite storage and ingestion run

- [ ] 4.1 Implement the schema with `user_version` and the per-file transactional writes. Verify with pytest: a re-run adds no rows, a changed file switches the current revision, a fault injected during chunk insert leaves the previous state intact, and an unknown `user_version` is refused.
- [ ] 4.2 Implement the run orchestration, removal marking, run records, and exit codes. Verify with pytest: a deleted file is marked removed with no current passages, a mixed valid/invalid folder exits `1` and stores the valid files, and a missing directory exits `2` without creating rows.

## 5. CLI and documentation

- [ ] 5.1 Wire `rag ingest <dir> [--db] [--chunk-size] [--chunk-overlap] [--max-bytes]` and `rag show <source-path> [--db]`, with a summary that contains no document text. Verify with a CLI-level pytest using `subprocess` and by running both commands on `tests/fixtures/sample_corpus`.
- [ ] 5.2 Document setup and usage in `README.md`. Verify that the documented commands run as written in a clean venv.

## 6. End-to-end check

- [ ] 6.1 Run the full pytest suite and `openspec validate local-markdown-chunking --strict`. Then ingest the sample corpus twice, edit one file, delete another, and ingest again. Verify the reported outcomes against the spec scenarios and record the results in this file.

## Workflow follow-up

- Reconcile `core-rag-baseline` (first format, ingestion tasks, capability boundary) with this change.
- After review and authorization, sync the spec and archive the change.
